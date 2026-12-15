import secrets
from datetime import datetime, timedelta, timezone

from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.otp_service import generate_otp_code, hash_otp, verify_otp_hash
from app.auth.providers import FRIENDLY_OTP_DELIVERY_ERROR, ProviderDeliveryError, build_default_providers
from app.auth.session import create_jwt, decode_jwt
from app.config import settings
from app.db import get_db
from app.models import AdminNonce, AuditLog, EncryptedEmbedding, OTPChallenge, Voter

router = APIRouter(prefix="/api/session", tags=["session"])
COOKIE_NAME = "vv_session"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _cookie_security_params() -> dict:
    is_prod = settings.app_env.lower() == "production"
    secure = settings.cookie_secure if settings.cookie_secure is not None else is_prod
    samesite = (settings.cookie_samesite or "lax").strip().lower()
    if samesite not in ("lax", "strict", "none"):
        samesite = "lax"
    if samesite == "none":
        secure = True
    return {"httponly": True, "secure": secure, "samesite": samesite, "path": "/"}


def set_session_cookie(response: Response, token: str) -> None:
    params = _cookie_security_params()
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=settings.session_ttl_seconds,
        **params,
    )


def get_current_session(request: Request) -> dict:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        return decode_jwt(token)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


class VoterStatusRequest(BaseModel):
    voter_id: str = Field(..., min_length=1, max_length=128)


class AdminNonceRequest(BaseModel):
    address: str = Field(..., min_length=42, max_length=64)


class AdminVerifySigRequest(BaseModel):
    address: str = Field(..., min_length=42, max_length=64)
    nonce: str = Field(..., min_length=8, max_length=64)
    signature: str = Field(..., min_length=10)


class AdminVerifyOtpRequest(BaseModel):
    address: str = Field(..., min_length=42, max_length=64)
    email_code: str = Field(..., min_length=6, max_length=6)


@router.post("/voter-status")
def voter_status(req: VoterStatusRequest, db: Session = Depends(get_db)):
    voter = db.query(Voter).filter(Voter.voter_id == req.voter_id.strip()).first()
    if voter is None:
        return {
            "enrolled": False,
            "face_verified": False,
            "otp_verified": False,
            "face_locked": False,
            "otp_fallback_triggered": False,
        }
    emb_count = db.query(EncryptedEmbedding).filter(EncryptedEmbedding.voter_id == voter.id).count()
    return {
        "enrolled": emb_count >= 3,
        "face_verified": voter.face_verified,
        "otp_verified": voter.otp_verified,
        "face_locked": voter.face_locked,
        "otp_fallback_triggered": voter.otp_fallback_triggered,
    }


@router.get("/me")
def session_me(session: dict = Depends(get_current_session), db: Session = Depends(get_db)):
    full_name: str | None = None
    if session.get("role") == "voter":
        v = db.query(Voter).filter(Voter.voter_id == session["sub"]).first()
        if v:
            full_name = v.full_name
    return {
        "authenticated": True,
        "sub": session["sub"],
        "role": session["role"],
        "full_name": full_name,
        "exp": session["exp"],
    }


@router.get("/public-config")
def public_config():
    return {
        "dev_mode": settings.dev_mode,
        "vote_submission": settings.vote_submission,
        "pin_enabled": settings.pin_enabled,
        "chain_id": settings.chain_id if settings.dev_mode else None,
        "contract_address": settings.contract_address if settings.dev_mode else None,
    }


class DevFundRequest(BaseModel):
    wallet_address: str = Field(..., min_length=42, max_length=42)


@router.post("/dev-fund-wallet")
def dev_fund_wallet(req: DevFundRequest, session: dict = Depends(get_current_session)):
    if not settings.dev_mode:
        raise HTTPException(status_code=403, detail="Dev funding is only available in DEV_MODE")
    from app.crypto.chain_relayer import fund_dev_wallet

    try:
        tx_hash = fund_dev_wallet(req.wallet_address.strip())
        return {"status": "funded", "tx_hash": tx_hash}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Funding failed: {exc}") from exc


@router.post("/logout")
def logout(response: Response):
    params = _cookie_security_params()
    response.delete_cookie(key=COOKIE_NAME, path="/", samesite=params["samesite"], secure=params["secure"])
    return {"status": "logged_out"}


@router.post("/admin/nonce")
def admin_nonce(req: AdminNonceRequest, db: Session = Depends(get_db)):
    addr = req.address.strip()
    if addr.lower() != settings.ea_wallet_address.lower():
        db.add(AuditLog(voter_id=addr, action="ADMIN_NONCE", result="FAILURE", reason="Not Electoral Authority address"))
        db.commit()
        raise HTTPException(status_code=403, detail="Address is not the authorized Electoral Authority")

    nonce = secrets.token_hex(16)
    msg = f"VoteVault Electoral Authority Sign-In\nAddress: {addr}\nNonce: {nonce}"
    db.add(
        AdminNonce(
            address=addr,
            nonce=nonce,
            message=msg,
            used=False,
            expires_at=_utcnow() + timedelta(seconds=180),
        )
    )
    db.commit()
    return {"nonce": nonce, "message": msg}


@router.post("/admin/verify-signature")
def admin_verify_signature(req: AdminVerifySigRequest, db: Session = Depends(get_db)):
    row = db.query(AdminNonce).filter(AdminNonce.nonce == req.nonce).first()
    if row is None or row.used or row.address.lower() != req.address.lower():
        raise HTTPException(status_code=401, detail="Invalid or already used admin nonce")
    if _ensure_utc(row.expires_at) < _utcnow():
        row.used = True
        db.commit()
        raise HTTPException(status_code=401, detail="Admin nonce expired")

    row.used = True
    try:
        recovered = Account.recover_message(encode_defunct(text=row.message), signature=req.signature)
    except Exception as exc:
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid wallet signature") from exc

    if recovered.lower() != settings.ea_wallet_address.lower():
        db.add(AuditLog(voter_id=req.address, action="ADMIN_SIG", result="FAILURE", reason="Signature mismatch"))
        db.commit()
        raise HTTPException(status_code=403, detail="Signature does not match Electoral Authority")

    # Issue single-use email OTP to admin email
    code = generate_otp_code()
    salt = secrets.token_bytes(16)
    otp_hash = hash_otp(code, salt)
    admin_sub = f"admin:{req.address.lower()}"

    db.query(OTPChallenge).filter(OTPChallenge.voter_id == admin_sub, OTPChallenge.used == False).update({"used": True})  # noqa: E712
    db.add(
        OTPChallenge(
            voter_id=admin_sub,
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
            settings.admin_email,
            "VoteVault EA Admin Login OTP",
            f"Your Electoral Authority login OTP is {code}. Expires in 300 seconds.",
        )
    except ProviderDeliveryError as exc:
        db.rollback()
        db.add(
            AuditLog(
                voter_id="EA",
                actor_role="admin",
                action="OTP_DELIVERY_FAILED",
                result="FAILURE",
                reason=f"Provider delivery failed: {exc.provider}:{exc.reason_code}",
            )
        )
        db.commit()
        raise HTTPException(status_code=503, detail=FRIENDLY_OTP_DELIVERY_ERROR) from None
    db.add(AuditLog(voter_id="EA", action="ADMIN_OTP_SENT", result="SUCCESS", reason=f"Sent admin OTP to {settings.admin_email}"))
    db.commit()
    return {"status": "admin_otp_sent", "admin_email": settings.admin_email}


@router.post("/admin/verify-otp")
def admin_verify_otp(req: AdminVerifyOtpRequest, response: Response, db: Session = Depends(get_db)):
    admin_sub = f"admin:{req.address.strip().lower()}"
    ch = (
        db.query(OTPChallenge)
        .filter(OTPChallenge.voter_id == admin_sub, OTPChallenge.used == False)  # noqa: E712
        .first()
    )
    if ch is None:
        raise HTTPException(status_code=401, detail="No active admin OTP")
    if _ensure_utc(ch.expires_at) < _utcnow():
        ch.used = True
        db.commit()
        raise HTTPException(status_code=401, detail="Admin OTP expired")
    if ch.attempts >= ch.max_attempts:
        ch.used = True
        db.commit()
        raise HTTPException(status_code=401, detail="Max admin OTP attempts exceeded")

    ch.attempts += 1
    if not verify_otp_hash(req.email_code.strip(), ch.salt, ch.otp_hash):
        if ch.attempts >= ch.max_attempts:
            ch.used = True
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid admin OTP")

    ch.used = True
    token = create_jwt(sub=req.address.strip(), role="admin")
    set_session_cookie(response, token)
    db.add(AuditLog(voter_id="EA", action="ADMIN_LOGIN", result="SUCCESS", reason="SIWE + Admin Email OTP verified"))
    db.commit()
    return {"authenticated": True, "role": "admin", "sub": req.address.strip(), "access_token": token}


class SyncNonceInput(BaseModel):
    address: str = Field(..., min_length=42, max_length=42)
    nonce: int = Field(..., ge=0, le=1_000_000)


@router.post("/dev-sync-nonce")
def dev_sync_hardhat_nonce(req: SyncNonceInput):
    """Advances local Hardhat node nonce to match MetaMask after a node restart (chain 31337 only)."""
    if int(settings.chain_id) != 31337:
        raise HTTPException(status_code=403, detail="Only available on Hardhat local chain (31337)")
    import httpx
    try:
        resp = httpx.post(
            settings.hardhat_rpc_url,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "hardhat_setNonce",
                "params": [req.address.strip(), hex(req.nonce)],
            },
            timeout=5.0,
        )
        data = resp.json()
        if "error" in data:
            raise HTTPException(status_code=400, detail=str(data["error"]))
        return {"synced": True, "address": req.address.strip(), "nonce": req.nonce}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Hardhat RPC unreachable: {exc}") from exc
