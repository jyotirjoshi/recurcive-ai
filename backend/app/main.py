"""
ReconcileAI - FastAPI Main Application
Complete application with all routers, middleware, and startup sequence.
"""
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from contextlib import asynccontextmanager
import structlog
import time

from app.core.config import settings
from app.db.base import engine, Base
from app.api import reconciliation
from app.api import auth
from app.api import clients
from app.api import branding
from app.api import writeback
from app.api import client_api
from app.api import webhooks
from app.tasks.scheduler import scheduler

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("application_startup", env=settings.ENV)
    Base.metadata.create_all(bind=engine)
    logger.info("database_tables_created")

    # Only start the background scheduler when NOT using SQLite
    # (SQLite has single-writer limitations that cause lock contention)
    use_scheduler = not settings.DATABASE_URL.startswith("sqlite")
    if use_scheduler:
        await scheduler.start()
        logger.info("background_scheduler_started")
    else:
        logger.info("background_scheduler_disabled",
                    reason="SQLite detected — use PostgreSQL in production")

    yield

    if use_scheduler:
        await scheduler.stop()
    logger.info("application_shutdown")


app = FastAPI(
    title=settings.APP_NAME,
    description="AI-powered automated bank reconciliation pre-processor for accounting firms",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ── Middleware ────────────────────────────────────────────────────────────────

app.add_middleware(GZipMiddleware, minimum_size=1000)

# Build allowed origins list from environment
import os as _os
_allowed_origins = [
    "http://localhost:3000",
    "http://localhost:5173",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:5173",
]
_extra = _os.environ.get("CORS_ORIGINS", "")
if _extra:
    _allowed_origins.extend([o.strip() for o in _extra.split(",") if o.strip()])

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Request-ID"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    duration = time.time() - start
    logger.info(
        "http_request",
        method=request.method,
        path=request.url.path,
        status=response.status_code,
        duration_ms=round(duration * 1000, 2),
    )
    return response


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    return response


# ── Routers ───────────────────────────────────────────────────────────────────

app.include_router(auth.router)
app.include_router(clients.router)
app.include_router(branding.router)
app.include_router(reconciliation.router)
app.include_router(writeback.router)
app.include_router(client_api.router)
app.include_router(webhooks.router)


# ── Health & Root ─────────────────────────────────────────────────────────────

@app.get("/health", tags=["system"])
async def health_check():
    return {"status": "healthy", "version": "1.0.0", "env": settings.ENV}


@app.get("/ping", tags=["system"])
async def ping():
    """Ultra-lightweight keep-alive endpoint — no DB, no auth, instant."""
    return {"pong": True}


@app.get("/", tags=["system"])
async def root():
    return {
        "service": settings.APP_NAME,
        "description": "AI-powered bank reconciliation pre-processor",
        "docs": "/docs",
        "health": "/health",
    }
