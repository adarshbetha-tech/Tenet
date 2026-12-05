import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.assistant import router as assistant_router
from app.api.v1.auth import router as auth_router
from app.api.v1.banking import router as banking_router
from app.api.v1.budgets import router as budgets_router
from app.api.v1.business import router as business_router
from app.api.v1.categories import router as categories_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.demo import router as demo_router
from app.api.v1.family import router as family_router
from app.api.v1.ingest import router as ingest_router
from app.api.v1.insights import router as insights_router
from app.api.v1.learning import router as learning_router
from app.api.v1.ledger import router as ledger_router
from app.api.v1.notifications import router as notifications_router, ws_router as notifications_ws_router
from app.api.v1.parent_minor import router as parent_minor_router
from app.api.v1.proactive import router as proactive_router
from app.api.v1.receipts import router as receipts_router
from app.api.v1.security import router as security_router
from app.api.v1.settings import router as settings_router
from app.api.v1.simulation import router as simulation_router
from app.api.v1.transactions import router as transactions_router
from app.api.v1.workspaces import router as workspaces_router
from app.core.config import settings
from app.db.init_db import init_db, seed_default_data
from app.db.session import AsyncSessionLocal, check_database_readiness


from app.services.proactive.scheduler import start_scheduler_loop, stop_scheduler_loop


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    async with AsyncSessionLocal() as db:
        await seed_default_data(db)
    if not os.environ.get("PYTEST_CURRENT_TEST") and settings.ENVIRONMENT.strip().lower() != "test":
        start_scheduler_loop(AsyncSessionLocal, interval_seconds=300)
    try:
        yield
    finally:
        await stop_scheduler_loop()


app = FastAPI(
    title=settings.APP_NAME,
    description="Intelligent financial management backend across Personal, Minor, Parent, and Business workspaces.",
    version="1.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.url.path.startswith("/api/v1/auth") or request.url.path.startswith("/api/v1/security"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response

# Include v1 Routers
app.include_router(auth_router, prefix="/api/v1")
app.include_router(banking_router, prefix="/api/v1")
app.include_router(workspaces_router, prefix="/api/v1")
app.include_router(ledger_router, prefix="/api/v1")
app.include_router(ingest_router, prefix="/api/v1")
app.include_router(transactions_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")
app.include_router(categories_router, prefix="/api/v1")
app.include_router(budgets_router, prefix="/api/v1")
app.include_router(insights_router, prefix="/api/v1")
app.include_router(family_router, prefix="/api/v1")
app.include_router(business_router, prefix="/api/v1")
app.include_router(security_router, prefix="/api/v1")
app.include_router(notifications_router, prefix="/api/v1")
app.include_router(notifications_ws_router, prefix="/api/v1")
app.include_router(parent_minor_router, prefix="/api/v1")
app.include_router(assistant_router, prefix="/api/v1")
app.include_router(learning_router, prefix="/api/v1")
app.include_router(settings_router, prefix="/api/v1")
app.include_router(simulation_router, prefix="/api/v1")
app.include_router(proactive_router, prefix="/api/v1")
app.include_router(receipts_router, prefix="/api/v1")
app.include_router(demo_router, prefix="/api/v1")


@app.get("/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
        "currency": "INR",
        "digit_grouping": "en-IN (Lakhs/Crores)",
    }


@app.get("/health/ready", tags=["Health"])
async def readiness_check():
    ready, db_info = await check_database_readiness()
    payload = {
        "status": "ready" if ready else "not_ready",
        "app": settings.APP_NAME,
        "database": db_info,
    }
    return JSONResponse(
        status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload,
    )


@app.get("/api/v1/ping", tags=["System"])
async def ping():
    return {"message": "pong", "version": "1.1.0"}
