"""Modular local Ollama LLM services for Resume Quality and ATS contextual analysis."""

from app.modules.resume.services.llm.analyzer import (
    analyze_ats_context_with_ollama,
    analyze_resume_quality_with_ollama,
)
from app.modules.resume.services.llm.client import (
    ResumeOllamaClient,
    close_shared_resume_ollama_clients,
)
from app.modules.resume.services.llm.model_selector import select_ollama_model
from app.modules.resume.services.llm.warmup import (
    start_resume_ollama_warmup,
    stop_resume_ollama_warmup,
)

__all__ = [
    "ResumeOllamaClient",
    "close_shared_resume_ollama_clients",
    "select_ollama_model",
    "analyze_resume_quality_with_ollama",
    "analyze_ats_context_with_ollama",
    "start_resume_ollama_warmup",
    "stop_resume_ollama_warmup",
]
