# backend/app/modules/ats/services/skill_extractor.py

ATS_SKILL_TAXONOMY = {
    "programming_languages": [
        "python",
        "java",
        "c",
        "c++",
        "c#",
        "javascript",
        "typescript",
        "go",
        "golang",
        "rust",
        "kotlin",
        "swift",
        "php",
        "ruby",
        "r",
        "scala",
        "dart",
        "matlab",
    ],

    "web_technologies": [
        "html",
        "css",
        "javascript",
        "typescript",
        "react",
        "react.js",
        "next.js",
        "angular",
        "vue",
        "node.js",
        "nodejs",
        "express",
        "express.js",
        "django",
        "flask",
        "fastapi",
        "spring",
        "spring boot",
        "rest api",
        "restful api",
        "graphql",
    ],

    "ai_ml": [
        "artificial intelligence",
        "machine learning",
        "deep learning",
        "natural language processing",
        "nlp",
        "computer vision",
        "tensorflow",
        "pytorch",
        "keras",
        "scikit-learn",
        "sklearn",
        "opencv",
        "pandas",
        "numpy",
        "langchain",
        "large language models",
        "llm",
        "generative ai",
    ],

    "databases": [
        "sql",
        "mysql",
        "postgresql",
        "postgres",
        "mongodb",
        "oracle",
        "sqlite",
        "redis",
        "firebase",
        "dynamodb",
        "nosql",
    ],

    "cloud_devops": [
        "aws",
        "amazon web services",
        "azure",
        "microsoft azure",
        "google cloud",
        "gcp",
        "docker",
        "kubernetes",
        "jenkins",
        "github actions",
        "gitlab ci",
        "terraform",
        "ansible",
        "ci/cd",
        "linux",
    ],

    "tools_platforms": [
        "git",
        "github",
        "gitlab",
        "bitbucket",
        "postman",
        "jira",
        "visual studio code",
        "vs code",
        "jupyter",
        "jupyter notebook",
        "android studio",
        "figma",
    ],

    "core_cs": [
        "data structures",
        "algorithms",
        "data structures and algorithms",
        "object oriented programming",
        "oop",
        "operating systems",
        "database management systems",
        "dbms",
        "computer networks",
        "computer architecture",
        "software engineering",
        "system design",
        "distributed systems",
    ],

    "soft_skills": [
        "communication",
        "leadership",
        "teamwork",
        "problem solving",
        "problem-solving",
        "critical thinking",
        "time management",
        "adaptability",
        "collaboration",
        "presentation",
        "interpersonal skills",
    ],
}

import re
from typing import Dict, List, Tuple


def normalize_text(text: str) -> str:
    """
    Normalize text before skill matching.
    """
    text = text.lower()
    text = text.replace("–", "-").replace("—", "-")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


# Additional searchable aliases per taxonomy category so synonymous phrases
# are detected reliably and mapped cleanly in skill_matcher.py.
_CATEGORY_ALIAS_MAP: Dict[str, List[Tuple[str, str]]] = {
    "programming_languages": [
        ("c++", "c++"),
        ("c#", "c#"),
        ("csharp", "c#"),
        ("c-sharp", "c#"),
        ("java script", "javascript"),
        ("js", "javascript"),
        ("type script", "typescript"),
        ("golang", "golang"),
    ],
    "web_technologies": [
        ("reactjs", "react.js"),
        ("react js", "react.js"),
        ("nextjs", "next.js"),
        ("next js", "next.js"),
        ("node js", "node.js"),
        ("expressjs", "express.js"),
        ("express js", "express.js"),
        ("rest", "rest api"),
        ("rest apis", "rest api"),
        ("restful apis", "restful api"),
    ],
    "ai_ml": [
        ("ai", "artificial intelligence"),
        ("ml", "machine learning"),
        ("large language model", "large language models"),
    ],
    "databases": [
        ("postgres", "postgres"),
    ],
    "cloud_devops": [
        ("google cloud platform", "google cloud"),
        ("cicd", "ci/cd"),
        ("ci cd", "ci/cd"),
    ],
    "tools_platforms": [
        ("vscode", "vs code"),
    ],
    "core_cs": [
        ("dsa", "data structures and algorithms"),
        ("object-oriented programming", "object oriented programming"),
    ],
}

_PROSE_GO_BEFORE = re.compile(
    r"(?:\b(?:to|will|can|could|may|might|must|should|would|shall|we|you|they|let's|lets|ready\s+to|on\s+the)\s+)$",
    re.IGNORECASE,
)
_PROSE_GO_AFTER = re.compile(
    r"^(?:\s+(?:to|through|ahead|for|with|on|live|out|up|down|back|into|over|around|far|fast|wrong)\b)",
    re.IGNORECASE,
)


def _match_skill_token(raw_text: str, normalized_text: str, token: str) -> bool:
    """
    Boundary-safe token matcher handling special symbols (C++, C#, .js)
    and avoiding common English/prosaic false positives for short names (C, Go, R).
    """
    norm_token = normalize_text(token)

    if norm_token == "c":
        # Match standalone 'c' or 'c/c++', but never inside 'c++', 'c#', 'objective-c', or '.c'
        return bool(re.search(r"(?<![\w+#.-])c(?![\w+#.])", normalized_text))

    if norm_token == "c++":
        return bool(re.search(r"(?<!\w)c\+\+(?:\d{2})?(?![a-zA-Z_+#])", normalized_text))

    if norm_token == "c#":
        return bool(re.search(r"(?<!\w)c\#(?!\w)", normalized_text))

    if norm_token == "r":
        # Match uppercase standalone R (avoiding 'R&D', 'R/W') or explicit 'r programming'/'r language'
        if re.search(r"(?<![.\w/&])R(?![.\w/&])", raw_text):
            return True
        return bool(re.search(r"(?<!\w)(?:r programming|r language|rstudio)(?!\w)", normalized_text))

    if norm_token == "go":
        # Check raw text so capitalized 'Go' or technical list punctuation counts,
        # while lowercase English prose ('ready to go', 'go through') is excluded.
        for match in re.finditer(r"(?<!\w)go(?!\w)", raw_text, re.IGNORECASE):
            matched_word = match.group(0)
            prefix = raw_text[max(0, match.start() - 20):match.start()]
            suffix = raw_text[match.end():min(len(raw_text), match.end() + 20)]
            if _PROSE_GO_BEFORE.search(prefix) or _PROSE_GO_AFTER.search(suffix):
                continue
            if matched_word == "Go" or re.search(r"(?:^|[,/|(\n:])\s*$", prefix) or re.match(r"^\s*(?:[,/|)\n:]|$)", suffix):
                return True
        return False

    if norm_token == "js":
        return bool(re.search(r"(?<![.\w#])js(?![.\w])", normalized_text))

    pattern = rf"(?<!\w){re.escape(norm_token)}(?!\w)"
    return bool(re.search(pattern, normalized_text))


_TAXONOMY_CANONICAL: Dict[str, str] = {
    "golang": "go",
    "react.js": "react",
    "nodejs": "node.js",
    "express": "express.js",
    "restful api": "rest api",
    "sklearn": "scikit-learn",
    "postgres": "postgresql",
    "amazon web services": "aws",
    "microsoft azure": "azure",
    "google cloud": "gcp",
    "vs code": "vs code",
    "visual studio code": "vs code",
    "jupyter": "jupyter notebook",
    "oop": "object oriented programming",
    "dbms": "database management systems",
    "problem-solving": "problem solving",
    "nlp": "natural language processing",
    "llm": "large language models",
}


def extract_skills(text: str) -> Dict[str, List[str]]:
    """
    Extract known skills from text and organize them
    according to the ATS skill taxonomy.
    """
    if not text or not text.strip():
        return {category: [] for category in ATS_SKILL_TAXONOMY}

    normalized_text = normalize_text(text)
    core_cs_text_without_dsa = re.sub(
        r"(?<!\w)data structures and algorithms(?!\w)",
        " ",
        normalized_text,
    )

    extracted_skills: Dict[str, List[str]] = {
        category: []
        for category in ATS_SKILL_TAXONOMY
    }

    for category, skills in ATS_SKILL_TAXONOMY.items():
        seen_in_category = set()
        for skill in skills:
            search_norm = (
                core_cs_text_without_dsa
                if category == "core_cs" and skill in ("data structures", "algorithms")
                else normalized_text
            )
            if _match_skill_token(text, search_norm, skill):
                canonical_skill = _TAXONOMY_CANONICAL.get(skill, skill)
                if canonical_skill not in seen_in_category:
                    seen_in_category.add(canonical_skill)
                    extracted_skills[category].append(canonical_skill)

        for alias_token, mapped_taxonomy_skill in _CATEGORY_ALIAS_MAP.get(category, []):
            canonical_skill = _TAXONOMY_CANONICAL.get(mapped_taxonomy_skill, mapped_taxonomy_skill)
            if canonical_skill not in seen_in_category and _match_skill_token(
                text, normalized_text, alias_token
            ):
                seen_in_category.add(canonical_skill)
                extracted_skills[category].append(canonical_skill)

    return extracted_skills

if __name__ == "__main__":
    sample_jd = """
    We are looking for a Python Developer with experience in
    FastAPI, REST APIs, PostgreSQL, Docker and Git.
    Knowledge of Machine Learning and AWS is preferred.
    """

    result = extract_skills(sample_jd)

    for category, skills in result.items():
        print(f"{category}: {skills}")