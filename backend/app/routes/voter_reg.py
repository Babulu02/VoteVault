import hashlib
import re
import secrets
import string
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.aadhaar_service import (
    aadhaar_blind_index,
    encrypt_aadhaar,
    normalize_and_validate_aadhaar,
)
from app.auth.audit_service import append_audit_log
from app.auth.demo_guards import verify_registration_access_code, verify_turnstile
from app.auth.otp_service import generate_otp_code, hash_otp, verify_otp_hash
from app.auth.pin_service import hash_pin
from app.auth.providers import FRIENDLY_OTP_DELIVERY_ERROR, ProviderDeliveryError, build_default_providers
from app.auth.session import create_jwt, decode_jwt
from app.biometrics.service import FaceAuthService
from app.config import settings
from app.crypto.vault import encrypt_embedding
from app.db import get_db
from app.models import EncryptedEmbedding, OTPChallenge, OTPRateLimit, Voter
from app.routes.face_auth import get_face_service

router = APIRouter(prefix="/api/voter", tags=["voter-registration"])

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")
_DOB_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

GENERIC_FORGOT_REQ_MSG = "If an account matches, a verification code has been sent."
GENERIC_FORGOT_VER_MSG = "If verified, your Voter ID has been sent to your registered contact."


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _check_rate_limit(db: Session, key: str, max_req: int = 5, window_s: int = 300) -> None:
    window_start = _utcnow() - timedelta(seconds=window_s)
    recent = (
        db.query(OTPRateLimit)
        .filter(OTPRateLimit.key == key, OTPRateLimit.requested_at >= window_start)
        .count()
    )
    if recent >= max_req:
        raise HTTPException(status_code=429, detail="Too many requests. Try again later.")
    db.add(OTPRateLimit(key=key, requested_at=_utcnow()))


def _validate_contact(channel: str, value: str) -> str:
    ch = channel.strip().lower()
    val = value.strip()
    if ch == "email":
        val = val.lower()
        if not _EMAIL_RE.match(val):
            raise ValueError("Enter a valid email address")
        return val
    if ch == "sms":
        if not _E164_RE.match(val):
            raise ValueError("Enter mobile number in E.164 format (e.g. +919876543210)")
        return val
    raise ValueError("Contact channel must be 'email' or 'sms'")


def _verify_adult_dob(dob_str: str) -> datetime:
    if not _DOB_RE.match(dob_str.strip()):
        raise ValueError("Date of birth must be in YYYY-MM-DD format")
    year, month, day = map(int, dob_str.strip().split("-"))
    dob = date(year, month, day)
    today = _utcnow().date()
    if dob > today:
        raise ValueError("Date of birth cannot be in the future")
    age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    if age < 18:
        raise ValueError("You must be at least 18 years old to register")
    return _utcnow()


def generate_voter_id() -> str:
    letters = "".join(secrets.choice(string.ascii_uppercase) for _ in range(3))
    digits = "".join(secrets.choice(string.digits) for _ in range(3))
    return f"{letters}{digits}"


def _issue_channel_otp(db: Session, subject_key: str, channel: str, target: str, purpose: str) -> None:
    code = generate_otp_code()
    salt = secrets.token_bytes(16)
    otp_hash = hash_otp(code, salt)
    db.query(OTPChallenge).filter(
        OTPChallenge.voter_id == subject_key,
        OTPChallenge.channel == channel,
        OTPChallenge.used == False,  # noqa: E712
    ).update({"used": True})
    db.add(
        OTPChallenge(
            voter_id=subject_key,
            channel=channel,
            salt=salt,
            otp_hash=otp_hash,
            is_fallback=False,
            attempts=0,
            max_attempts=3,
            used=False,
            expires_at=_utcnow() + timedelta(seconds=settings.otp_expiry_seconds),
        )
    )
    email_prov, sms_prov = build_default_providers()
    try:
        if channel == "email":
            email_prov.send_email(
                target,
                f"VoteVault {purpose} Verification Code",
                f"Your VoteVault 6-digit verification code is: {code}. It expires in 5 minutes.",
            )
        else:
            sms_prov.send_sms(
                target,
                f"VoteVault {purpose} code: {code}. Expires in 5 minutes.",
            )
    except ProviderDeliveryError as exc:
        db.rollback()
        append_audit_log(
            db,
            subject_key,
            "OTP_DELIVERY_FAILED",
            "FAILURE",
            f"Provider delivery failed: {exc.provider}:{exc.reason_code}",
            actor_role="guest",
        )
        db.commit()
        raise HTTPException(status_code=503, detail=FRIENDLY_OTP_DELIVERY_ERROR) from None


def _consume_channel_otp(db: Session, subject_key: str, channel: str, code: str) -> bool:
    row = (
        db.query(OTPChallenge)
        .filter(
            OTPChallenge.voter_id == subject_key,
            OTPChallenge.channel == channel,
            OTPChallenge.used == False,  # noqa: E712
        )
        .order_by(OTPChallenge.id.desc())
        .first()
    )
    if row is None or _ensure_utc(row.expires_at) < _utcnow() or row.attempts >= row.max_attempts:
        return False
    row.attempts += 1
    if not verify_otp_hash(code.strip(), row.salt, row.otp_hash):
        if row.attempts >= row.max_attempts:
            row.used = True
        return False
    row.used = True
    return True


class VoterRegOtpInput(BaseModel):
    contact_channel: str = Field(..., pattern="^(email|sms)$")
    contact_value: str = Field(..., min_length=4, max_length=255)
    access_code: str | None = None
    turnstile_token: str | None = None


class VoterRegisterInput(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=255)
    date_of_birth: str = Field(..., min_length=10, max_length=10)
    aadhaar: str = Field(..., min_length=12, max_length=20)
    contact_channel: str = Field(..., pattern="^(email|sms)$")
    contact_value: str = Field(..., min_length=4, max_length=255)
    otp_code: str | None = Field(default=None, min_length=6, max_length=6)
    verification_token: str | None = None
    consent_accepted: bool
    consent_text: str = Field(default="I have read and agree to the Privacy Policy and consent to face scanning.")
    frames: dict[str, str | list[str]]
    pin: str | None = Field(default=None, min_length=4, max_length=4)
    pin_confirm: str | None = Field(default=None, min_length=4, max_length=4)
    language: str = "en"
    access_code: str | None = None
    turnstile_token: str | None = None


class ForgotIdRequestInput(BaseModel):
    contact_channel: str = Field(..., pattern="^(email|sms)$")
    contact_value: str = Field(..., min_length=4, max_length=255)


class ForgotIdVerifyInput(BaseModel):
    contact_channel: str = Field(..., pattern="^(email|sms)$")
    contact_value: str = Field(..., min_length=4, max_length=255)
    otp_code: str = Field(..., min_length=6, max_length=6)


@router.post("/register/otp")
def send_voter_registration_otp(req: VoterRegOtpInput, request: Request, db: Session = Depends(get_db)):
    verify_registration_access_code(request, req.access_code)
    verify_turnstile(request, req.turnstile_token)
    try:
        contact_val = _validate_contact(req.contact_channel, req.contact_value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ip = request.client.host if request.client else "127.0.0.1"
    _check_rate_limit(db, f"vreg_otp_ip:{ip}", max_req=8, window_s=300)
    _check_rate_limit(db, f"vreg_otp:{req.contact_channel}:{contact_val}", max_req=5, window_s=300)

    _issue_channel_otp(
        db,
        f"vreg:{req.contact_channel}:{contact_val}",
        req.contact_channel,
        contact_val,
        "Voter Registration",
    )
    append_audit_log(db, None, "VOTER_REG_OTP", "SUCCESS", f"Issued registration OTP on {req.contact_channel}", actor_role="guest")
    db.commit()
    return {"status": "otp_sent", "channel": req.contact_channel}


@router.post("/register/verify-otp")
def verify_voter_registration_otp(req: ForgotIdVerifyInput, request: Request, db: Session = Depends(get_db)):
    try:
        contact_val = _validate_contact(req.contact_channel, req.contact_value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ip = request.client.host if request.client else "127.0.0.1"
    _check_rate_limit(db, f"vreg_verify_ip:{ip}", max_req=15, window_s=300)

    subject_key = f"vreg:{req.contact_channel}:{contact_val}"
    if not _consume_channel_otp(db, subject_key, req.contact_channel, req.otp_code):
        append_audit_log(db, None, "VOTER_REG_OTP_VERIFY", "FAILURE", "Invalid or expired contact OTP", actor_role="guest")
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid or expired verification code")

    append_audit_log(db, None, "VOTER_REG_OTP_VERIFY", "SUCCESS", f"Verified registration OTP on {req.contact_channel}", actor_role="guest")
    db.commit()
    token = create_jwt(subject_key, "voter_reg_verified", ttl_seconds=1800)
    return {"verified": True, "verification_token": token}


@router.post("/register")
def register_voter(
    req: VoterRegisterInput,
    request: Request,
    db: Session = Depends(get_db),
    face_service: FaceAuthService = Depends(get_face_service),
):
    ip = request.client.host if request.client else "127.0.0.1"
    _check_rate_limit(db, f"vreg_ip:{ip}", max_req=10, window_s=300)
    verify_registration_access_code(request, req.access_code)
    verify_turnstile(request, req.turnstile_token)

    if not req.consent_accepted:
        raise HTTPException(status_code=400, detail="Privacy policy and face scanning consent must be accepted")

    try:
        contact_val = _validate_contact(req.contact_channel, req.contact_value)
        age_verified_at = _verify_adult_dob(req.date_of_birth)
        aadhaar_digits = normalize_and_validate_aadhaar(req.aadhaar)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    pin_hash_val: str | None = None
    if settings.pin_enabled:
        if not req.pin or not req.pin_confirm:
            raise HTTPException(status_code=400, detail="4-digit PIN and confirmation are required")
        if req.pin != req.pin_confirm:
            raise HTTPException(status_code=400, detail="PIN confirmation does not match")
        try:
            pin_hash_val = hash_pin(req.pin)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    subject_key = f"vreg:{req.contact_channel}:{contact_val}"
    verified_via_token = False
    if req.verification_token:
        try:
            claims = decode_jwt(req.verification_token)
            if claims.get("role") == "voter_reg_verified" and claims.get("sub") == subject_key:
                verified_via_token = True
        except Exception:
            verified_via_token = False

    if not verified_via_token:
        if not req.otp_code or not _consume_channel_otp(db, subject_key, req.contact_channel, req.otp_code):
            append_audit_log(db, None, "VOTER_REGISTER", "FAILURE", "Invalid or expired contact OTP", actor_role="guest")
            db.commit()
            raise HTTPException(status_code=400, detail="Invalid or expired verification code")

    blind_idx = aadhaar_blind_index(aadhaar_digits)
    if db.query(Voter).filter(Voter.aadhaar_blind_index == blind_idx).first() is not None:
        append_audit_log(db, None, "VOTER_REGISTER", "FAILURE", "Duplicate registration rejected", actor_role="guest")
        db.commit()
        raise HTTPException(status_code=409, detail="Registration could not be completed with these details")

    try:
        embeddings = face_service.extract_and_check_unique_poses(db, req.frames)
    except FileExistsError as exc:
        append_audit_log(db, None, "VOTER_REGISTER", "FAILURE", "Duplicate face rejected", actor_role="guest")
        db.commit()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        append_audit_log(db, None, "VOTER_REGISTER", "FAILURE", str(exc), actor_role="guest")
        db.commit()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    consent_at = _utcnow()
    consent_hash = hashlib.sha256(
        f"{settings.consent_version}:{req.consent_text.strip()}".encode("utf-8")
    ).hexdigest()

    aadhaar_ct = encrypt_aadhaar(aadhaar_digits)
    voter: Voter | None = None
    for _ in range(10):
        candidate_id = generate_voter_id()
        commitment = "0x" + hashlib.sha256(candidate_id.encode("utf-8")).hexdigest()
        voter = Voter(
            voter_id=candidate_id,
            voter_commitment=commitment,
            full_name=req.full_name.strip(),
            aadhaar_blind_index=blind_idx,
            aadhaar_last4=aadhaar_digits[-4:],
            aadhaar_ciphertext=aadhaar_ct,
            contact_channel=req.contact_channel,
            contact_value=contact_val,
            email=contact_val if req.contact_channel == "email" else None,
            phone=contact_val if req.contact_channel == "sms" else None,
            is_adult=True,
            age_verified_at=age_verified_at,
            consent_version=settings.consent_version,
            consent_at=consent_at,
            consent_hash=consent_hash,
            preferred_language=req.language or "en",
            status="ACTIVE",
            pin_hash=pin_hash_val,
        )
        try:
            with db.begin_nested():
                db.add(voter)
                db.flush()
            break
        except IntegrityError:
            voter = None
            continue

    if voter is None:
        raise HTTPException(status_code=500, detail="Could not generate unique Voter ID; please try again")

    for pose, emb in embeddings.items():
        nonce, ciphertext = encrypt_embedding(emb)
        db.add(
            EncryptedEmbedding(
                voter_id=voter.id,
                pose=pose,
                nonce=nonce,
                ciphertext=ciphertext,
            )
        )

    email_prov, sms_prov = build_default_providers()
    if req.contact_channel == "email":
        email_prov.send_email(
            contact_val,
            "Your VoteVault Voter ID",
            f"Registration complete! Your VoteVault Voter ID is: {voter.voter_id}. Save this ID; you need it to log in.",
        )
    else:
        sms_prov.send_sms(
            contact_val,
            f"VoteVault registration complete! Your Voter ID is: {voter.voter_id}. Save it to log in.",
        )

    append_audit_log(db, voter.voter_id, "VOTER_REGISTER", "SUCCESS", "Voter registered with consent, face, and PIN", actor_role="voter")
    db.commit()
    return {
        "status": "registered",
        "voter_id": voter.voter_id,
        "voter_commitment": voter.voter_commitment,
        "aadhaar_last4": voter.aadhaar_last4,
    }


@router.post("/forgot-id/request")
def forgot_voter_id_request(req: ForgotIdRequestInput, request: Request, db: Session = Depends(get_db)):
    try:
        contact_val = _validate_contact(req.contact_channel, req.contact_value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ip = request.client.host if request.client else "127.0.0.1"
    _check_rate_limit(db, f"forgot_id_ip:{ip}", max_req=5, window_s=300)
    _check_rate_limit(db, f"forgot_id:{req.contact_channel}:{contact_val}", max_req=3, window_s=300)

    voter = (
        db.query(Voter)
        .filter(Voter.contact_channel == req.contact_channel, Voter.contact_value == contact_val)
        .first()
    )
    if voter is not None:
        _issue_channel_otp(
            db,
            f"forgot:{req.contact_channel}:{contact_val}",
            req.contact_channel,
            contact_val,
            "Voter ID Recovery",
        )
    append_audit_log(db, None, "FORGOT_ID_REQUEST", "SUCCESS", f"Processed recovery request on {req.contact_channel}", actor_role="guest")
    db.commit()
    return {"status": "ok", "message": GENERIC_FORGOT_REQ_MSG}


@router.post("/forgot-id/verify")
def forgot_voter_id_verify(req: ForgotIdVerifyInput, request: Request, db: Session = Depends(get_db)):
    try:
        contact_val = _validate_contact(req.contact_channel, req.contact_value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ip = request.client.host if request.client else "127.0.0.1"
    _check_rate_limit(db, f"forgot_ver_ip:{ip}", max_req=10, window_s=300)

    voter = (
        db.query(Voter)
        .filter(Voter.contact_channel == req.contact_channel, Voter.contact_value == contact_val)
        .first()
    )
    if voter is not None and _consume_channel_otp(db, f"forgot:{req.contact_channel}:{contact_val}", req.contact_channel, req.otp_code):
        email_prov, sms_prov = build_default_providers()
        try:
            if req.contact_channel == "email":
                email_prov.send_email(
                    contact_val,
                    "Your VoteVault Voter ID Recovery",
                    f"Your VoteVault Voter ID is: {voter.voter_id}.",
                )
            else:
                sms_prov.send_sms(contact_val, f"Your VoteVault Voter ID is: {voter.voter_id}.")
        except ProviderDeliveryError as exc:
            db.rollback()
            append_audit_log(
                db,
                None,
                "OTP_DELIVERY_FAILED",
                "FAILURE",
                f"Provider delivery failed: {exc.provider}:{exc.reason_code}",
                actor_role="guest",
            )
            db.commit()
            raise HTTPException(status_code=503, detail=FRIENDLY_OTP_DELIVERY_ERROR) from None
        append_audit_log(db, voter.voter_id, "FORGOT_ID_VERIFY", "SUCCESS", f"Dispatched Voter ID to {req.contact_channel}", actor_role="voter")
    else:
        append_audit_log(db, None, "FORGOT_ID_VERIFY", "FAILURE", f"Recovery verification attempt on {req.contact_channel}", actor_role="guest")

    db.commit()
    return {"status": "ok", "message": GENERIC_FORGOT_VER_MSG}
