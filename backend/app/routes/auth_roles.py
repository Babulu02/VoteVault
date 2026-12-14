import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Callable

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.aadhaar_service import (
    aadhaar_blind_index,
    encrypt_aadhaar,
    normalize_and_validate_aadhaar,
)
from app.auth.audit_service import append_audit_log, verify_audit_chain
from app.auth.otp_service import generate_otp_code, hash_otp, verify_otp_hash
from app.auth.password_service import hash_password, verify_password
from app.auth.providers import FRIENDLY_OTP_DELIVERY_ERROR, ProviderDeliveryError, build_default_providers
from app.auth.session import create_jwt
from app.config import settings
from app.db import get_db
from app.models import AdminAccount, ApproverAccount, OTPChallenge, OTPRateLimit
from app.routes.session import get_current_session, set_session_cookie

router = APIRouter(tags=["roles-auth"])

_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,64}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def require_role(*allowed_roles: str) -> Callable:
    def _dep(session: dict = Depends(get_current_session)) -> dict:
        if session.get("role") not in allowed_roles:
            raise HTTPException(status_code=403, detail="Access denied")
        return session

    return _dep


def _check_rate_limit(db: Session, key: str, max_req: int = 10, window_s: int = 300) -> None:
    window_start = _utcnow() - timedelta(seconds=window_s)
    recent = (
        db.query(OTPRateLimit)
        .filter(OTPRateLimit.key == key, OTPRateLimit.requested_at >= window_start)
        .count()
    )
    if recent >= max_req:
        raise HTTPException(status_code=429, detail="Too many requests. Try again later.")
    db.add(OTPRateLimit(key=key, requested_at=_utcnow()))


def _issue_email_otp(db: Session, subject_key: str, to_email: str, label: str) -> None:
    code = generate_otp_code()
    salt = secrets.token_bytes(16)
    otp_hash = hash_otp(code, salt)
    db.query(OTPChallenge).filter(
        OTPChallenge.voter_id == subject_key,
        OTPChallenge.used == False,  # noqa: E712
    ).update({"used": True})
    db.add(
        OTPChallenge(
            voter_id=subject_key,
            channel="email",
            salt=salt,
            otp_hash=otp_hash,
            is_fallback=False,
            attempts=0,
            max_attempts=3,
            used=False,
            expires_at=_utcnow() + timedelta(seconds=300),
        )
    )
    email_provider, _ = build_default_providers()
    try:
        email_provider.send_email(
            to_email,
            f"VoteVault {label} Verification Code",
            f"Your VoteVault 6-digit verification code is: {code}. It expires in 5 minutes.",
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


def _verify_email_otp(db: Session, subject_key: str, code: str) -> bool:
    row = (
        db.query(OTPChallenge)
        .filter(
            OTPChallenge.voter_id == subject_key,
            OTPChallenge.channel == "email",
            OTPChallenge.used == False,  # noqa: E712
        )
        .order_by(OTPChallenge.id.desc())
        .first()
    )
    if row is None or _ensure_utc(row.expires_at) < _utcnow() or row.attempts >= row.max_attempts:
        return False
    row.attempts += 1
    if not verify_otp_hash(code, row.salt, row.otp_hash):
        if row.attempts >= row.max_attempts:
            row.used = True
        return False
    row.used = True
    return True


class AdminRegisterOtpInput(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)


class AdminRegisterInput(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=12, max_length=128)
    password_confirm: str = Field(..., min_length=12, max_length=128)
    email: str = Field(..., min_length=5, max_length=255)
    aadhaar: str = Field(..., min_length=12, max_length=20)
    otp_code: str = Field(..., min_length=6, max_length=6)


class PasswordLoginInput(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)
    otp_code: str | None = None


class ApproverChangePasswordInput(BaseModel):
    new_password: str = Field(..., min_length=12, max_length=128)
    new_password_confirm: str = Field(..., min_length=12, max_length=128)


class RejectAdminInput(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


@router.post("/api/auth/admin/register-otp")
def admin_register_otp(req: AdminRegisterOtpInput, request: Request, db: Session = Depends(get_db)):
    email = req.email.strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Invalid email address")
    ip = request.client.host if request.client else "127.0.0.1"
    _check_rate_limit(db, f"admin_reg_otp:{ip}", max_req=5, window_s=300)
    _issue_email_otp(db, f"admin_reg:{email}", email, "Admin Registration")
    append_audit_log(db, email, "ADMIN_REGISTER_OTP", "SUCCESS", "Issued registration email OTP", actor_role="guest")
    db.commit()
    return {"status": "otp_sent"}


@router.post("/api/auth/admin/register")
def admin_register(req: AdminRegisterInput, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "127.0.0.1"
    _check_rate_limit(db, f"admin_reg:{ip}", max_req=10, window_s=300)

    username = req.username.strip()
    email = req.email.strip().lower()
    if not _USERNAME_RE.match(username):
        raise HTTPException(status_code=400, detail="Username must be 3-64 alphanumeric/._- characters")
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Invalid email address")
    if req.password != req.password_confirm:
        raise HTTPException(status_code=400, detail="Passwords do not match")

    try:
        aadhaar_digits = normalize_and_validate_aadhaar(req.aadhaar)
        pwd_hash = hash_password(req.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not _verify_email_otp(db, f"admin_reg:{email}", req.otp_code.strip()):
        append_audit_log(db, username, "ADMIN_REGISTER", "FAILURE", "Invalid or expired email OTP", actor_role="guest")
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid or expired email OTP")

    blind_idx = aadhaar_blind_index(aadhaar_digits)
    dup = (
        db.query(AdminAccount)
        .filter(
            (AdminAccount.username == username)
            | (AdminAccount.email == email)
            | (AdminAccount.aadhaar_blind_index == blind_idx)
        )
        .first()
    )
    if dup is not None:
        append_audit_log(db, username, "ADMIN_REGISTER", "FAILURE", "Duplicate registration attempt", actor_role="guest")
        db.commit()
        raise HTTPException(status_code=409, detail="Registration could not be completed with these details")

    admin = AdminAccount(
        username=username,
        full_name=req.full_name.strip(),
        email=email,
        aadhaar_blind_index=blind_idx,
        aadhaar_last4=aadhaar_digits[-4:],
        aadhaar_ciphertext=encrypt_aadhaar(aadhaar_digits),
        password_hash=pwd_hash,
        status="PENDING_APPROVAL",
    )
    db.add(admin)
    append_audit_log(db, username, "ADMIN_REGISTER", "SUCCESS", "Admin registered (PENDING_APPROVAL)", actor_role="admin")
    db.commit()
    return {"status": "PENDING_APPROVAL", "message": "Awaiting approval by the approver"}


@router.post("/api/auth/admin/login")
def admin_login(req: PasswordLoginInput, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "127.0.0.1"
    username = req.username.strip()
    _check_rate_limit(db, f"admin_login:{ip}", max_req=20, window_s=300)

    admin = db.query(AdminAccount).filter(AdminAccount.username == username).first()
    now = _utcnow()
    if admin is None:
        append_audit_log(db, username, "ADMIN_LOGIN", "FAILURE", "Invalid credentials", actor_role="admin")
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if admin.locked_until and _ensure_utc(admin.locked_until) > now:
        append_audit_log(db, username, "ADMIN_LOGIN", "LOCKED", "Account temporarily locked", actor_role="admin")
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not verify_password(req.password, admin.password_hash):
        admin.failed_attempts += 1
        if admin.failed_attempts >= settings.admin_max_failed_attempts:
            admin.locked_until = now + timedelta(minutes=settings.admin_lockout_minutes)
            admin.failed_attempts = 0
            append_audit_log(db, username, "ADMIN_LOGIN", "LOCKED", "Locked 15 min after 5 failures", actor_role="admin")
        else:
            append_audit_log(db, username, "ADMIN_LOGIN", "FAILURE", "Invalid password", actor_role="admin")
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if admin.status != "APPROVED":
        append_audit_log(db, username, "ADMIN_LOGIN", "FAILURE", f"Blocked login (status={admin.status})", actor_role="admin")
        db.commit()
        raise HTTPException(status_code=403, detail="Invalid credentials")

    if settings.admin_require_otp:
        subject_key = f"admin_login:{admin.username}"
        if not req.otp_code:
            _issue_email_otp(db, subject_key, admin.email, "Admin Sign-In")
            append_audit_log(db, username, "ADMIN_OTP_SENT", "SUCCESS", "Issued admin login OTP", actor_role="admin")
            db.commit()
            return {"status": "otp_required"}
        if not _verify_email_otp(db, subject_key, req.otp_code.strip()):
            append_audit_log(db, username, "ADMIN_LOGIN", "FAILURE", "Invalid admin OTP", actor_role="admin")
            db.commit()
            raise HTTPException(status_code=401, detail="Invalid credentials")

    admin.failed_attempts = 0
    admin.locked_until = None
    token = create_jwt(admin.username, "admin")
    set_session_cookie(response, token)
    append_audit_log(db, admin.username, "ADMIN_LOGIN", "SUCCESS", "Admin authenticated", actor_role="admin")
    db.commit()
    return {
        "authenticated": True,
        "role": "admin",
        "sub": admin.username,
        "full_name": admin.full_name,
        "access_token": token,
    }


@router.post("/api/auth/approver/login")
def approver_login(req: PasswordLoginInput, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "127.0.0.1"
    username = req.username.strip()
    _check_rate_limit(db, f"approver_login:{ip}", max_req=15, window_s=300)

    approver = db.query(ApproverAccount).filter(ApproverAccount.username == username).first()
    if approver is None or not verify_password(req.password, approver.password_hash):
        append_audit_log(db, username, "APPROVER_LOGIN", "FAILURE", "Invalid credentials", actor_role="approver")
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid credentials")

    subject_key = f"approver_login:{approver.username}"
    if not req.otp_code:
        _issue_email_otp(db, subject_key, approver.email, "Approver Sign-In")
        append_audit_log(db, username, "APPROVER_OTP_SENT", "SUCCESS", "Issued approver login OTP", actor_role="approver")
        db.commit()
        return {"status": "otp_required"}

    if not _verify_email_otp(db, subject_key, req.otp_code.strip()):
        append_audit_log(db, username, "APPROVER_LOGIN", "FAILURE", "Invalid approver OTP", actor_role="approver")
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid credentials")

    role = "approver_password_change" if approver.must_change_password else "approver"
    token = create_jwt(approver.username, role)
    set_session_cookie(response, token)
    append_audit_log(db, approver.username, "APPROVER_LOGIN", "SUCCESS", f"Approver authenticated (must_change_password={approver.must_change_password})", actor_role="approver")
    db.commit()
    return {
        "authenticated": True,
        "role": role,
        "sub": approver.username,
        "must_change_password": approver.must_change_password,
        "access_token": token,
    }


@router.post("/api/auth/approver/change-password")
def approver_change_password(
    req: ApproverChangePasswordInput,
    response: Response,
    db: Session = Depends(get_db),
    session: dict = Depends(require_role("approver", "approver_password_change")),
):
    if req.new_password != req.new_password_confirm:
        raise HTTPException(status_code=400, detail="Passwords do not match")
    try:
        new_hash = hash_password(req.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    approver = db.query(ApproverAccount).filter(ApproverAccount.username == session["sub"]).first()
    if approver is None:
        raise HTTPException(status_code=404, detail="Approver not found")

    approver.password_hash = new_hash
    approver.must_change_password = False
    token = create_jwt(approver.username, "approver")
    set_session_cookie(response, token)
    append_audit_log(db, approver.username, "APPROVER_PASSWORD_CHANGED", "SUCCESS", "Approver updated password", actor_role="approver")
    db.commit()
    return {"authenticated": True, "role": "approver", "sub": approver.username, "access_token": token}


@router.get("/api/approver/pending-admins")
def list_pending_admins(
    db: Session = Depends(get_db),
    _session: dict = Depends(require_role("approver")),
):
    rows = db.query(AdminAccount).filter(AdminAccount.status == "PENDING_APPROVAL").order_by(AdminAccount.created_at.asc()).all()
    return [
        {
            "id": r.id,
            "username": r.username,
            "full_name": r.full_name,
            "email": r.email,
            "aadhaar_last4": r.aadhaar_last4,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/api/approver/admins/{admin_id}/approve")
def approve_admin(
    admin_id: int,
    db: Session = Depends(get_db),
    session: dict = Depends(require_role("approver")),
):
    admin = db.query(AdminAccount).filter(AdminAccount.id == admin_id).first()
    if admin is None:
        raise HTTPException(status_code=404, detail="Admin account not found")
    admin.status = "APPROVED"
    admin.approved_by = session["sub"]
    admin.rejection_reason = None
    email_provider, _ = build_default_providers()
    email_provider.send_email(
        admin.email,
        "VoteVault Admin Account Approved",
        f"Hello {admin.full_name}, your VoteVault Electoral Authority account ({admin.username}) has been approved.",
    )
    append_audit_log(db, admin.username, "ADMIN_APPROVED", "SUCCESS", f"Approved by {session['sub']}", actor_role="approver")
    db.commit()
    return {"status": "APPROVED", "username": admin.username}


@router.post("/api/approver/admins/{admin_id}/reject")
def reject_admin(
    admin_id: int,
    req: RejectAdminInput,
    db: Session = Depends(get_db),
    session: dict = Depends(require_role("approver")),
):
    admin = db.query(AdminAccount).filter(AdminAccount.id == admin_id).first()
    if admin is None:
        raise HTTPException(status_code=404, detail="Admin account not found")
    admin.status = "REJECTED"
    admin.rejection_reason = req.reason.strip()
    email_provider, _ = build_default_providers()
    email_provider.send_email(
        admin.email,
        "VoteVault Admin Account Rejected",
        f"Hello {admin.full_name}, your VoteVault admin request ({admin.username}) was rejected: {admin.rejection_reason}",
    )
    append_audit_log(db, admin.username, "ADMIN_REJECTED", "SUCCESS", f"Rejected by {session['sub']}: {admin.rejection_reason}", actor_role="approver")
    db.commit()
    return {"status": "REJECTED", "username": admin.username}


@router.get("/api/audit/verify")
def verify_audit_log_integrity(
    db: Session = Depends(get_db),
    _session: dict = Depends(require_role("admin")),
):
    return verify_audit_chain(db)
