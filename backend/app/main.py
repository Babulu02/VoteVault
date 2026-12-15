import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text

from app.auth.demo_guards import validate_production_startup
from app.auth.providers import validate_startup_email_provider
from app.config import settings
from app.crypto.chain_relayer import get_deployment_config
from app.crypto.paillier_service import PaillierService
from app.crypto.tally_scheduler import start_scheduler, stop_scheduler
from app.db import Base, SessionLocal, engine, warmup_db_with_retry
from app.routes.auth_roles import router as auth_roles_router
from app.routes.chatbot import router as chatbot_router
from app.routes.election import mark_stale_elections_on_startup, router as election_router
from app.routes.face_auth import router as face_auth_router
from app.routes.otp_auth import router as otp_auth_router
from app.routes.session import router as session_router
from app.routes.vote_auth import router as vote_auth_router
from app.routes.voter_reg import router as voter_reg_router


def _ensure_voter_pin_columns() -> None:
    insp = inspect(engine)
    if "voters" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("voters")}
    with engine.begin() as conn:
        if "pin_hash" not in cols:
            conn.execute(text("ALTER TABLE voters ADD COLUMN pin_hash TEXT"))
        if "pin_failed_attempts" not in cols:
            conn.execute(text("ALTER TABLE voters ADD COLUMN pin_failed_attempts INTEGER NOT NULL DEFAULT 0"))
        if "pin_locked" not in cols:
            conn.execute(text("ALTER TABLE voters ADD COLUMN pin_locked BOOLEAN NOT NULL DEFAULT FALSE"))

    if "elections" in insp.get_table_names():
        el_cols = {c["name"] for c in insp.get_columns("elections")}
        with engine.begin() as conn:
            if "contract_address" not in el_cols:
                conn.execute(text("ALTER TABLE elections ADD COLUMN contract_address VARCHAR(42)"))
            if "deployment_id" not in el_cols:
                conn.execute(text("ALTER TABLE elections ADD COLUMN deployment_id VARCHAR(64)"))
            if "chain_id" not in el_cols:
                conn.execute(text("ALTER TABLE elections ADD COLUMN chain_id INTEGER"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    active_email_provider = validate_startup_email_provider()
    logging.getLogger("evoting.otp").info("Active email provider: %s", active_email_provider)
    if settings.app_env.lower() == "production":
        prod_errors = validate_production_startup()
        if prod_errors:
            raise RuntimeError("Production startup check failed: " + "; ".join(prod_errors))
        PaillierService().ensure_keys()
    warmup_db_with_retry()
    if settings.app_env.lower() != "production":
        Base.metadata.create_all(bind=engine)
        _ensure_voter_pin_columns()
    with SessionLocal() as db:
        mark_stale_elections_on_startup(db)
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


def build_cors_origins() -> list[str]:
    origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
    if settings.app_env.lower() == "production" and (not origins or any(o == "*" for o in origins)):
        raise RuntimeError("CORS_ORIGINS must be an explicit allow-list in production")
    return origins


app = FastAPI(
    title="VoteVault API",
    version="0.12.0",
    description="VoteVault backend API for multi-pose face auth, dual-channel OTP, Paillier HE, and grounded FAQ RAG.",
    lifespan=lifespan,
)

origins = build_cors_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Registration-Code", "CF-Turnstile-Response"],
)

app.include_router(face_auth_router)
app.include_router(otp_auth_router)
app.include_router(election_router)
app.include_router(chatbot_router)
app.include_router(session_router)
app.include_router(vote_auth_router)
app.include_router(auth_roles_router)
app.include_router(voter_reg_router)


@app.api_route("/", methods=["GET", "HEAD"])
@app.api_route("/health", methods=["GET", "HEAD"])
def health_check() -> dict[str, str]:
    """Liveness probe for the e-voting backend."""
    return {"status": "ok", "service": "evoting-backend"}


@app.get("/api/config")
def get_public_chain_config() -> dict:
    """Returns deployment/chain config so voters never enter or manage contract addresses."""
    return get_deployment_config()
