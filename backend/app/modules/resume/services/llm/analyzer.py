"""
Orchestrator for PII-safe, concurrency-bounded, evidence-validated Ollama contextual analysis.
"""

import asyncio
from dataclasses import dataclass, field
import json
import logging
import time
from typing import Any, Dict, List, Optional

import httpx
from pydantic import ValidationError

from app.modules.resume.services.llm.client import ResumeOllamaClient
from app.modules.resume.services.llm.evidence_validator import (
    validate_ats_llm_output,
    validate_quality_llm_output,
)
from app.modules.resume.services.llm.model_selector import select_ollama_model
from app.modules.resume.services.llm.prompts import (
    ATS_JSON_SCHEMA,
    ATS_PROMPT_VERSION,
    QUALITY_JSON_SCHEMA,
    QUALITY_PROMPT_VERSION,
    build_ats_messages,
    build_quality_messages,
)
from app.modules.resume.services.llm.schemas import (
    OllamaATSContextOutput,
    OllamaQualityContextOutput,
    normalize_ats_payload,
    normalize_quality_payload,
    parse_json_response,
)
from app.modules.resume.services.ollama_concurrency import (
    OllamaExecutionTimeoutError,
    OllamaQueueTimeoutError,
    ResumeOllamaConcurrencyCoordinator,
    get_resume_ollama_coordinator,
)
from app.modules.resume.services.pii_redactor import prepare_llm_resume_context

logger = logging.getLogger(__name__)

_MAX_MALFORMED_RETRIES = 1
_MIN_ACCEPTABLE_GROUNDING_RATE = 0.4


@dataclass
class ContextualAnalysisOutcome:
    """Result envelope from Ollama contextual analysis or deterministic fallback."""

    used_ollama: bool
    analysis_mode: str  # "ollama" | "offline_fallback"
    model_used: Optional[str]
    prompt_version: str
    fallback_reason: Optional[str] = None
    latency_ms: Optional[float] = None
    prompt_eval_count: Optional[int] = None
    eval_count: Optional[int] = None
    quality_output: Optional[OllamaQualityContextOutput] = None
    ats_output: Optional[OllamaATSContextOutput] = None
    evidence_validation: Dict[str, Any] = field(default_factory=dict)
    pii_redaction_summary: Dict[str, Any] = field(default_factory=dict)


async def _run_validated_ollama_call(
    *,
    client: ResumeOllamaClient,
    model: str,
    messages: List[Dict[str, str]],
    schema_cls: type[OllamaQualityContextOutput] | type[OllamaATSContextOutput],
    deadline: Optional[float] = None,
    format_schema: Optional[Any] = None,
) -> tuple[Any, float, Optional[int], Optional[int]]:
    """Execute Ollama call with bounded retry sharing a single monotonic execution deadline."""
    last_exc: Optional[Exception] = None
    total_latency_ms = 0.0
    total_prompt_eval = 0
    total_eval = 0
    attempt_messages = list(messages)

    for attempt in range(_MAX_MALFORMED_RETRIES + 1):
        call_timeout: Optional[float] = None
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0.05:
                raise OllamaExecutionTimeoutError(
                    "Ollama execution deadline exhausted before request attempt."
                )
            call_timeout = remaining

        chat_kwargs: Dict[str, Any] = {
            "model": model,
            "messages": attempt_messages,
            "timeout_seconds": call_timeout,
        }
        if format_schema is not None:
            chat_kwargs["format_schema"] = format_schema

        resp = await client.chat_json(**chat_kwargs)
        total_latency_ms += resp.latency_ms
        if resp.prompt_eval_count:
            total_prompt_eval += int(resp.prompt_eval_count)
        if resp.eval_count:
            total_eval += int(resp.eval_count)
        try:
            parsed = parse_json_response(resp.content)
            if schema_cls is OllamaQualityContextOutput:
                parsed = normalize_quality_payload(parsed)
            elif schema_cls is OllamaATSContextOutput:
                parsed = normalize_ats_payload(parsed)
            validated = schema_cls(**parsed)
            return (
                validated,
                round(total_latency_ms, 1),
                total_prompt_eval or None,
                total_eval or None,
            )
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            last_exc = exc
            if attempt < _MAX_MALFORMED_RETRIES:
                if deadline is not None and (deadline - time.monotonic()) <= 0.05:
                    raise OllamaExecutionTimeoutError(
                        "Ollama execution deadline exhausted before malformed-output retry."
                    ) from exc
                attempt_messages = list(messages) + [
                    {
                        "role": "user",
                        "content": (
                            "Your previous output was invalid JSON or missed required fields "
                            f"({type(exc).__name__}). Return ONLY a valid JSON object matching the schema."
                        ),
                    }
                ]
                continue
            raise last_exc

    raise last_exc or ValueError("Ollama call failed.")


async def _execute_contextual_analysis(
    *,
    resume_id: str,
    pii_ctx: Dict[str, Any],
    operation: str,
    prompt_version: str,
    messages: List[Dict[str, str]],
    schema_cls: type[OllamaQualityContextOutput] | type[OllamaATSContextOutput],
    format_schema: Optional[Any],
    validator_fn: Any,
    output_attr: str,
    preferred_model: Optional[str],
    client: Optional[ResumeOllamaClient],
    coordinator: Optional[ResumeOllamaConcurrencyCoordinator],
) -> ContextualAnalysisOutcome:
    """Shared PII-safe, concurrency-bounded, deadline-enforced Ollama execution pipeline."""
    pii_summary = {
        "redaction_counts": pii_ctx["redaction_counts"],
        "total_redactions": pii_ctx["total_redactions"],
        "limitations": pii_ctx["limitations"],
    }

    ollama_client = client or ResumeOllamaClient()
    conc = coordinator or get_resume_ollama_coordinator()
    execution_budget = max(
        0.05,
        min(float(ollama_client.timeout_seconds), float(conc.model_timeout_seconds)),
    )

    async def _execute_within_budget(budget: float) -> ContextualAnalysisOutcome:
        deadline = time.monotonic() + budget
        selection_timeout = min(2.5, max(0.05, deadline - time.monotonic()))
        selection = await select_ollama_model(
            ollama_client,
            preferred_model=preferred_model,
            timeout_seconds=selection_timeout,
        )
        if not selection.available or not selection.selected_model:
            return ContextualAnalysisOutcome(
                used_ollama=False,
                analysis_mode="offline_fallback",
                model_used=None,
                prompt_version=prompt_version,
                fallback_reason=selection.reason or "Ollama unavailable.",
                pii_redaction_summary=pii_summary,
            )

        raw_output, latency_ms, prompt_eval_count, eval_count = await _run_validated_ollama_call(
            client=ollama_client,
            model=selection.selected_model,
            messages=messages,
            schema_cls=schema_cls,
            deadline=deadline,
            format_schema=format_schema,
        )

        validated_output, val_report = validator_fn(
            raw_output,
            pii_ctx["redacted_full_text"],
        )

        total_claims = val_report.accepted_claims_count + val_report.rejected_claims_count
        if total_claims > 0 and val_report.grounding_rate < _MIN_ACCEPTABLE_GROUNDING_RATE:
            logger.warning(
                "Ollama %s output rejected due to low grounding rate (%.2f) for resume %s.",
                operation,
                val_report.grounding_rate,
                resume_id,
            )
            return ContextualAnalysisOutcome(
                used_ollama=False,
                analysis_mode="offline_fallback",
                model_used=selection.selected_model,
                prompt_version=prompt_version,
                fallback_reason=(
                    f"Model {operation} output rejected by evidence validation due to unsupported claims."
                ),
                latency_ms=latency_ms,
                prompt_eval_count=prompt_eval_count,
                eval_count=eval_count,
                evidence_validation=val_report.to_dict(),
                pii_redaction_summary=pii_summary,
            )

        outcome = ContextualAnalysisOutcome(
            used_ollama=True,
            analysis_mode="ollama",
            model_used=selection.selected_model,
            prompt_version=prompt_version,
            latency_ms=latency_ms,
            prompt_eval_count=prompt_eval_count,
            eval_count=eval_count,
            evidence_validation=val_report.to_dict(),
            pii_redaction_summary=pii_summary,
        )
        setattr(outcome, output_attr, validated_output)
        return outcome

    try:
        return await conc.run_with_resume_slot(
            resume_id,
            _execute_within_budget,
            operation=operation,
            timeout_seconds=execution_budget,
        )
    except OllamaQueueTimeoutError as exc:
        return ContextualAnalysisOutcome(
            used_ollama=False,
            analysis_mode="offline_fallback",
            model_used=None,
            prompt_version=prompt_version,
            fallback_reason=str(exc),
            pii_redaction_summary=pii_summary,
        )
    except (OllamaExecutionTimeoutError, asyncio.TimeoutError) as exc:
        logger.warning(
            "Ollama %s contextual analysis timed out after %.1fs budget (%s).",
            operation,
            execution_budget,
            exc,
        )
        return ContextualAnalysisOutcome(
            used_ollama=False,
            analysis_mode="offline_fallback",
            model_used=None,
            prompt_version=prompt_version,
            fallback_reason=str(exc)
            or f"Ollama model execution exceeded {execution_budget:.1f}s timeout budget.",
            pii_redaction_summary=pii_summary,
        )
    except (
        httpx.ConnectError,
        httpx.TimeoutException,
        httpx.HTTPError,
        json.JSONDecodeError,
        ValidationError,
        ValueError,
    ) as exc:
        logger.warning(
            "Ollama %s contextual analysis failed (%s: %s). Falling back to deterministic mode.",
            operation,
            type(exc).__name__,
            exc,
        )
        return ContextualAnalysisOutcome(
            used_ollama=False,
            analysis_mode="offline_fallback",
            model_used=None,
            prompt_version=prompt_version,
            fallback_reason=f"Ollama request failed ({type(exc).__name__}): {exc}",
            pii_redaction_summary=pii_summary,
        )


async def analyze_resume_quality_with_ollama(
    *,
    resume_id: str,
    raw_text: str,
    preferred_model: Optional[str] = None,
    client: Optional[ResumeOllamaClient] = None,
    coordinator: Optional[ResumeOllamaConcurrencyCoordinator] = None,
) -> ContextualAnalysisOutcome:
    """
    Run PII-redacted, concurrency-guarded Ollama contextual quality analysis.

    Propagates DuplicateResumeAnalysisError so the API router returns HTTP 409.
    Falls back cleanly on queue timeout, execution timeout, Ollama unavailability,
    malformed output, or excessive ungrounded claims.
    """
    pii_ctx = prepare_llm_resume_context(raw_text)
    messages = build_quality_messages(pii_ctx["quality_context"])
    return await _execute_contextual_analysis(
        resume_id=resume_id,
        pii_ctx=pii_ctx,
        operation="resume_quality",
        prompt_version=QUALITY_PROMPT_VERSION,
        messages=messages,
        schema_cls=OllamaQualityContextOutput,
        format_schema=QUALITY_JSON_SCHEMA,
        validator_fn=validate_quality_llm_output,
        output_attr="quality_output",
        preferred_model=preferred_model,
        client=client,
        coordinator=coordinator,
    )


async def analyze_ats_context_with_ollama(
    *,
    resume_id: str,
    raw_text: str,
    job_description: str,
    matched_skills: List[str],
    missing_skills: List[str],
    preferred_model: Optional[str] = None,
    client: Optional[ResumeOllamaClient] = None,
    coordinator: Optional[ResumeOllamaConcurrencyCoordinator] = None,
) -> ContextualAnalysisOutcome:
    """
    Run PII-redacted, concurrency-guarded Ollama contextual ATS analysis.

    Propagates DuplicateResumeAnalysisError so the API router returns HTTP 409.
    """
    pii_ctx = prepare_llm_resume_context(
        raw_text,
        priority_terms=list(matched_skills) + list(missing_skills),
    )
    messages = build_ats_messages(
        redacted_context=pii_ctx["ats_context"],
        job_description=job_description,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
    )
    return await _execute_contextual_analysis(
        resume_id=resume_id,
        pii_ctx=pii_ctx,
        operation="ats_match",
        prompt_version=ATS_PROMPT_VERSION,
        messages=messages,
        schema_cls=OllamaATSContextOutput,
        format_schema=ATS_JSON_SCHEMA,
        validator_fn=validate_ats_llm_output,
        output_attr="ats_output",
        preferred_model=preferred_model,
        client=client,
        coordinator=coordinator,
    )
