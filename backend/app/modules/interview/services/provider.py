"""Modular LLM Provider interface supporting OpenAI, Gemini, HuggingFace, and Offline Rule/Dataset Engine.

Ensures that if external AI credentials are missing, system falls back transparently
to a grounded, deterministic evaluation and generation engine without crashes.
"""

import json
import logging
import re
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List, Tuple

from app.core.config import settings

logger = logging.getLogger(__name__)


# Synonymous concept dictionaries for flexible, terminology-tolerant offline matching
TECHNICAL_CONCEPT_SYNONYMS = {
    "contiguous": [
        "contiguous", "contiguously", "consecutive", "adjacent",
        "continuous memory", "sequential memory", "side-by-side", "linear memory block",
    ],
    "random access": [
        "random access", "o(1)", "o(1) access", "constant time", "indexing",
        "index-based", "direct lookup", "direct access", "constant lookup",
    ],
    "pointer": [
        "pointer", "pointers", "node", "nodes", "references", "linking",
        "linked", "chain", "address references", "singly linked", "doubly linked",
    ],
    "traversal": [
        "traversal", "traverse", "linear search", "sequential access",
        "walk through", "o(n)", "iterate through", "walking through", "linear scan",
    ],
}


def _calculate_semantic_score(student_answer: str, reference_answer: Optional[str]) -> float:
    """Compute semantic similarity with reference answer via sentence-transformers (0.0 to 1.0).

    Safely falls back to token Jaccard overlap if the embedding model is unavailable.
    """
    if not reference_answer or not reference_answer.strip():
        return 0.5  # Neutral baseline if no reference answer is provided

    try:
        from app.modules.ats.services.semantic_analyzer import calculate_semantic_similarity
        res = calculate_semantic_similarity(student_answer, reference_answer)
        sim = float(res.get("cosine_similarity") or res.get("similarity") or (res.get("semantic_score", 0.0) / 100.0))
        return max(0.0, min(1.0, sim))
    except Exception as exc:
        logger.debug("Sentence-transformer similarity unavailable in offline evaluator: %s", exc)
        words_a = set(re.findall(r"\b\w{3,}\b", student_answer.lower()))
        words_b = set(re.findall(r"\b\w{3,}\b", reference_answer.lower()))
        if not words_a or not words_b:
            return 0.3
        intersection = len(words_a & words_b)
        union = len(words_a | words_b)
        return round(intersection / max(union, 1), 3)


def _detect_factual_contradictions(
    question: str,
    reference_answer: Optional[str],
    student_answer: str,
) -> List[str]:
    """Detect inverted technical facts, reversed entity-attribute pairs, or false comparative claims.

    Evaluates clauses individually to distinguish between true comparative statements
    (e.g., 'unlike arrays, linked lists use non-contiguous nodes') and genuine inversions
    (e.g., 'linked lists are stored contiguously').
    """
    contradictions: List[str] = []
    text_lower = student_answer.lower()
    combined_context = f"{question} {reference_answer or ''}".lower()

    # Split text into logical clauses across punctuation and contrastive conjunctions
    clauses = [
        c.strip()
        for c in re.split(r'[.!?;]|\b(?:whereas|while|in contrast|however|on the other hand|unlike)\b', text_lower)
        if c.strip()
    ]

    # 1. Comparative Analysis: Array vs Linked List
    if ("array" in combined_context and "linked list" in combined_context) or \
       ("array" in text_lower and "linked list" in text_lower):

        for clause in clauses:
            has_ll = "linked list" in clause or "linked lists" in clause or "linkedlist" in clause
            has_arr = "array" in clause or "arrays" in clause

            # Rule A: Asserting linked list is contiguous (ignoring "non-contiguous")
            if has_ll:
                if re.search(r"\b(?<!non-)(?<!non )contiguous(?:ly)?\b", clause) and not re.search(
                    r"\b(?:not|never|no|non-?|doesn't|does not|isn't|is not|without)\b", clause
                ):
                    contradictions.append("Inverted memory layout: Linked lists are non-contiguous and allocate nodes dynamically via pointers.")

                # Rule B: Asserting linked list has faster/constant random access
                if re.search(r"\b(?:faster|constant|o\(1\))\s+(?:random\s+access|indexing)\b", clause) and not re.search(
                    r"\b(?:not|never|no|cannot|can't|doesn't|does not)\b", clause
                ):
                    contradictions.append("Inverted access complexity: Linked lists require O(n) traversal and do not have faster random access than arrays.")

                # Rule C: Comparing linked list as faster than array
                if re.search(r"\blinked\s+lists?\b[^,]*\bfaster\b[^,]*\b(?:random\s+access|indexing)\b[^,]*\barrays?\b", clause):
                    contradictions.append("Reversed capability: Arrays provide O(1) random access, whereas linked lists do not.")

            # Rule D: Asserting array is non-contiguous or uses node pointers
            if has_arr:
                if re.search(r"\b(?:is\s+not|are\s+not|not|non-)\s*contiguous\b", clause):
                    contradictions.append("Contradicted definition: Arrays are allocated in contiguous memory blocks.")

                if re.search(r"\b(?:use|uses|using|has|have|with)\s+(?:nodes?|node\s+pointers?|chain\s+pointers?)\b", clause) and not re.search(
                    r"\b(?:not|never|no|doesn't|does not|without)\b", clause
                ):
                    contradictions.append("Misattributed structure: Arrays do not chain elements with node pointers; elements occupy contiguous memory.")

    # 2. Comparative Analysis: Stack vs Queue
    if ("stack" in combined_context and "queue" in combined_context) or \
       ("stack" in text_lower and "queue" in text_lower):
        for clause in clauses:
            if "stack" in clause and not re.search(r"\b(?:not|never|unlike)\b", clause):
                if re.search(r"\bfifo\b", clause):
                    contradictions.append("Inverted discipline: Stacks adhere to LIFO (Last-In-First-Out); Queues adhere to FIFO.")
            if "queue" in clause and not re.search(r"\b(?:not|never|unlike)\b", clause):
                if re.search(r"\blifo\b", clause):
                    contradictions.append("Inverted discipline: Queues adhere to FIFO (First-In-First-Out); Stacks adhere to LIFO.")

    # 3. Comparative Analysis: Process vs Thread
    if ("process" in combined_context and "thread" in combined_context) or \
       ("process" in text_lower and "thread" in text_lower):
        for clause in clauses:
            if ("thread" in clause or "threads" in clause) and not re.search(r"\b(?:not|never|unlike)\b", clause):
                if re.search(r"\bisolated\s+memory\b", clause):
                    contradictions.append("Inverted memory isolation: Threads share address space within a process, while processes have isolated spaces.")
            if ("process" in clause or "processes" in clause) and not re.search(r"\b(?:not|never|unlike)\b", clause):
                if re.search(r"\bshare\s+memory\s+space\s+by\s+default\b", clause):
                    contradictions.append("Inverted memory isolation: Processes have independent memory spaces by default.")

    # 4. Comparative Analysis: TCP vs UDP
    if ("tcp" in combined_context and "udp" in combined_context) or \
       ("tcp" in text_lower and "udp" in text_lower):
        for clause in clauses:
            if "udp" in clause and not re.search(r"\b(?:not|never|unlike)\b", clause):
                if re.search(r"\bconnection-?oriented\b", clause):
                    contradictions.append("Inverted transport protocol semantics: TCP is connection-oriented; UDP is connectionless.")
            if "tcp" in clause and not re.search(r"\b(?:not|never|unlike)\b", clause):
                if re.search(r"\bconnectionless\b", clause):
                    contradictions.append("Inverted transport protocol semantics: TCP is connection-oriented and reliable.")

    # 5. Comparative Analysis: SQL vs NoSQL
    if ("sql" in combined_context and "nosql" in combined_context) or \
       ("sql" in text_lower and "nosql" in text_lower):
        for clause in clauses:
            if "nosql" in clause and not re.search(r"\b(?:not|never|unlike)\b", clause):
                if re.search(r"\brigid\s+relational\s+schema\b", clause):
                    contradictions.append("Inverted data modeling: NoSQL databases use flexible/dynamic schemas rather than rigid relational schemas.")

    return contradictions


def _match_concept_coverage(
    expected_key_points: List[str],
    student_text: str,
) -> Tuple[List[str], List[str]]:
    """Match key points against student answer using both literal stems and synonymous concepts."""
    matched = []
    missing = []
    text_lower = student_text.lower()

    for point in expected_key_points:
        point_lower = point.lower()
        # 1. Direct token hit
        tokens = [t for t in re.findall(r"\b\w{3,}\b", point_lower)]
        hit = any(t in text_lower for t in tokens)

        # 2. Check technical synonym expansions
        if not hit:
            for concept_key, syn_list in TECHNICAL_CONCEPT_SYNONYMS.items():
                if concept_key in point_lower:
                    if any(syn in text_lower for syn in syn_list):
                        hit = True
                        break

        if hit:
            matched.append(point)
        else:
            missing.append(point)

    return matched, missing


class BaseLLMProvider(ABC):
    """Abstract interface for LLM operations."""

    @abstractmethod
    async def generate_questions(
        self,
        role: str,
        interview_type: str,
        experience_level: str,
        skills: List[str],
        resume_summary: Optional[str] = None,
        count: int = 5,
    ) -> List[Dict[str, Any]]:
        """Generate tailored interview questions."""
        pass

    @abstractmethod
    async def evaluate_answer(
        self,
        question: str,
        category: str,
        expected_key_points: List[str],
        reference_answer: Optional[str],
        student_answer: str,
    ) -> Dict[str, Any]:
        """Evaluate a student's answer according to transparent criteria."""
        pass


class OfflineDatasetLLMProvider(BaseLLMProvider):
    """Fallback provider when external AI APIs are not configured.

    Uses dataset question selection and grounded heuristic evaluation.
    """

    async def generate_questions(
        self,
        role: str,
        interview_type: str,
        experience_level: str,
        skills: List[str],
        resume_summary: Optional[str] = None,
        count: int = 5,
    ) -> List[Dict[str, Any]]:
        # Imported lazily to avoid circular dependencies
        from datasets.interview_questions import INTERVIEW_QUESTION_DATASET

        role_lower = role.lower()
        matched: List[Dict[str, Any]] = []

        # 1. Filter by role or general
        for item in INTERVIEW_QUESTION_DATASET:
            item_role = item["role"].lower()
            if item_role in role_lower or role_lower in item_role:
                matched.append(item)

        # 2. Filter or prioritize by interview type
        if interview_type == "technical":
            pool = [q for q in matched if q["category"] in ("technical", "project_based")]
        elif interview_type in ("hr", "behavioral"):
            pool = [q for q in INTERVIEW_QUESTION_DATASET if q["category"] in ("hr", "behavioral")]
        else:  # mixed
            pool = matched + [q for q in INTERVIEW_QUESTION_DATASET if q["category"] in ("hr", "behavioral")]

        # If pool has fewer than requested, include remaining dataset items
        if len(pool) < count:
            remaining = [q for q in INTERVIEW_QUESTION_DATASET if q not in pool]
            pool.extend(remaining)

        # Truncate to count
        selected = pool[:count]

        # Enhance with custom skills if provided
        results = []
        for i, q in enumerate(selected):
            results.append({
                "question_text": q["question"],
                "category": q["category"],
                "difficulty": q["difficulty"],
                "topic_or_skill": q.get("topic", role),
                "expected_key_points": q["expected_key_points"],
                "reference_answer": q["reference_answer"],
                "evaluation_rubric": q["rubric"],
            })

        return results

    async def evaluate_answer(
        self,
        question: str,
        category: str,
        expected_key_points: List[str],
        reference_answer: Optional[str],
        student_answer: str,
    ) -> Dict[str, Any]:
        """Grounded, transparent heuristic evaluation for technical and behavioral answers.

        Features:
        - Reuses Sentence Transformers semantic similarity when available
        - Tolerates valid alternative terminology and synonyms
        - Proactively identifies factual inversions and technical contradictions
        - Evaluates behavioral answers according to STAR signals without technical penalties
        - Sets 'evaluation_source': 'offline_fallback'
        """
        cleaned = student_answer.strip()
        cleaned_lower = cleaned.lower()
        word_count = len(cleaned.split())
        is_behavioral = category.lower() in ("behavioral", "hr")

        # 1. Empty / whitespace submission
        if not cleaned:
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

        # 2. Key concept matching with synonym tolerance
        matched_points, missing_points = _match_concept_coverage(expected_key_points, cleaned)
        coverage_ratio = len(matched_points) / max(len(expected_key_points), 1)

        # 3. Semantic similarity against reference answer
        semantic_sim = _calculate_semantic_score(cleaned, reference_answer)

        # 4. Contradiction & factual reversal detection
        contradictions = _detect_factual_contradictions(question, reference_answer, cleaned) if not is_behavioral else []
        has_contradictions = len(contradictions) > 0

        # 5. Track-specific scoring
        if is_behavioral:
            # Behavioral Track: evaluate STAR signals (Context, Action, Impact)
            has_context = any(w in cleaned_lower for w in ["when", "during", "project", "client", "team", "challenge", "situation"])
            has_action = any(w in cleaned_lower for w in ["i ", "my role", "implemented", "decided", "designed", "communicated", "resolved"])
            has_impact = any(w in cleaned_lower for w in ["result", "improved", "increased", "reduced", "delivered", "successfully", "impact", "%"])
            star_score = (int(has_context) + int(has_action) + int(has_impact)) / 3.0

            relevance_score = min(100.0, 40.0 + (semantic_sim * 40.0) + (coverage_ratio * 15.0) + (min(word_count, 120) / 120.0 * 5.0))
            completeness_score = min(100.0, 30.0 + (star_score * 40.0) + (coverage_ratio * 20.0) + (10.0 if word_count >= 40 else 0.0))
            clarity_score = min(100.0, 50.0 + (25.0 if word_count >= 25 else 10.0) + (25.0 if "." in cleaned else 10.0))

            technical_score = None
            overall_score = round(
                (relevance_score * 0.35) +
                (completeness_score * 0.35) +
                (clarity_score * 0.30),
                1,
            )
        else:
            # Technical Track: evaluate semantic accuracy, concept coverage, and apply contradiction penalty
            contra_penalty = min(55.0, len(contradictions) * 35.0) if has_contradictions else 0.0

            # Base technical accuracy combining semantic alignment and concept coverage
            base_tech = (semantic_sim * 45.0) + (coverage_ratio * 45.0) + (10.0 if word_count >= 20 else 5.0)

            if has_contradictions:
                technical_score = round(max(10.0, base_tech - contra_penalty), 1)
                relevance_score = round(min(100.0, max(25.0, 35.0 + (semantic_sim * 40.0) + (coverage_ratio * 20.0) - (len(contradictions) * 15.0))), 1)
                completeness_score = round(min(100.0, max(20.0, 30.0 + (coverage_ratio * 50.0) - (len(contradictions) * 15.0))), 1)
            else:
                # High-quality factual answer
                if coverage_ratio >= 0.5 and semantic_sim >= 0.5:
                    technical_score = round(min(100.0, max(base_tech, 70.0 + (coverage_ratio * 25.0))), 1)
                else:
                    technical_score = round(min(100.0, max(20.0, base_tech)), 1)
                relevance_score = round(min(100.0, 40.0 + (semantic_sim * 35.0) + (coverage_ratio * 20.0) + (min(word_count, 100) / 100.0 * 5.0)), 1)
                completeness_score = round(min(100.0, 30.0 + (coverage_ratio * 60.0) + (10.0 if word_count >= 40 else 0.0)), 1)

            clarity_score = round(min(100.0, 50.0 + (25.0 if word_count >= 25 else 10.0) + (25.0 if "." in cleaned else 10.0)), 1)
            overall_score = round(
                (relevance_score * 0.25) +
                (technical_score * 0.35) +
                (completeness_score * 0.20) +
                (clarity_score * 0.20),
                1,
            )

        # 6. Actionable feedback & tips
        tips = []
        if has_contradictions:
            for c in contradictions:
                tips.append(f"Factual Correction: {c}")
        if missing_points:
            tips.append(f"Make sure to address key aspects such as: {', '.join(missing_points[:2])}.")
        if word_count < 35:
            tips.append("Aim for a more comprehensive explanation (40-100 words) to highlight depth of understanding.")
        if "." not in cleaned:
            tips.append("Organize your thoughts into distinct sentences or bullet points for enhanced clarity.")
        if not tips:
            tips.append("Great answer! Consider sharing a brief real-world production use-case or edge case to make it even stronger.")

        if has_contradictions:
            detailed_fb = (
                f"Identified {len(contradictions)} technical contradiction(s) or inverted relationship(s): {contradictions[0]} "
                "While some related vocabulary was present, core architectural facts were inverted."
            )
            revise_concepts = [c.split(":")[0] for c in contradictions] + (missing_points if missing_points else expected_key_points[:1])
        else:
            detailed_fb = (
                f"You covered {len(matched_points)} of {len(expected_key_points)} core discussion points. "
                + ("Strong foundation shown." if overall_score >= 70 else "Good attempt; deepening your explanation with key trade-offs will improve your score.")
            )
            revise_concepts = missing_points if missing_points else expected_key_points[:1]

        return {
            "score": overall_score,
            "relevance_score": relevance_score,
            "technical_accuracy_score": technical_score,
            "completeness_score": completeness_score,
            "clarity_score": clarity_score,
            "detailed_feedback": detailed_fb,
            "improvement_tips": tips[:3],
            "concepts_to_revise": revise_concepts[:2],
            "evaluation_source": "offline_fallback",
        }


def get_llm_provider() -> BaseLLMProvider:
    """Factory returning the active LLM provider based on configuration.

    Supports:
    - 'ollama' or 'auto': Uses OllamaLLMProvider with local open-source LLM (default: Qwen3 4B)
                          and controlled fallback to OfflineDatasetLLMProvider.
    - 'offline': Forces the deterministic, local heuristic dataset engine.
    """
    from app.modules.interview.services.ollama_provider import OllamaLLMProvider

    provider_name = (settings.LLM_PROVIDER or "auto").strip().lower()

    if provider_name == "offline":
        logger.info("LLM provider explicitly set to 'offline'. Using OfflineDatasetLLMProvider.")
        return OfflineDatasetLLMProvider()

    if provider_name in ("ollama", "auto"):
        logger.info(
            "Selected OllamaLLMProvider (model: '%s', endpoint: '%s', fallback: OfflineDatasetLLMProvider).",
            settings.OLLAMA_MODEL,
            settings.OLLAMA_BASE_URL,
        )
        return OllamaLLMProvider()

    logger.warning(
        "Unrecognized LLM_PROVIDER '%s'. Defaulting to OfflineDatasetLLMProvider.",
        settings.LLM_PROVIDER,
    )
    return OfflineDatasetLLMProvider()
