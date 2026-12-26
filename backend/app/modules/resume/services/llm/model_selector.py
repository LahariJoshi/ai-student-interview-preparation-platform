"""Candidate Ollama model selection and availability verification."""

from dataclasses import dataclass
from typing import List, Optional

from app.core.config import settings
from app.modules.resume.services.llm.client import ResumeOllamaClient


ALLOWED_CANDIDATE_MODELS = ("qwen3:4b", "gemma3:4b")


@dataclass
class ModelSelectionResult:
    available: bool
    selected_model: Optional[str]
    installed_models: List[str]
    reason: Optional[str] = None


def get_candidate_models() -> List[str]:
    configured = getattr(settings, "RESUME_OLLAMA_CANDIDATE_MODELS", "qwen3:4b,gemma3:4b")
    parsed = [m.strip() for m in configured.split(",") if m.strip()]
    return parsed or list(ALLOWED_CANDIDATE_MODELS)


def _match_installed(candidate: str, installed: List[str]) -> Optional[str]:
    cand_lower = candidate.lower()
    for name in installed:
        if name.lower() == cand_lower:
            return name
    if ":" not in cand_lower:
        for name in installed:
            if name.lower() == f"{cand_lower}:latest":
                return name
    return None


async def select_ollama_model(
    client: ResumeOllamaClient,
    *,
    preferred_model: Optional[str] = None,
    timeout_seconds: Optional[float] = None,
) -> ModelSelectionResult:
    """
    Resolve an installed open-source candidate model (`qwen3:4b` or `gemma3:4b`).
    Never selects paid/external models.
    """
    provider_mode = getattr(settings, "LLM_PROVIDER", "auto").strip().lower()
    if provider_mode == "offline":
        return ModelSelectionResult(
            available=False,
            selected_model=None,
            installed_models=[],
            reason="LLM_PROVIDER is configured as 'offline'.",
        )

    if timeout_seconds is not None:
        installed = await client.list_installed_models(timeout_seconds=timeout_seconds)
    else:
        installed = await client.list_installed_models()
    if not installed:
        return ModelSelectionResult(
            available=False,
            selected_model=None,
            installed_models=[],
            reason="Local Ollama server is unavailable or has no installed models.",
        )

    candidates = get_candidate_models()
    if preferred_model:
        clean_pref = preferred_model.strip()
        if clean_pref not in ALLOWED_CANDIDATE_MODELS and clean_pref not in candidates:
            return ModelSelectionResult(
                available=False,
                selected_model=None,
                installed_models=installed,
                reason=f"Requested model '{clean_pref}' is not in the approved local candidate list ({', '.join(ALLOWED_CANDIDATE_MODELS)}).",
            )
        matched = _match_installed(clean_pref, installed)
        if matched:
            return ModelSelectionResult(
                available=True,
                selected_model=matched,
                installed_models=installed,
            )
        return ModelSelectionResult(
            available=False,
            selected_model=None,
            installed_models=installed,
            reason=f"Requested Ollama model '{clean_pref}' is not installed locally.",
        )

    default_model = getattr(settings, "RESUME_OLLAMA_MODEL", "qwen3:4b").strip()
    ordered = [default_model] + [m for m in candidates if m != default_model]
    for cand in ordered:
        matched = _match_installed(cand, installed)
        if matched:
            return ModelSelectionResult(
                available=True,
                selected_model=matched,
                installed_models=installed,
            )

    return ModelSelectionResult(
        available=False,
        selected_model=None,
        installed_models=installed,
        reason=(
            f"None of the approved local candidate models ({', '.join(ordered)}) "
            "are installed in Ollama."
        ),
    )
