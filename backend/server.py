"""
VALUE PLUS - Retail Store Manager Reporting System
Main application entry point with modular route structure.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import logging

from core.config import CORS_ORIGINS
from core.database import close_db_connection, create_indexes, check_db_health
from services.background import start_background_tasks

# Import all route modules
from routes import auth, admin, admin_bulk, manager, head, audit, push, power, location, store_visit, promoter, incentive
from routes import ai_assistant, newsflash, pdf_routes, leads, brands, attendance, po, telegram_alerts
from routes import bot_rules, bot_connection, bot_automation, bot_analytics
from routes import promoter_payout, sales_ingest, sales_mis, incentive_targets, incentive_ai, db_snapshot, incentive_diagnostics, role_aggregator

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan - startup and shutdown events."""
    # Startup
    logger.info("Starting VALUE PLUS Retail Reporting System")

    # Create database indexes for optimized queries
    await create_indexes()

    # Start background tasks
    await start_background_tasks()
    logger.info("Background tasks started: photo cleanup, deadline notifications")

    # Auto-resume the Instagram bot if it was running before the previous
    # process died (container restart / deploy / OOM). Idempotent — does
    # nothing if the bot was manually stopped, has no session cookies, or
    # we're outside active hours.
    try:
        from services.instagram_bot import autoresume_on_startup
        resume_result = await autoresume_on_startup()
        logger.info("InstaBot autoresume: %s", resume_result)
    except Exception as e:
        logger.exception("InstaBot autoresume failed: %s", e)

    yield

    # Shutdown
    logger.info("Shutting down application")
    await close_db_connection()


# Create FastAPI application
app = FastAPI(
    title="VALUE PLUS - Retail Store Manager Reporting System",
    description="A comprehensive reporting system for retail store management",
    version="2.0.0",
    lifespan=lifespan
)

# CORS middleware — allow same-origin (relative URLs) + configured origins
_cors_raw = CORS_ORIGINS.split(',') if CORS_ORIGINS and CORS_ORIGINS != '*' else []
_cors_origins = [o.strip() for o in _cors_raw if o.strip() and '*' not in o]
_cors_patterns = [o.strip().replace('*.', '') for o in _cors_raw if '*' in o]


def _origin_allowed(origin: str) -> bool:
    if not origin:
        return True  # same-origin requests have no Origin header
    if origin in _cors_origins:
        return True
    for pat in _cors_patterns:
        if origin.endswith(pat):
            return True
    return False


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins or ['*'],
    allow_origin_regex=r'https://.*\.valueplusretail\.com' if _cors_patterns else None,
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)

# Include all routers with /api prefix
app.include_router(auth.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(admin_bulk.router, prefix="/api")
app.include_router(manager.router, prefix="/api")
app.include_router(head.router, prefix="/api")
app.include_router(audit.router, prefix="/api")
app.include_router(push.router, prefix="/api")
app.include_router(power.router, prefix="/api")
app.include_router(location.router, prefix="/api")
app.include_router(store_visit.router, prefix="/api")
app.include_router(promoter.router, prefix="/api")
app.include_router(incentive.router, prefix="/api")
app.include_router(ai_assistant.router, prefix="/api")
app.include_router(newsflash.router, prefix="/api")
app.include_router(pdf_routes.router, prefix="/api")
app.include_router(leads.router, prefix="/api")
app.include_router(brands.router, prefix="/api")
app.include_router(attendance.router, prefix="/api")
app.include_router(po.router, prefix="/api")
app.include_router(telegram_alerts.router, prefix="/api")
app.include_router(bot_rules.router, prefix="/api")
app.include_router(bot_connection.router, prefix="/api")
app.include_router(bot_automation.router, prefix="/api")
app.include_router(bot_analytics.router, prefix="/api")
app.include_router(promoter_payout.router, prefix="/api")
app.include_router(sales_ingest.router, prefix="/api")
app.include_router(sales_mis.router, prefix="/api")
app.include_router(incentive_targets.router, prefix="/api")
app.include_router(incentive_ai.router, prefix="/api")
app.include_router(db_snapshot.router, prefix="/api")
app.include_router(incentive_diagnostics.router, prefix="/api")
app.include_router(role_aggregator.router, prefix="/api")


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "VALUE PLUS - Retail Store Manager Reporting System",
        "version": "2.0.0",
        "status": "operational"
    }

@app.get("/health")
async def health_check_root():
    """Health check endpoint for Kubernetes probes."""
    return {"status": "healthy"}

@app.get("/api/health")
async def health_check():
    """Health check endpoint with database status."""
    db_healthy = await check_db_health()
    return {
        "status": "healthy" if db_healthy else "degraded",
        "database": "connected" if db_healthy else "disconnected",
        "version": "2.0.0"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
