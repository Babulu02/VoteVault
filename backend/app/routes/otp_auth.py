import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.audit_service import append_audit_log
from app.auth.otp_service import OTPService, RateLimitError, generate_otp_code, hash_otp, verify_otp_hash
from app.auth.otp_templates import format_otp_messages
from app.auth.providers import FRIENDLY_OTP_DELIVERY_ERROR, ProviderDeliveryError, build_default_providers
from app.auth.session import create_jwt
from app.config import settings
from app.db import get_db
from app.models import AuditLog, FaceStepUpToken, OTPChallenge, OTPRateLimit, Voter
from app.routes.session import get_current_session, set_session_cookie

router = APIRouter(prefix="/api/auth", tags=["otp-auth"])

_default_otp_service: OTPService | None = None


def get_otp_service() -> OTPService:
    global _default_otp_service
    if _default_otp_service is None:
        _default_otp_service = OTPService()
    return _default_otp_service


class OTPRequestInput(BaseModel):
    voter_id: str = Field(..., min_length=1, max_length=128)
    fallback: bool = False
    language: str | None = None


class OTPVerifyInput(BaseModel):
    voter_id: str = Field(..., min_length=1, max_length=128)
    email_code: str | None = None
    sms_code: str | None = None


@router.post("/otp/request")
def request_otp(
    req: OTPRequestInput,
    request: Request,
    db: Session = Depends(get_db),
    service: OTPService = Depends(get_otp_service),
):
    client_ip = request.client.host if request.client else "127.0.0.1"
    try:
        return service.request_otp(
            db,
            req.voter_id,
            client_ip=client_ip,
            fallback=req.fallback,
            language=req.language,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except RateLimitError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except ProviderDeliveryError:
        raise HTTPException(status_code=503, detail=FRIENDLY_OTP_DELIVERY_ERROR) from None


@router.post("/otp/verify")
def verify_otp(
    req: OTPVerifyInput,
    response: Response,
    db: Session = Depends(get_db),
    service: OTPService = Depends(get_otp_service),
):
    codes: dict[str, str] = {}
    if req.email_code:
        codes["email"] = req.email_code.strip()
    if req.sms_code:
        codes["sms"] = req.sms_code.strip()
    try:
        res = service.verify_otp(db, req.voter_id, codes)
        if res.get("authenticated"):
            token = create_jwt(sub=req.voter_id, role="voter")
            set_session_cookie(response, token)
            res["role"] = "voter"
            res["access_token"] = token
        return res
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


GENERIC_LOGIN_OTP_MSG = "If this Voter ID is registered, a verification code has been sent to the registered contact."


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def mask_contact_hint(channel: str | None, value: str | None) -> str | None:
    if not value:
        return None
    val = value.strip()
    if (channel or "").lower() == "email" or "@" in val:
        local, _, domain = val.partition("@")
        if not domain:
            return "***"
        if len(local) <= 2:
            masked_local = local[0] + "*" * max(1, len(local) - 1)
        else:
            masked_local = local[0] + "*" * min(4, len(local) - 2) + local[-1]
        return f"{masked_local}@{domain}"
    if len(val) <= 4:
        return "*" * len(val)
    return val[:2] + "*" * (len(val) - 6) + val[-4:] if len(val) > 6 else "*" * (len(val) - 2) + val[-2:]


class LoginOtpRequestInput(BaseModel):
    voter_id: str = Field(..., min_length=1, max_length=128)
    language: str | None = None


class LoginOtpVerifyInput(BaseModel):
    voter_id: str = Field(..., min_length=1, max_length=128)
    code: str = Field(..., min_length=6, max_length=6)


class VoteFallbackRequestInput(BaseModel):
    election_id: int = Field(..., ge=1)
    language: str | None = None


class VoteFallbackVerifyInput(BaseModel):
    election_id: int = Field(..., ge=1)
    email_code: str = Field(..., min_length=6, max_length=6)
    sms_code: str = Field(..., min_length=6, max_length=6)


@router.post("/login/otp-request")
def login_otp_request(
    req: LoginOtpRequestInput,
    request: Request,
    db: Session = Depends(get_db),
):
    """Voter-ID-only login OTP: sends only to the contact stored at registration, never client-supplied."""
    voter_id = req.voter_id.strip()
    client_ip = request.client.host if request.client else "127.0.0.1"
    window_start = _utcnow() - timedelta(seconds=settings.otp_rate_limit_window_seconds)

    for key in (f"login_otp:{voter_id}", f"login_otp_ip:{client_ip}"):
        cnt = (
            db.query(OTPRateLimit)
            .filter(OTPRateLimit.key == key, OTPRateLimit.requested_at >= window_start)
            .count()
        )
        if cnt >= settings.otp_rate_limit_max:
            append_audit_log(db, voter_id, "LOGIN_OTP_REQUEST", "FAILURE", f"Rate limit exceeded ({key})", actor_role="guest")
            db.commit()
            raise HTTPException(status_code=429, detail="Too many OTP requests. Try again later.")

    voter = db.query(Voter).filter(Voter.voter_id == voter_id).first()
    if voter is None:
        append_audit_log(db, voter_id, "LOGIN_OTP_REQUEST", "FAILURE", "Unknown Voter ID", actor_role="guest")
        db.commit()
        return {"status": "ok", "message": GENERIC_LOGIN_OTP_MSG, "masked_contact": None}

    channel = (voter.contact_channel or ("email" if voter.email else "sms")).lower()
    target = voter.contact_value or (voter.email if channel == "email" else voter.phone)
    if not target:
        append_audit_log(db, voter_id, "LOGIN_OTP_REQUEST", "FAILURE", "No registered contact on file", actor_role="guest")
        db.commit()
        return {"status": "ok", "message": GENERIC_LOGIN_OTP_MSG, "masked_contact": None}

    now = _utcnow()
    db.add(OTPRateLimit(key=f"login_otp:{voter_id}", requested_at=now))
    db.add(OTPRateLimit(key=f"login_otp_ip:{client_ip}", requested_at=now))

    code = generate_otp_code()
    salt = secrets.token_bytes(16)
    otp_hash = hash_otp(code, salt)
    ttl = settings.otp_expiry_seconds
    lang = req.language or voter.preferred_language or "en"
    if req.language:
        voter.preferred_language = req.language

    db.query(OTPChallenge).filter(
        OTPChallenge.voter_id == voter_id,
        OTPChallenge.used == False,  # noqa: E712
    ).update({"used": True})
    db.add(
        OTPChallenge(
            voter_id=voter_id,
            channel=channel,
            salt=salt,
            otp_hash=otp_hash,
            is_fallback=False,
            attempts=0,
            max_attempts=settings.otp_max_attempts,
            used=False,
            expires_at=now + timedelta(seconds=ttl),
        )
    )

    email_prov, sms_prov = build_default_providers()
    msg_texts = format_otp_messages(lang, code, ttl)
    try:
        if channel == "email":
            email_prov.send_email(target, msg_texts["email_subject"], msg_texts["email_body"])
        else:
            sms_prov.send_sms(target, msg_texts["sms_body"])
    except ProviderDeliveryError as exc:
        db.rollback()
        append_audit_log(db, voter_id, "OTP_DELIVERY_FAILED", "FAILURE", f"Provider delivery failed: {exc.provider}:{exc.reason_code}", actor_role="guest")
        db.commit()
        raise HTTPException(status_code=503, detail=FRIENDLY_OTP_DELIVERY_ERROR) from None

    append_audit_log(db, voter_id, "LOGIN_OTP_REQUEST", "SUCCESS", f"Issued login OTP via stored {channel}", actor_role="guest")
    db.commit()
    return {
        "status": "ok",
        "message": GENERIC_LOGIN_OTP_MSG,
        "masked_contact": mask_contact_hint(channel, target),
    }


@router.post("/login/otp-verify")
def login_otp_verify(
    req: LoginOtpVerifyInput,
    response: Response,
    db: Session = Depends(get_db),
):
    voter_id = req.voter_id.strip()
    voter = db.query(Voter).filter(Voter.voter_id == voter_id).first()
    if voter is None:
        append_audit_log(db, voter_id, "LOGIN_OTP_VERIFY", "FAILURE", "Unknown Voter ID", actor_role="guest")
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid or expired verification code")

    row = (
        db.query(OTPChallenge)
        .filter(OTPChallenge.voter_id == voter_id, OTPChallenge.used == False)  # noqa: E712
        .order_by(OTPChallenge.id.desc())
        .first()
    )
    if row is None or _ensure_utc(row.expires_at) < _utcnow() or row.attempts >= row.max_attempts:
        append_audit_log(db, voter_id, "LOGIN_OTP_VERIFY", "FAILURE", "OTP missing, expired, or max attempts exceeded", actor_role="guest")
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid or expired verification code")

    if not verify_otp_hash(req.code.strip(), row.salt, row.otp_hash):
        row.attempts += 1
        if row.attempts >= row.max_attempts:
            row.used = True
        append_audit_log(db, voter_id, "LOGIN_OTP_VERIFY", "FAILURE", f"Invalid OTP attempt {row.attempts}/{row.max_attempts}", actor_role="guest")
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid or expired verification code")

    row.used = True
    voter.otp_verified = True
    token = create_jwt(sub=voter.voter_id, role="voter")
    set_session_cookie(response, token)
    append_audit_log(db, voter.voter_id, "LOGIN_OTP_VERIFY", "SUCCESS", "Voter logged in via Voter ID + OTP", actor_role="voter")
    db.commit()
    return {
        "authenticated": True,
        "role": "voter",
        "sub": voter.voter_id,
        "full_name": voter.full_name,
        "access_token": token,
    }


@router.post("/vote-fallback/request")
def request_vote_fallback_otp(
    req: VoteFallbackRequestInput,
    request: Request,
    db: Session = Depends(get_db),
    session: dict = Depends(get_current_session),
):
    """Stricter vote-time OTP fallback (both channels) after 3 failed face attempts for this election."""
    if session.get("role") != "voter":
        raise HTTPException(status_code=403, detail="Voter session required")
    voter_id = session["sub"]
    voter = db.query(Voter).filter(Voter.voter_id == voter_id).first()
    if voter is None:
        raise HTTPException(status_code=404, detail="Voter not found")

    triggered = (
        db.query(AuditLog)
        .filter(
            AuditLog.voter_id == voter_id,
            AuditLog.result == "FALLBACK_TRIGGERED",
            AuditLog.reason.like(f"%election={req.election_id}%"),
        )
        .first()
    )
    if triggered is None:
        raise HTTPException(status_code=403, detail="OTP fallback is only available after 3 failed face attempts for this election")

    client_ip = request.client.host if request.client else "127.0.0.1"
    svc = OTPService()
    try:
        res = svc.request_otp(db, voter_id, client_ip=client_ip, fallback=True, language=req.language)
        return res
    except RateLimitError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except ProviderDeliveryError:
        raise HTTPException(status_code=503, detail=FRIENDLY_OTP_DELIVERY_ERROR) from None


@router.post("/vote-fallback/verify")
def verify_vote_fallback_otp(
    req: VoteFallbackVerifyInput,
    db: Session = Depends(get_db),
    session: dict = Depends(get_current_session),
):
    if session.get("role") != "voter":
        raise HTTPException(status_code=403, detail="Voter session required")
    voter_id = session["sub"]

    svc = OTPService()
    res = svc.verify_otp(db, voter_id, {"email": req.email_code.strip(), "sms": req.sms_code.strip()})
    if not res.get("authenticated"):
        raise HTTPException(status_code=401, detail=res.get("reason") or "Invalid fallback OTP")

    jti = secrets.token_hex(16)
    now = _utcnow()
    expires_at = now + timedelta(seconds=120)
    db.add(
        FaceStepUpToken(
            jti=jti,
            voter_id=voter_id,
            election_id=req.election_id,
            mode="fallback",
            used=False,
            expires_at=expires_at,
        )
    )
    token = create_jwt(
        sub=voter_id,
        role="vote_face_stepup",
        ttl_seconds=120,
        extra_claims={"jti": jti, "election_id": req.election_id, "mode": "fallback"},
    )
    append_audit_log(
        db,
        voter_id,
        "FALLBACK_OTP_USED",
        "SUCCESS",
        f"Issued vote fallback step-up token for election={req.election_id}",
        actor_role="voter",
    )
    db.commit()
    return {"verified": True, "face_token": token, "expires_in_seconds": 120, "mode": "fallback"}


@router.get("/admin/fallback-events")
def list_fallback_events(db: Session = Depends(get_db)):
    """Admin-visible view of voters locked out of face auth and OTP fallback audit events."""
    flagged_voters = (
        db.query(Voter)
        .filter((Voter.face_locked == True) | (Voter.otp_fallback_triggered == True))  # noqa: E712
        .all()
    )
    fallback_logs = (
        db.query(AuditLog)
        .filter(
            AuditLog.action.in_(["FALLBACK_OTP_REQUEST", "FALLBACK_OTP_VERIFY", "FALLBACK_OTP_USED"])
            | (AuditLog.result == "FALLBACK_TRIGGERED")
        )
        .order_by(AuditLog.id.desc())
        .limit(100)
        .all()
    )
    return {
        "flagged_voters": [
            {
                "voter_id": v.voter_id,
                "voter_commitment": v.voter_commitment,
                "failed_face_attempts": v.failed_face_attempts,
                "face_locked": v.face_locked,
                "otp_fallback_triggered": v.otp_fallback_triggered,
            }
            for v in flagged_voters
        ],
        "audit_events": [
            {
                "id": log.id,
                "voter_id": log.voter_id,
                "action": log.action,
                "result": log.result,
                "reason": log.reason,
                "timestamp": log.timestamp.isoformat(),
            }
            for log in fallback_logs
        ],
    }
