"""FastAPI application entry point."""
import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from approval_service.config import get_settings
from approval_service.database import engine
from approval_service.routers.approval import router as approval_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

settings = get_settings()

app = FastAPI(
    title="Approval Service",
    description="Backend service for content approval workflow",
    version="1.0.0",
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else "/redoc",
)

# ---------------------------------------------------------------------------
# Health / readiness probes
# ---------------------------------------------------------------------------

@app.get("/health", tags=["ops"])
async def health() -> JSONResponse:
    """Liveness probe — returns 200 as long as the process is running."""
    return JSONResponse({"status": "ok"})


@app.get("/ready", tags=["ops"])
async def ready() -> JSONResponse:
    """Readiness probe — verifies the database is reachable."""
    try:
        async with engine.connect() as conn:
            await conn.execute(__import__("sqlalchemy").text("SELECT 1"))
        return JSONResponse({"status": "ready"})
    except Exception as exc:  # noqa: BLE001
        logging.getLogger(__name__).error("Readiness check failed: %s", exc)
        return JSONResponse({"status": "not ready", "detail": "db unreachable"}, status_code=503)


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------

app.include_router(approval_router)
