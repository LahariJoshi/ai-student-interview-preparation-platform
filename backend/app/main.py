import sys
import asyncio
import logging
from contextlib import asynccontextmanager

if sys.platform == "win32":
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    except Exception:
        pass

from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.database import get_db
from app.modules.auth.router import router as auth_router
from app.modules.profile.router import router as profile_router
from app.modules.settings.router import router as settings_router
from app.modules.resume.router import router as resume_router
from app.modules.ats.router import router as ats_router
from app.modules.coding.router import router as coding_router
from app.modules.interview.router import router as interview_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.recommendations.router import router as recommendations_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    FastAPI lifespan context manager handling application startup and shutdown.
    Coordinates Resume/ATS Ollama warm-up first and SentenceTransformer ATS prewarm
    second (non-blocking) to avoid CPU and memory contention at boot.
    """
    from app.modules.interview.services.ollama_provider import (
        close_shared_interview_ollama_clients,
    )
    from app.modules.resume.services.llm.client import close_shared_resume_ollama_clients
    from app.modules.resume.services.llm.warmup import (
        start_resume_ollama_warmup,
        stop_resume_ollama_warmup,
    )

    if not settings.is_development():
        startup_logger = logging.getLogger("app.startup")
        if settings.SECRET_KEY == "SUPER_SECRET_KEY_FOR_JWT_DEV_MODE_CHANGE_IN_PROD_123456789":
            startup_logger.warning(
                "SECURITY WARNING: Default development SECRET_KEY is active in non-development ENVIRONMENT=%s.",
                settings.ENVIRONMENT,
            )
        if not settings.COOKIE_SECURE:
            startup_logger.warning(
                "SECURITY WARNING: COOKIE_SECURE is False in non-development ENVIRONMENT=%s.",
                settings.ENVIRONMENT,
            )

    ollama_task = None
    try:
        ollama_task = start_resume_ollama_warmup()
    except Exception:
        ollama_task = None

    async def _coordinated_ats_prewarm() -> None:
        if ollama_task is not None:
            try:
                await ollama_task
            except asyncio.CancelledError:
                raise
            except Exception:
                pass
        try:
            from app.modules.ats.services.semantic_analyzer import get_model

            await asyncio.to_thread(get_model)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass

    ats_prewarm_task = asyncio.create_task(
        _coordinated_ats_prewarm(),
        name="ats-model-prewarm",
    )

    try:
        yield
    finally:
        if not ats_prewarm_task.done():
            ats_prewarm_task.cancel()
            try:
                await ats_prewarm_task
            except asyncio.CancelledError:
                pass
        await stop_resume_ollama_warmup()
        await close_shared_resume_ollama_clients()
        await close_shared_interview_ollama_clients()
        try:
            from app.modules.coding.services.evaluation_service import stop_quarantine_reaper

            await asyncio.to_thread(stop_quarantine_reaper, timeout_sec=2.0, drain=True)
        except Exception:
            pass


app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


# CORS Middleware (registered last so it wraps responses & errors outermost)
if settings.is_development():
    origins = list(
        dict.fromkeys(
            [
                settings.FRONTEND_URL,
                "http://localhost:3000",
                "http://127.0.0.1:3000",
            ]
        )
    )
else:
    origins = [settings.FRONTEND_URL]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,  # Crucial for HTTP-only cookies
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount Routers under /api/v1
app.include_router(auth_router, prefix=settings.API_V1_STR)
app.include_router(profile_router, prefix=settings.API_V1_STR)
app.include_router(settings_router, prefix=settings.API_V1_STR)
app.include_router(resume_router, prefix=settings.API_V1_STR)
app.include_router(ats_router, prefix=settings.API_V1_STR)
app.include_router(coding_router, prefix=settings.API_V1_STR)
app.include_router(interview_router, prefix=settings.API_V1_STR)
app.include_router(dashboard_router, prefix=settings.API_V1_STR)
app.include_router(recommendations_router, prefix=settings.API_V1_STR)


@app.get("/")
async def root():
    return {
        "status": "online",
        "app": settings.PROJECT_NAME,
        "version": "1.0.0",
        "docs": "/docs",
    }


@app.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "database": "unavailable",
                "environment": settings.ENVIRONMENT,
            },
        )
    return {
        "status": "healthy",
        "database": "ok",
        "environment": settings.ENVIRONMENT,
    }
