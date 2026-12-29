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
        "pointer", "pointers", "node", "nodes", "references", "linking nodes",
        "chain of nodes", "chain", "address references", "singly linked", "doubly linked",
    ],
    "traversal": [
        "traversal", "traverse", "linear search", "sequential access",
        "walk through", "o(n)", "iterate through", "walking through", "linear scan",
    ],
}


# Common grammatical stop words and subject entity nouns to ignore during concept matching
CONCEPT_STOP_WORDS = {
    "for", "with", "and", "the", "that", "this", "from", "into", "each", "are",
    "can", "not", "between", "versus", "using", "uses", "used", "than", "more",
    "less", "such", "also", "have", "has", "how", "what", "when", "where", "why",
    "array", "arrays", "linked", "list", "lists", "linkedlist", "linkedlists",
    "concept", "concepts", "difference", "differences", "explanation", "explain",
    "both", "their", "them", "which", "will", "would", "about", "other",
}

# Patterns indicating personal hedging or admission of non-knowledge/uncertainty
UNCERTAINTY_PATTERNS = [
    r"\b(?:i\s+am|im|i'm)?\s*(?:not\s+(?:completely\s+|quite\s+|entirely\s+|really\s+)?sure|uncertain|not\s+clear)\b",
    r"\b(?:i\s+)?(?:don't|dont|do\s+not)\s+(?:know|understand|recall|remember)\b",
    r"\b(?:i\s+)?(?:haven't|havent|have\s+not)\s+(?:learned|studied|worked\s+with|covered|seen)\b",
    r"\b(?:i\s+)?(?:cannot|cant|can't)\s+(?:say|tell|recall|remember|explain)\b",
    r"\b(?:no\s+idea|no\s+clue)\b",
]


def _is_evasive_answer(text: str) -> bool:
    """Check if the student answer is a clear admission of non-knowledge or skip request."""
    if not text:
        return False
    clean = text.lower().replace("'", "").replace("’", "")
    clean = re.sub(r"[^\w\s]", " ", clean).strip()
    clean = re.sub(r"\s+", " ", clean)
    words = clean.split()
    if len(words) > 16:
        # Longer answers containing technical explanations are not purely evasive
        return False

    evasive_exact = [
        r"^(?:i\s+)?(?:do\s*not|dont|dunno)\s+know(?:\s+(?:the\s+answer|much|anything|about\s+this))?(?:\s+(?:to|for)\s+this(?:\s+question)?)?(?:\s+(?:honestly|at all|right now|at the moment|sorry|to be honest))?$",
        r"^(?:i\s+)?(?:have\s+)?no\s+(?:idea|clue)(?:\s+(?:about\s+this|what\s+this\s+is))?(?:\s+(?:honestly|at all|right now|at the moment|sorry|to be honest))?$",
        r"^(?:i\s+)?(?:cannot|cant|can\s*not)\s+(?:answer|explain|tell|recall)(?:\s+this(?:\s+question)?)?(?:\s+(?:honestly|at all|right now|at the moment|sorry|to be honest))?$",
        r"^(?:i\s+am|im|i'm)?\s*not\s+(?:really\s+|quite\s+|completely\s+)?sure(?:\s+(?:about\s+this|what\s+this\s+is))?(?:\s+either)?(?:\s+(?:honestly|at all|right now|at the moment|sorry|to be honest))?$",
        r"^(?:please\s+)?skip(?:\s+(?:this|the)?(?:\s+question)?)?(?:\s+(?:please|sorry))?$",
        r"^(?:pass|no\s+clue|no\s+answer|na|n\s*a|idk|dunno)(?:\s+(?:honestly|sorry))?$",
        r"^(?:i\s+)?(?:havent|have\s+not)\s+(?:learned|studied|seen|covered)\s+this(?:\s+yet)?(?:\s+(?:honestly|sorry))?$",
        r"^(?:i\s+)?(?:dont|do\s+not)\s+(?:recall|remember)(?:\s+this)?(?:\s+(?:honestly|at all|right now|sorry))?$",
    ]
    return any(re.match(pat, clean) for pat in evasive_exact)


def _split_clauses_and_detect_uncertainty(student_text: str) -> Tuple[List[str], List[str]]:
    """Split text into assertive clauses and uncertain clauses."""
    raw_sentences = [
        s.strip()
        for s in re.split(r'[.!?;]|\b(?:whereas|while|however|on the other hand)\b', student_text)
        if s.strip()
    ]
    assertive_clauses: List[str] = []
    uncertain_clauses: List[str] = []

    for s in raw_sentences:
        s_lower = s.lower()
        if any(re.search(pat, s_lower) for pat in UNCERTAINTY_PATTERNS):
            uncertain_clauses.append(s_lower)
        else:
            assertive_clauses.append(s_lower)

    return assertive_clauses, uncertain_clauses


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
    """Match key points against student answer using distinctive tokens, synonyms, and uncertainty filters."""
    matched = []
    missing = []
    assertive_clauses, _ = _split_clauses_and_detect_uncertainty(student_text)
    assertive_text = " ".join(assertive_clauses)

    for point in expected_key_points:
        point_lower = point.lower()
        # Extract distinctive tokens (ignoring subject nouns and generic stop words)
        all_tokens = re.findall(r"\b\w{3,}\b", point_lower)
        distinctive_tokens = [t for t in all_tokens if t not in CONCEPT_STOP_WORDS]
        if not distinctive_tokens:
            distinctive_tokens = all_tokens

        # Check technical synonym expansions
        synonym_targets = []
        for concept_key, syn_list in TECHNICAL_CONCEPT_SYNONYMS.items():
            if concept_key in point_lower:
                synonym_targets.extend(syn_list)

        # Concept is only credited if matched in an assertive (non-uncertain) clause
        hit = any(t in assertive_text for t in distinctive_tokens) or any(syn in assertive_text for syn in synonym_targets)

        if hit:
            matched.append(point)
        else:
            missing.append(point)

    return matched, missing


def normalize_question_text(text: str) -> str:
    """Normalize a question string for duplicate detection."""
    cleaned = re.sub(r"[^\w\s]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


_QUESTION_DUP_STOP_WORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "what", "how",
    "why", "when", "where", "which", "can", "you", "your", "would", "could",
    "should", "tell", "explain", "describe", "about", "time", "have", "does",
    "are", "were", "will", "between", "difference", "differences", "versus",
}


def is_question_duplicate(
    candidate_text: str,
    existing_texts: List[str],
    jaccard_threshold: float = 0.68,
) -> bool:
    """Detect exact, normalized, or high-overlap near-duplicate interview questions."""
    cand_norm = normalize_question_text(candidate_text)
    if not cand_norm:
        return True
    cand_tokens = {
        t for t in cand_norm.split()
        if len(t) >= 3 and t not in _QUESTION_DUP_STOP_WORDS
    }

    for existing in existing_texts:
        ex_norm = normalize_question_text(existing)
        if not ex_norm:
            continue
        if cand_norm == ex_norm:
            return True
        if len(cand_norm) >= 24 and len(ex_norm) >= 24:
            if cand_norm in ex_norm or ex_norm in cand_norm:
                return True
        ex_tokens = {
            t for t in ex_norm.split()
            if len(t) >= 3 and t not in _QUESTION_DUP_STOP_WORDS
        }
        if cand_tokens and ex_tokens:
            overlap = len(cand_tokens & ex_tokens)
            union = len(cand_tokens | ex_tokens)
            if union > 0 and (overlap / union) >= jaccard_threshold:
                return True
    return False


def build_scoring_breakdown(
    *,
    is_behavioral: bool,
    relevance_score: float,
    technical_accuracy_score: Optional[float],
    completeness_score: float,
    clarity_score: float,
    weights: Optional[Dict[str, float]] = None,
    technical_note: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Build an explainable per-criterion scoring breakdown matching rubric weights."""
    def _band(val: float) -> str:
        if val >= 80.0:
            return "Strong"
        if val >= 60.0:
            return "Developing"
        return "Needs Improvement"

    if is_behavioral or technical_accuracy_score is None:
        w_rel = float((weights or {}).get("relevance_weight", 0.35))
        w_comp = float((weights or {}).get("completeness_weight", 0.35))
        w_clar = float((weights or {}).get("clarity_weight", 0.30))
        total_w = w_rel + w_comp + w_clar
        if total_w <= 0:
            w_rel, w_comp, w_clar = 0.35, 0.35, 0.30
        else:
            w_rel, w_comp, w_clar = w_rel / total_w, w_comp / total_w, w_clar / total_w

        return [
            {
                "criterion": "Relevance & Scenario Fit",
                "score": round(relevance_score, 1),
                "weight": round(w_rel, 2),
                "weighted_points": round(relevance_score * w_rel, 1),
                "band": _band(relevance_score),
                "explanation": "Evaluates whether the example directly answers the behavioral scenario.",
            },
            {
                "criterion": "Action & Outcome Completeness",
                "score": round(completeness_score, 1),
                "weight": round(w_comp, 2),
                "weighted_points": round(completeness_score * w_comp, 1),
                "band": _band(completeness_score),
                "explanation": "Checks context, personal ownership/actions, and measurable outcome (STAR).",
            },
            {
                "criterion": "Narrative Clarity",
                "score": round(clarity_score, 1),
                "weight": round(w_clar, 2),
                "weighted_points": round(clarity_score * w_clar, 1),
                "band": _band(clarity_score),
                "explanation": "Measures logical flow, conciseness, and communication clarity.",
            },
        ]

    w_rel = float((weights or {}).get("relevance_weight", 0.25))
    w_tech = float((weights or {}).get("technical_weight", 0.35))
    w_comp = float((weights or {}).get("completeness_weight", 0.20))
    w_clar = float((weights or {}).get("clarity_weight", 0.20))
    total_w = w_rel + w_tech + w_comp + w_clar
    if total_w <= 0:
        w_rel, w_tech, w_comp, w_clar = 0.25, 0.35, 0.20, 0.20
    else:
        w_rel, w_tech, w_comp, w_clar = w_rel / total_w, w_tech / total_w, w_comp / total_w, w_clar / total_w

    return [
        {
            "criterion": "Technical Accuracy",
            "score": round(technical_accuracy_score, 1),
            "weight": round(w_tech, 2),
            "weighted_points": round(technical_accuracy_score * w_tech, 1),
            "band": _band(technical_accuracy_score),
            "explanation": technical_note or "Evaluates correctness of technical concepts and absence of contradictions.",
        },
        {
            "criterion": "Relevance",
            "score": round(relevance_score, 1),
            "weight": round(w_rel, 2),
            "weighted_points": round(relevance_score * w_rel, 1),
            "band": _band(relevance_score),
            "explanation": "Measures how directly the response addresses the question asked.",
        },
        {
            "criterion": "Completeness & Depth",
            "score": round(completeness_score, 1),
            "weight": round(w_comp, 2),
            "weighted_points": round(completeness_score * w_comp, 1),
            "band": _band(completeness_score),
            "explanation": "Tracks coverage of expected key concepts, trade-offs, and edge cases.",
        },
        {
            "criterion": "Clarity & Structure",
            "score": round(clarity_score, 1),
            "weight": round(w_clar, 2),
            "weighted_points": round(clarity_score * w_clar, 1),
            "band": _band(clarity_score),
            "explanation": "Evaluates organization, readability, and articulation of reasoning.",
        },
    ]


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
        exclude_questions: Optional[List[str]] = None,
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
        difficulty: Optional[str] = None,
        topic_or_skill: Optional[str] = None,
        evaluation_rubric: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Evaluate a student's answer according to transparent criteria."""
        pass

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
        """Generate a single adaptive follow-up question (default returns None)."""
        return None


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
        exclude_questions: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        # Imported lazily to avoid circular dependencies
        from datasets.interview_questions import INTERVIEW_QUESTION_DATASET

        role_lower = (role or "").lower()
        type_lower = (interview_type or "mixed").lower()
        level_lower = (experience_level or "Beginner").lower()
        excluded = list(exclude_questions or [])
        skills_lower = [s.lower() for s in (skills or []) if s]

        # 1. Strict interview-type filtering first
        if type_lower == "technical":
            eligible = [q for q in INTERVIEW_QUESTION_DATASET if q["category"] in ("technical", "project_based")]
        elif type_lower in ("hr", "behavioral"):
            eligible = [q for q in INTERVIEW_QUESTION_DATASET if q["category"] in ("hr", "behavioral")]
        else:  # mixed
            eligible = list(INTERVIEW_QUESTION_DATASET)

        # 2. Rank eligible items by role match, skill relevance, and difficulty match
        def _rank_key(item: Dict[str, Any]) -> Tuple[int, int, int, int]:
            item_role = item["role"].lower()
            role_exact = 2 if (item_role == role_lower) else (1 if (item_role in role_lower or role_lower in item_role or item_role == "general") else 0)
            diff_exact = 2 if item["difficulty"].lower() == level_lower else (
                1 if abs(["beginner", "intermediate", "advanced"].index(item["difficulty"].lower()) - ["beginner", "intermediate", "advanced"].index(level_lower if level_lower in ("beginner", "intermediate", "advanced") else "beginner")) == 1 else 0
            )
            haystack = f"{item.get('topic', '')} {item.get('question', '')}".lower()
            skill_hit = sum(1 for sk in skills_lower if sk in haystack)
            type_pref = 1 if (type_lower == "mixed" and item["category"] in ("technical", "project_based")) else 0
            if type_lower in ("hr", "behavioral"):
                type_pref = 1 if item["category"] == type_lower else 0
            return (role_exact, skill_hit, diff_exact, type_pref)

        ranked = sorted(eligible, key=_rank_key, reverse=True)

        # For mixed interviews, interleave behavioral/hr questions so pool stays balanced
        if type_lower == "mixed" and count >= 3:
            tech_ranked = [q for q in ranked if q["category"] in ("technical", "project_based")]
            beh_ranked = [q for q in ranked if q["category"] in ("behavioral", "hr")]
            interleaved: List[Dict[str, Any]] = []
            t_idx = b_idx = 0
            while len(interleaved) < len(ranked):
                if t_idx < len(tech_ranked):
                    interleaved.append(tech_ranked[t_idx])
                    t_idx += 1
                if t_idx < len(tech_ranked):
                    interleaved.append(tech_ranked[t_idx])
                    t_idx += 1
                if b_idx < len(beh_ranked):
                    interleaved.append(beh_ranked[b_idx])
                    b_idx += 1
                if t_idx >= len(tech_ranked) and b_idx >= len(beh_ranked):
                    break
            ranked = interleaved

        # 3. Pick non-duplicate questions
        selected: List[Dict[str, Any]] = []
        seen_texts: List[str] = list(excluded)

        for q in ranked:
            if len(selected) >= count:
                break
            if not is_question_duplicate(q["question"], seen_texts):
                selected.append(q)
                seen_texts.append(q["question"])

        # Fallback only among type-compatible items (ignore history exclusion only if pool exhausted)
        if len(selected) < count:
            in_session_texts = [q["question"] for q in selected]
            for q in ranked:
                if len(selected) >= count:
                    break
                if not is_question_duplicate(q["question"], in_session_texts):
                    selected.append(q)
                    in_session_texts.append(q["question"])

        results = []
        for q in selected[:count]:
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
        """Deterministic adaptive follow-up question tailored to score, difficulty, and missed concepts."""
        topic = (topic_or_skill or role or "this topic").strip()
        is_behavioral = previous_category.lower() in ("behavioral", "hr")
        focus = (missed_concepts[0].strip() if missed_concepts else "").rstrip(".")
        existing = list(exclude_questions or []) + [previous_question]

        if is_behavioral:
            if previous_score >= 80.0:
                question_text = (
                    f"Building on your {topic} example, what measurable metric or retrospective change would you put in place "
                    "if the same situation occurred at a larger team scale?"
                )
                reason = f"Strong behavioral response ({previous_score:.0f}/100) — probing leadership scale and measurable impact."
                key_points = ["Quantifiable success metric", "Process improvement adopted", "Cross-team communication trade-off"]
            elif previous_score >= 55.0:
                target_point = focus or "personal ownership and measurable outcome"
                question_text = (
                    f"In that {topic} scenario, could you clarify specifically what action YOU took and how you addressed {target_point}?"
                )
                reason = f"Partial response ({previous_score:.0f}/100) — probing missed STAR element: {target_point}."
                key_points = ["Specific individual action", "Decision rationale", "Concrete outcome or lesson"]
            else:
                question_text = (
                    f"Let's step back on {topic}: briefly describe the situation, the single most important decision you made, and what you learned."
                )
                reason = f"Foundational follow-up ({previous_score:.0f}/100) — simplifying into core Situation-Action-Learning steps."
                key_points = ["Clear context", "Individual action taken", "Key takeaway"]
            rubric = {
                "relevance_weight": 0.35,
                "completeness_weight": 0.35,
                "clarity_weight": 0.30,
            }
            ref_answer = "Provide a concise, grounded personal example clarifying context, the specific action you owned, and the resulting impact or lesson."
        else:
            if previous_score >= 80.0:
                question_text = (
                    f"Since you covered the core concepts of {topic} well, what production edge cases, performance bottlenecks, "
                    "or failure modes would concern you most at scale, and how would you mitigate them?"
                )
                reason = f"Strong technical answer ({previous_score:.0f}/100) — escalating difficulty to {target_difficulty} trade-offs."
                key_points = ["Scalability or latency bottleneck", "Specific failure mode or edge case", "Concrete mitigation strategy and trade-off"]
                ref_answer = f"Discuss realistic bottlenecks in {topic}, explain how failure modes manifest under load or invalid input, and justify concrete mitigations such as caching, backpressure, retries, or monitoring."
            elif previous_score >= 55.0 and focus:
                question_text = (
                    f"You covered part of {topic}, but let's dig deeper into one gap: how does '{focus}' work in practice, "
                    "and why does it matter in real-world engineering?"
                )
                reason = f"Partial answer ({previous_score:.0f}/100) — targeting missed concept '{focus}'."
                key_points = [f"Core definition of {focus}", "Practical example or mechanism", "Engineering trade-off or impact"]
                ref_answer = f"Explain '{focus}' accurately with a brief real-world scenario showing how it improves correctness, maintainability, or performance in {topic}."
            elif previous_score >= 55.0:
                question_text = (
                    f"Following up on {topic}, can you walk through a concrete example showing the main trade-off between two approaches you considered?"
                )
                reason = f"Partial answer ({previous_score:.0f}/100) — probing practical trade-off depth."
                key_points = ["Two concrete alternatives", "Trade-off criterion (time/space/complexity)", "Justification for chosen approach"]
                ref_answer = f"Compare two realistic approaches in {topic} across complexity, reliability, and maintainability, then justify which fits the scenario best."
            else:
                question_text = (
                    f"Let's focus on the fundamentals of {topic}: in simple terms, what problem does it solve and what is one basic example of using it?"
                )
                reason = f"Stepping down to {target_difficulty} fundamentals ({previous_score:.0f}/100) to reinforce core understanding."
                key_points = [f"Core purpose of {topic}", "One concrete basic example", "Key constraint or caveat"]
                ref_answer = f"State clearly why {topic} exists, the problem it solves, and give one simple, accurate usage example."
            rubric = {
                "relevance_weight": 0.25,
                "technical_weight": 0.35,
                "clarity_weight": 0.20,
                "completeness_weight": 0.20,
            }

        if is_question_duplicate(question_text, existing):
            return None

        return {
            "question_text": question_text,
            "category": previous_category,
            "difficulty": target_difficulty,
            "topic_or_skill": topic,
            "expected_key_points": key_points,
            "reference_answer": ref_answer,
            "evaluation_rubric": {
                **rubric,
                "is_follow_up": True,
                "adaptive_reason": reason,
            },
            "adaptive_reason": reason,
        }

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

        # 2. Fast-path for evasive / admission-of-non-knowledge answers
        if _is_evasive_answer(cleaned):
            return {
                "score": 5.0,
                "relevance_score": 5.0,
                "technical_accuracy_score": None if is_behavioral else 0.0,
                "completeness_score": 0.0,
                "clarity_score": 10.0,
                "detailed_feedback": (
                    "The response indicates uncertainty or a request to skip the question. "
                    "In an interview, articulating your thought process, discussing adjacent concepts, "
                    "or asking clarifying questions demonstrates problem-solving readiness."
                ),
                "improvement_tips": [
                    f"Review core fundamentals on: {', '.join(expected_key_points[:2]) if expected_key_points else 'this topic'}.",
                    "In real interviews, instead of passing, explain how you would reason through or approach the problem.",
                ],
                "concepts_to_revise": expected_key_points[:2] if expected_key_points else [],
                "evaluation_source": "offline_fallback",
            }

        # 3. Key concept matching with synonym tolerance and uncertainty filtering
        matched_points, missing_points = _match_concept_coverage(expected_key_points, cleaned)
        coverage_ratio = len(matched_points) / max(len(expected_key_points), 1)

        # 4. Semantic similarity against reference answer
        semantic_sim = _calculate_semantic_score(cleaned, reference_answer)

        # 5. Lexical content overlap against reference answer (domain shift detection)
        ref_words = set(re.findall(r"\b\w{3,}\b", (reference_answer or "").lower())) - CONCEPT_STOP_WORDS
        ans_words = set(re.findall(r"\b\w{3,}\b", cleaned_lower)) - CONCEPT_STOP_WORDS
        content_overlap_ratio = len(ans_words & ref_words) / max(len(ref_words), 1) if ref_words else 0.5

        # 6. Contradiction & factual reversal detection
        contradictions = _detect_factual_contradictions(question, reference_answer, cleaned) if not is_behavioral else []
        has_contradictions = len(contradictions) > 0

        # 7. Track-specific scoring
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
            # Technical Track: evaluate semantic accuracy, concept coverage, and off-topic/contradiction penalties
            is_off_topic = (len(matched_points) == 0 and len(expected_key_points) >= 1 and content_overlap_ratio < 0.12)
            contra_penalty = min(55.0, len(contradictions) * 35.0) if has_contradictions else 0.0

            if is_off_topic:
                # Answer completely missed core concepts and shifted domains
                adjusted_sim = min(semantic_sim * 0.35, 0.25)
                technical_score = round(max(5.0, min(18.0, adjusted_sim * 60.0)), 1)
                relevance_score = round(max(5.0, min(25.0, adjusted_sim * 80.0)), 1)
                completeness_score = round(max(0.0, min(15.0, adjusted_sim * 40.0)), 1)
                clarity_score = round(min(85.0, 50.0 + (25.0 if word_count >= 25 else 10.0) + (10.0 if "." in cleaned else 0.0)), 1)
                overall_score = round(
                    (relevance_score * 0.25) +
                    (technical_score * 0.35) +
                    (completeness_score * 0.20) +
                    (clarity_score * 0.20),
                    1,
                )
            elif has_contradictions:
                base_tech = (semantic_sim * 45.0) + (coverage_ratio * 45.0) + (10.0 if word_count >= 20 else 5.0)
                technical_score = round(max(10.0, base_tech - contra_penalty), 1)
                relevance_score = round(min(100.0, max(25.0, 35.0 + (semantic_sim * 40.0) + (coverage_ratio * 20.0) - (len(contradictions) * 15.0))), 1)
                completeness_score = round(min(100.0, max(20.0, 30.0 + (coverage_ratio * 50.0) - (len(contradictions) * 15.0))), 1)
                clarity_score = round(min(100.0, 50.0 + (25.0 if word_count >= 25 else 10.0) + (25.0 if "." in cleaned else 10.0)), 1)
                overall_score = round(
                    (relevance_score * 0.25) +
                    (technical_score * 0.35) +
                    (completeness_score * 0.20) +
                    (clarity_score * 0.20),
                    1,
                )
            else:
                base_tech = (semantic_sim * 45.0) + (coverage_ratio * 45.0) + (10.0 if word_count >= 20 else 5.0)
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

        # 8. Actionable feedback & tips
        raw_topic = (topic_or_skill or "").strip()
        topic_label = (
            raw_topic
            if raw_topic and raw_topic.lower() not in ("technical", "behavioral", "hr", "general", "project_based")
            else "the requested topic"
        )
        key_preview = ", ".join((missing_points or expected_key_points)[:2])

        tips = []
        if has_contradictions:
            for c in contradictions:
                tips.append(f"Factual Correction: {c}")
        elif not is_behavioral and is_off_topic:
            tips.append(f"Make sure to directly address the core concepts of {topic_label}.")
            tips.append(f"Focus on core points: {key_preview if key_preview else topic_label}.")
        elif missing_points:
            tips.append(f"Make sure to address key aspects such as: {', '.join(missing_points[:2])}.")
        if word_count < 35 and not (not is_behavioral and is_off_topic):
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
        elif not is_behavioral and is_off_topic:
            detail_tail = (
                f"Focus on covering key concepts such as: {key_preview}."
                if key_preview
                else "Please address the specific mechanism or concept asked in the prompt."
            )
            detailed_fb = (
                f"The response did not address the required concepts for {topic_label} "
                f"(covered 0 of {len(expected_key_points)} key points). {detail_tail}"
            )
            revise_concepts = missing_points[:2] if missing_points else expected_key_points[:2]
        else:
            detailed_fb = (
                f"You covered {len(matched_points)} of {len(expected_key_points)} core discussion points. "
                + ("Strong foundation shown." if overall_score >= 70 else "Good attempt; deepening your explanation with key trade-offs will improve your score.")
            )
            revise_concepts = missing_points if missing_points else expected_key_points[:1]

        scoring_breakdown = build_scoring_breakdown(
            is_behavioral=is_behavioral,
            relevance_score=relevance_score,
            technical_accuracy_score=technical_score,
            completeness_score=completeness_score,
            clarity_score=clarity_score,
            weights=evaluation_rubric,
            technical_note=(
                f"Detected {len(contradictions)} factual contradiction(s)." if has_contradictions
                else ("Off-topic response with 0 matched concepts." if (not is_behavioral and is_off_topic) else None)
            ),
        )

        return {
            "score": overall_score,
            "relevance_score": relevance_score,
            "technical_accuracy_score": technical_score,
            "completeness_score": completeness_score,
            "clarity_score": clarity_score,
            "detailed_feedback": detailed_fb,
            "improvement_tips": tips[:3],
            "concepts_to_revise": revise_concepts[:2],
            "scoring_breakdown": scoring_breakdown,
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
