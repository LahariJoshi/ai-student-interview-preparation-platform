"""Ollama LLM Provider for local open-weight model execution.

Interfaces with a locally running Ollama instance (default model: Qwen3 4B / Qwen2.5)
via Ollama's native REST chat API (/api/chat).

Guarantees graceful, non-crashing fallback to OfflineDatasetLLMProvider whenever
Ollama is offline, unresponsive, times out, or returns invalid payload structures.
"""

import asyncio
import json
import logging
import re
import time
import weakref
from typing import Any, Dict, List, Optional

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import settings
from app.modules.interview.services.prompts import (
    BEHAVIORAL_EVALUATION_SYSTEM_PROMPT,
    FOLLOWUP_QUESTION_SYSTEM_PROMPT,
    QUESTION_GENERATION_SYSTEM_PROMPT,
    TECHNICAL_EVALUATION_SYSTEM_PROMPT,
    build_behavioral_evaluation_user_prompt,
    build_followup_question_user_prompt,
    build_question_generation_user_prompt,
    build_technical_evaluation_user_prompt,
)
from app.modules.interview.services.provider import (
    BaseLLMProvider,
    OfflineDatasetLLMProvider,
    build_scoring_breakdown,
    is_question_duplicate,
)

logger = logging.getLogger(__name__)

_shared_clients: weakref.WeakKeyDictionary[
    asyncio.AbstractEventLoop, httpx.AsyncClient
] = weakref.WeakKeyDictionary()


def _get_shared_ollama_client(timeout_seconds: float) -> httpx.AsyncClient:
    """Return a reusable AsyncClient bound to the current event loop."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return httpx.AsyncClient(timeout=timeout_seconds)

    client = _shared_clients.get(loop)
    if client is None or client.is_closed:
        client = httpx.AsyncClient(timeout=timeout_seconds)
        _shared_clients[loop] = client
    return client


async def close_shared_interview_ollama_clients() -> None:
    """Close any pooled interview Ollama httpx.AsyncClient bound to the current loop."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    client = _shared_clients.pop(loop, None)
    if client is not None and not client.is_closed:
        try:
            await client.aclose()
        except Exception as exc:
            logger.debug("Error closing shared interview Ollama HTTP client: %s", exc)


class OllamaQuestionItem(BaseModel):
    """Schema validation for an AI-generated interview question."""

    question_text: str = Field(..., min_length=5, description="The interview question text.")
    category: str = Field(default="technical", description="technical, behavioral, hr, or project_based.")
    difficulty: str = Field(default="Intermediate", description="Beginner, Intermediate, or Advanced.")
    topic_or_skill: str = Field(default="General", description="Subject or technical topic targeted.")
    expected_key_points: List[str] = Field(
        default_factory=list,
        description="Core concepts or facts that should be in the answer.",
    )
    reference_answer: Optional[str] = Field(
        default=None,
        description="Comprehensive ideal response for reference.",
    )
    evaluation_rubric: Optional[Dict[str, float]] = Field(
        default=None,
        description="Rubric weighting factors for transparent grading.",
    )


class OllamaEvaluationResult(BaseModel):
    """Schema validation for an AI-evaluated student answer."""

    score: float = Field(..., ge=0.0, le=100.0, description="Overall weighted score out of 100.")
    relevance_score: float = Field(..., ge=0.0, le=100.0, description="Relevance to question out of 100.")
    technical_accuracy_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Technical correctness out of 100 (null for behavioral/HR questions).",
    )
    completeness_score: float = Field(..., ge=0.0, le=100.0, description="Coverage of key concepts out of 100.")
    clarity_score: float = Field(..., ge=0.0, le=100.0, description="Communication clarity out of 100.")
    detailed_feedback: str = Field(..., min_length=5, description="Actionable critique.")
    improvement_tips: List[str] = Field(default_factory=list, description="Actionable recommendations.")
    concepts_to_revise: List[str] = Field(default_factory=list, description="Missing or weak concepts to study.")


class _OllamaTechnicalEvaluationSchema(BaseModel):
    """Strict non-nullable technical accuracy schema for Ollama GBNF structured JSON."""

    relevance_score: float = Field(..., ge=0.0, le=100.0)
    technical_accuracy_score: float = Field(..., ge=0.0, le=100.0)
    completeness_score: float = Field(..., ge=0.0, le=100.0)
    clarity_score: float = Field(..., ge=0.0, le=100.0)
    score: float = Field(..., ge=0.0, le=100.0)
    detailed_feedback: str = Field(..., min_length=5)
    improvement_tips: List[str] = Field(default_factory=list)
    concepts_to_revise: List[str] = Field(default_factory=list)


class _OllamaBehavioralEvaluationSchema(BaseModel):
    """Behavioral/HR structured JSON schema with nullable technical accuracy."""

    relevance_score: float = Field(..., ge=0.0, le=100.0)
    technical_accuracy_score: Optional[float] = None
    completeness_score: float = Field(..., ge=0.0, le=100.0)
    clarity_score: float = Field(..., ge=0.0, le=100.0)
    score: float = Field(..., ge=0.0, le=100.0)
    detailed_feedback: str = Field(..., min_length=5)
    improvement_tips: List[str] = Field(default_factory=list)
    concepts_to_revise: List[str] = Field(default_factory=list)


class OllamaFollowupQuestionItem(BaseModel):
    """Schema validation for an adaptive follow-up question."""

    question_text: str = Field(..., min_length=8)
    category: str = Field(default="technical")
    difficulty: str = Field(default="Intermediate")
    topic_or_skill: str = Field(default="General")
    expected_key_points: List[str] = Field(default_factory=list)
    reference_answer: Optional[str] = Field(default=None)
    adaptive_reason: Optional[str] = Field(default=None)


class OllamaLLMProvider(BaseLLMProvider):
    """Provider integrating local Ollama LLM runtime with fallback."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        gen_num_predict: Optional[int] = None,
        eval_num_predict: Optional[int] = None,
        followup_num_predict: Optional[int] = None,
        temperature: Optional[float] = None,
        num_ctx: Optional[int] = None,
        num_thread: Optional[int] = None,
        keep_alive: Optional[str] = None,
        think: Optional[bool] = None,
        fallback_provider: Optional[BaseLLMProvider] = None,
    ):
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self.model = model or settings.OLLAMA_MODEL
        self.timeout_seconds = timeout_seconds if timeout_seconds is not None else settings.OLLAMA_TIMEOUT_SECONDS
        self.gen_timeout_seconds = timeout_seconds if timeout_seconds is not None else getattr(settings, "OLLAMA_GEN_TIMEOUT_SECONDS", 150.0)
        self.gen_num_predict = gen_num_predict if gen_num_predict is not None else getattr(settings, "OLLAMA_GEN_NUM_PREDICT", 1024)
        self.eval_num_predict = eval_num_predict if eval_num_predict is not None else getattr(settings, "OLLAMA_EVAL_NUM_PREDICT", 512)
        self.followup_num_predict = followup_num_predict if followup_num_predict is not None else getattr(settings, "OLLAMA_FOLLOWUP_NUM_PREDICT", 384)
        self.temperature = temperature if temperature is not None else getattr(settings, "OLLAMA_TEMPERATURE", 0.2)
        self.num_ctx = num_ctx if num_ctx is not None else getattr(settings, "OLLAMA_NUM_CTX", 4096)
        self.num_thread = num_thread if num_thread is not None else getattr(settings, "OLLAMA_NUM_THREAD", None)
        self.keep_alive = keep_alive if keep_alive is not None else getattr(settings, "OLLAMA_KEEP_ALIVE", "10m")
        self.think: Optional[bool] = getattr(settings, "OLLAMA_THINK", False) if think is None else think
        self.fallback_provider = fallback_provider or OfflineDatasetLLMProvider()
        self.last_generation_source: Optional[str] = None

    async def check_health(self) -> bool:
        """Check whether the local Ollama server is reachable and responsive."""
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                res = await client.get(f"{self.base_url}/api/tags")
                return res.status_code == 200
        except Exception as exc:
            logger.debug("Ollama health check failed: %s", exc)
            return False

    def _clean_json_content(self, raw_text: str) -> str:
        """Strip markdown fences and leading/trailing whitespace from LLM output."""
        text = raw_text.strip()
        # Remove ```json ... ``` or ``` ... ```
        if text.startswith("```"):
            lines = text.splitlines()
            if lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        return text

    async def _call_ollama(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        num_predict: Optional[int] = None,
        response_format: Any = "json",
        timeout_seconds: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Perform an asynchronous HTTP request to the Ollama /api/chat endpoint."""
        url = f"{self.base_url}/api/chat"
        temp = self.temperature if temperature is None else temperature
        predict = self.eval_num_predict if num_predict is None else num_predict
        effective_timeout = self.timeout_seconds if timeout_seconds is None else timeout_seconds
        options: Dict[str, Any] = {
            "temperature": temp,
            "num_predict": predict,
            "num_ctx": self.num_ctx,
        }
        if self.num_thread is not None:
            options["num_thread"] = int(self.num_thread)

        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "format": response_format,
            "options": options,
        }
        if self.keep_alive:
            payload["keep_alive"] = self.keep_alive
        if self.think is not None:
            payload["think"] = bool(self.think)

        start_time = time.perf_counter()
        try:
            client = _get_shared_ollama_client(effective_timeout)
            response = await client.post(url, json=payload, timeout=effective_timeout)
            response.raise_for_status()
            data = response.json()
            latency_ms = round((time.perf_counter() - start_time) * 1000, 1)
            logger.info("Ollama chat request completed in %.1f ms (model: %s).", latency_ms, self.model)
        except Exception as exc:
            latency_ms = round((time.perf_counter() - start_time) * 1000, 1)
            logger.warning(
                "Ollama chat request failed after %.1f ms (%s: %s, model: %s).",
                latency_ms,
                type(exc).__name__,
                exc,
                self.model,
            )
            raise

        message = data.get("message", {})
        raw_content = message.get("content", "")
        if not raw_content:
            raise ValueError("Ollama returned an empty message content response.")

        cleaned = self._clean_json_content(raw_content)
        parsed = json.loads(cleaned)
        return parsed

    async def generate_questions(
        self,
        role: str,
        interview_type: str,
        experience_level: str,
        skills: List[str],
        resume_summary: Optional[str] = None,
        count: int = 5,
        exclude_questions: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Generate tailored interview questions via Ollama with fallback to offline dataset."""
        system_prompt = QUESTION_GENERATION_SYSTEM_PROMPT
        user_content = build_question_generation_user_prompt(
            role=role,
            interview_type=interview_type,
            experience_level=experience_level,
            skills=skills,
            resume_summary=resume_summary,
            count=count,
            exclude_questions=exclude_questions,
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        try:
            parsed = await self._call_ollama(
                messages=messages,
                temperature=0.3,
                num_predict=self.gen_num_predict,
                timeout_seconds=self.gen_timeout_seconds,
            )

            # Accept both {"questions": [...]} and a direct list [...]
            raw_questions: List[Any] = []
            if isinstance(parsed, dict) and "questions" in parsed:
                raw_questions = parsed["questions"]
            elif isinstance(parsed, list):
                raw_questions = parsed
            elif isinstance(parsed, dict) and any(k in parsed for k in ("items", "data")):
                raw_questions = parsed.get("items") or parsed.get("data") or []
            else:
                raise ValueError(f"Unrecognized Ollama question response format: {type(parsed)}")

            if not raw_questions:
                raise ValueError("Ollama returned zero questions in response payload.")

            validated_questions: List[Dict[str, Any]] = []
            for item in raw_questions:
                if not isinstance(item, dict):
                    continue
                # Normalize keys if needed
                q_text = item.get("question_text") or item.get("question") or ""
                item_dict = {
                    "question_text": q_text,
                    "category": item.get("category", "technical" if interview_type != "hr" else "hr"),
                    "difficulty": item.get("difficulty", experience_level),
                    "topic_or_skill": item.get("topic_or_skill") or item.get("topic") or role,
                    "expected_key_points": item.get("expected_key_points") or [],
                    "reference_answer": item.get("reference_answer"),
                    "evaluation_rubric": item.get("evaluation_rubric") or item.get("rubric") or {
                        "relevance_weight": 0.25,
                        "technical_weight": 0.35,
                        "clarity_weight": 0.20,
                        "completeness_weight": 0.20,
                    },
                }
                validated = OllamaQuestionItem(**item_dict)
                validated_questions.append(validated.model_dump())

            if not validated_questions:
                raise ValueError("No questions passed Pydantic validation from Ollama output.")

            # Filter out duplicates (against exclude_questions and intra-batch) and obvious type mismatches
            seen_texts: List[str] = list(exclude_questions or [])
            type_lower = (interview_type or "mixed").lower()
            filtered: List[Dict[str, Any]] = []
            for q in validated_questions:
                q_cat = (q.get("category") or "").lower()
                if type_lower == "technical" and q_cat in ("hr", "behavioral"):
                    continue
                if type_lower in ("hr", "behavioral") and q_cat in ("technical", "project_based"):
                    continue
                if is_question_duplicate(q["question_text"], seen_texts):
                    continue
                seen_texts.append(q["question_text"])
                filtered.append(q)

            if not filtered:
                raise ValueError("All Ollama-generated questions were duplicates or mismatched interview type.")

            # Truncate to requested count if model generated extra
            selected = filtered[:count]
            self.last_generation_source = "ollama"
            logger.info("Successfully generated %d interview questions via Ollama (%s).", len(selected), self.model)
            return selected

        except (httpx.ConnectError, httpx.TimeoutException, httpx.HTTPError, json.JSONDecodeError, ValidationError, ValueError) as exc:
            self.last_generation_source = "offline_fallback"
            logger.warning(
                "Ollama question generation unavailable or failed (%s: %s). Falling back to %s.",
                type(exc).__name__,
                exc,
                type(self.fallback_provider).__name__,
            )
            return await self.fallback_provider.generate_questions(
                role=role,
                interview_type=interview_type,
                experience_level=experience_level,
                skills=skills,
                resume_summary=resume_summary,
                count=count,
                exclude_questions=exclude_questions,
            )

    async def generate_followup_question(
        self,
        *,
        role: str,
        interview_type: str,
        previous_question: str,
        previous_answer: str,
        previous_category: str,
        topic_or_skill: Optional[str],
        target_difficulty: str,
        previous_score: float,
        missed_concepts: Optional[List[str]] = None,
        exclude_questions: Optional[List[str]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Generate a single adaptive follow-up question via Ollama with deterministic fallback."""
        user_content = build_followup_question_user_prompt(
            role=role,
            interview_type=interview_type,
            previous_question=previous_question,
            previous_answer=previous_answer,
            previous_category=previous_category,
            topic_or_skill=topic_or_skill,
            target_difficulty=target_difficulty,
            previous_score=previous_score,
            missed_concepts=missed_concepts,
        )
        messages = [
            {"role": "system", "content": FOLLOWUP_QUESTION_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ]
        try:
            parsed = await self._call_ollama(
                messages=messages,
                temperature=0.25,
                num_predict=self.followup_num_predict,
                response_format=OllamaFollowupQuestionItem.model_json_schema(),
                timeout_seconds=min(self.timeout_seconds, 60.0),
            )
            validated = OllamaFollowupQuestionItem(**parsed)
            existing = list(exclude_questions or []) + [previous_question]
            if is_question_duplicate(validated.question_text, existing):
                raise ValueError("Generated follow-up question duplicated a previous question.")

            is_beh = validated.category.lower() in ("behavioral", "hr")
            rubric = (
                {
                    "relevance_weight": 0.35,
                    "completeness_weight": 0.35,
                    "clarity_weight": 0.30,
                }
                if is_beh
                else {
                    "relevance_weight": 0.25,
                    "technical_weight": 0.35,
                    "clarity_weight": 0.20,
                    "completeness_weight": 0.20,
                }
            )
            reason = validated.adaptive_reason or (
                f"Adaptive follow-up at {target_difficulty} difficulty based on previous score ({previous_score:.0f}/100)."
            )
            return {
                "question_text": validated.question_text.strip(),
                "category": previous_category,
                "difficulty": target_difficulty,
                "topic_or_skill": validated.topic_or_skill or topic_or_skill or role,
                "expected_key_points": validated.expected_key_points or [],
                "reference_answer": validated.reference_answer,
                "evaluation_rubric": {
                    **rubric,
                    "is_follow_up": True,
                    "adaptive_reason": reason,
                },
                "adaptive_reason": reason,
            }
        except (httpx.ConnectError, httpx.TimeoutException, httpx.HTTPError, json.JSONDecodeError, ValidationError, ValueError) as exc:
            logger.warning(
                "Ollama follow-up generation failed (%s: %s). Falling back to %s.",
                type(exc).__name__,
                exc,
                type(self.fallback_provider).__name__,
            )
            return await self.fallback_provider.generate_followup_question(
                role=role,
                interview_type=interview_type,
                previous_question=previous_question,
                previous_answer=previous_answer,
                previous_category=previous_category,
                topic_or_skill=topic_or_skill,
                target_difficulty=target_difficulty,
                previous_score=previous_score,
                missed_concepts=missed_concepts,
                exclude_questions=exclude_questions,
            )

    async def evaluate_answer(
        self,
        question: str,
        category: str,
        expected_key_points: List[str],
        reference_answer: Optional[str],
        student_answer: str,
        difficulty: Optional[str] = None,
        topic_or_skill: Optional[str] = None,
        evaluation_rubric: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Evaluate a student's answer via Ollama with fallback to offline dataset."""
        cleaned_answer = student_answer.strip()
        is_behavioral = category.lower() in ("behavioral", "hr")

        # 1. Empty or whitespace-only response receives a clear no-response evaluation
        if not cleaned_answer:
            return {
                "score": 0.0,
                "relevance_score": 0.0,
                "technical_accuracy_score": None if is_behavioral else 0.0,
                "completeness_score": 0.0,
                "clarity_score": 0.0,
                "detailed_feedback": "No answer was submitted for this question. Attempting an answer, even a partial one, helps demonstrate your problem-solving process.",
                "improvement_tips": [
                    "Take time to formulate an answer starting with fundamental concepts or past experiences.",
                    "Even if uncertain of the full solution, outline your initial thoughts and trade-offs.",
                ],
                "concepts_to_revise": expected_key_points[:2] if expected_key_points else [],
                "evaluation_source": "offline_fallback",
            }

        # 2. Select prompt template based on question category
        if is_behavioral:
            system_prompt = BEHAVIORAL_EVALUATION_SYSTEM_PROMPT
            user_content = build_behavioral_evaluation_user_prompt(
                question=question,
                category=category,
                expected_key_points=expected_key_points,
                reference_answer=reference_answer,
                student_answer=student_answer,
            )
        else:
            system_prompt = TECHNICAL_EVALUATION_SYSTEM_PROMPT
            user_content = build_technical_evaluation_user_prompt(
                question=question,
                topic_or_skill=topic_or_skill or category,
                difficulty=difficulty or "Intermediate",
                expected_key_points=expected_key_points,
                reference_answer=reference_answer,
                student_answer=student_answer,
            )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ]

        eval_schema = (
            _OllamaBehavioralEvaluationSchema.model_json_schema()
            if is_behavioral
            else _OllamaTechnicalEvaluationSchema.model_json_schema()
        )
        try:
            parsed = await self._call_ollama(
                messages=messages,
                temperature=0.1,
                num_predict=self.eval_num_predict,
                response_format=eval_schema,
            )
            validated = OllamaEvaluationResult(**parsed)

            tech_score = (
                round(validated.technical_accuracy_score, 1)
                if validated.technical_accuracy_score is not None and not is_behavioral
                else None
            )
            if not is_behavioral and tech_score is not None:
                weighted_score = (
                    0.25 * validated.relevance_score
                    + 0.35 * tech_score
                    + 0.20 * validated.completeness_score
                    + 0.20 * validated.clarity_score
                )
            else:
                weighted_score = (
                    0.40 * validated.relevance_score
                    + 0.35 * validated.completeness_score
                    + 0.25 * validated.clarity_score
                )

            overall_score = round(validated.score, 1)
            if overall_score <= 0.0 and weighted_score > 0.0:
                overall_score = round(weighted_score, 1)
                logger.warning(
                    "Ollama returned score=0.0 despite positive sub-scores; reconciled composite score=%.1f.",
                    overall_score,
                )

            result = {
                "score": overall_score,
                "relevance_score": round(validated.relevance_score, 1),
                "technical_accuracy_score": tech_score,
                "completeness_score": round(validated.completeness_score, 1),
                "clarity_score": round(validated.clarity_score, 1),
                "detailed_feedback": validated.detailed_feedback,
                "improvement_tips": validated.improvement_tips or [
                    "Elaborate on real-world use cases to strengthen credibility."
                ],
                "concepts_to_revise": validated.concepts_to_revise or (expected_key_points[:1] if expected_key_points else []),
                "scoring_breakdown": build_scoring_breakdown(
                    is_behavioral=is_behavioral,
                    relevance_score=validated.relevance_score,
                    technical_accuracy_score=tech_score,
                    completeness_score=validated.completeness_score,
                    clarity_score=validated.clarity_score,
                    weights=evaluation_rubric,
                ),
                "evaluation_source": "ollama",
            }
            logger.info("Successfully evaluated answer via Ollama (%s). Score: %.1f", self.model, result["score"])
            return result

        except (httpx.ConnectError, httpx.TimeoutException, httpx.HTTPError, json.JSONDecodeError, ValidationError, ValueError) as exc:
            logger.warning(
                "Ollama answer evaluation unavailable or failed (%s: %s). Falling back to %s.",
                type(exc).__name__,
                exc,
                type(self.fallback_provider).__name__,
            )
            return await self.fallback_provider.evaluate_answer(
                question=question,
                category=category,
                expected_key_points=expected_key_points,
                reference_answer=reference_answer,
                student_answer=student_answer,
                difficulty=difficulty,
                topic_or_skill=topic_or_skill,
                evaluation_rubric=evaluation_rubric,
            )
