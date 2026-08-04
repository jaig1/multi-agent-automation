"""
FastAPI application entry point for the Multi-Agent Business Process Automation Platform.

Includes all routers, configures CORS, and exports the Mangum handler for Vercel serverless.
"""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from mangum import Mangum

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# ── Import Routers ─────────────────────────────────────────────────────────────
from api.routers.workflows import router as workflows_router
from api.routers.approvals import router as approvals_router
from api.routers.rag import router as rag_router
from api.routers.audit import router as audit_router
from api.routers.metrics import router as metrics_router
from api.routers.auth import router as auth_router


# ── Lifespan ───────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize and teardown application resources."""
    # Startup: initialize DB connection pool
    try:
        from api.db.connection import init_pool
        init_pool(min_conn=1, max_conn=5)
        logger.info("Database connection pool initialized")
    except Exception as e:
        logger.warning("Could not initialize DB pool (expected in serverless cold start): %s", e)

    yield

    # Shutdown: close connection pool
    try:
        from api.db.connection import close_pool
        close_pool()
        logger.info("Database connection pool closed")
    except Exception:
        pass


# ── FastAPI App ────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Multi-Agent Business Process Automation Platform",
    description=(
        "An enterprise-grade multi-agent platform for automating HR, IT, Finance, "
        "and Customer Operations workflows using LLM agents with RAG and human-in-the-loop approvals."
    ),
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

# ── CORS ───────────────────────────────────────────────────────────────────────

ALLOWED_ORIGINS = [
    "http://localhost:5173",       # Vite dev server
    "http://localhost:3000",       # Alternative dev port
    "http://127.0.0.1:5173",
    "http://127.0.0.1:3000",
    "https://*.vercel.app",        # Vercel preview deployments
]

# Add any additional origins from env
extra_origins = os.getenv("CORS_ORIGINS", "").split(",")
ALLOWED_ORIGINS.extend([o.strip() for o in extra_origins if o.strip()])

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Workflow-Id", "X-Session-Id"],
)

# ── Include Routers ────────────────────────────────────────────────────────────

app.include_router(auth_router)
app.include_router(workflows_router)
app.include_router(approvals_router)
app.include_router(rag_router)
app.include_router(audit_router)
app.include_router(metrics_router)


# ── Health Check ───────────────────────────────────────────────────────────────

@app.get("/api/health", tags=["system"])
async def health_check():
    """Health check endpoint. Verifies DB connectivity."""
    db_ok = False
    db_error = None

    try:
        from api.db.connection import execute_one
        result = execute_one("SELECT 1 as ok")
        db_ok = result is not None and result.get("ok") == 1
    except Exception as e:
        db_error = str(e)

    return {
        "status": "healthy" if db_ok else "degraded",
        "database": "connected" if db_ok else f"error: {db_error}",
        "version": "1.0.0",
        "agents": ["hr_agent", "it_agent", "finance_agent", "customer_agent"],
        "features": ["rag", "approvals", "audit", "streaming_sse"],
    }


@app.get("/api", tags=["system"])
async def api_root():
    """API root - returns platform info."""
    return {
        "name": "Multi-Agent Business Process Automation Platform",
        "version": "1.0.0",
        "endpoints": {
            "auth": "/api/auth",
            "workflows": "/api/workflows",
            "approvals": "/api/approvals",
            "rag": "/api/rag",
            "audit": "/api/audit",
            "metrics": "/api/metrics",
            "docs": "/api/docs",
        },
    }


# ── Mangum Handler (Vercel Serverless) ────────────────────────────────────────

handler = Mangum(app, lifespan="off")
