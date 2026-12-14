from datetime import datetime, timedelta, timezone

from eth_account import Account
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.audit_service import append_audit_log
from app.auth.pin_service import sign_vote_voucher, verify_pin_hash
from app.auth.session import decode_jwt
from app.config import settings
from app.crypto.chain_relayer import resolve_contract_address
from app.db import get_db
from app.models import ElectionRecord, FaceStepUpToken, OTPRateLimit, PositionRecord, Voter
from app.routes.session import get_current_session

router = APIRouter(tags=["vote-auth"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _check_pin_rate_limit(db: Session, voter_id: str, client_ip: str) -> None:
    window_start = _utcnow() - timedelta(seconds=settings.pin_rate_limit_window_seconds)
    for key in (f"pin:{voter_id}", f"pin_ip:{client_ip}"):
        recent = (
            db.query(OTPRateLimit)
            .filter(OTPRateLimit.key == key, OTPRateLimit.requested_at >= window_start)
            .count()
        )
        if recent >= settings.pin_rate_limit_max:
            raise HTTPException(
                status_code=429,
                detail=f"Too many PIN verification attempts ({key}). Try again later.",
            )
    now = _utcnow()
    db.add(OTPRateLimit(key=f"pin:{voter_id}", requested_at=now))
    db.add(OTPRateLimit(key=f"pin_ip:{client_ip}", requested_at=now))


class VoteAuthorizeInput(BaseModel):
    election_id: int = Field(..., ge=1)
    position_id: int = Field(..., ge=1)
    wallet_address: str | None = Field(default=None, min_length=42, max_length=42)
    ciphertext_hash: str = Field(..., min_length=66, max_length=66)
    pin: str | None = Field(default=None, min_length=4, max_length=4)
    face_token: str | None = None
    contract_address: str | None = None


@router.post("/vote/authorize")
def authorize_vote(
    req: VoteAuthorizeInput,
    request: Request,
    db: Session = Depends(get_db),
    session: dict = Depends(get_current_session),
):
    if session.get("role") != "voter":
        append_audit_log(db, session.get("sub"), "PIN_AUTH", "FAILURE", "Voter session required", actor_role=session.get("role"))
        db.commit()
        raise HTTPException(status_code=403, detail="Valid voter session required")

    voter_id = session["sub"]
    voter = db.query(Voter).filter(Voter.voter_id == voter_id).first()
    if voter is None:
        raise HTTPException(status_code=404, detail="Voter not registered")

    if not voter.otp_verified:
        append_audit_log(db, voter_id, "PIN_AUTH", "FAILURE", "Voter OTP session incomplete", actor_role="voter")
        db.commit()
        raise HTTPException(status_code=403, detail="Complete OTP login first")

    # Step 2 (step-up): require a fresh single-use face_verified (or fallback) token bound to voter + election
    if not req.face_token:
        append_audit_log(db, voter_id, "VOTE_STEPUP_FACE", "FAILURE", f"Missing face verification token for election={req.election_id}", actor_role="voter")
        db.commit()
        raise HTTPException(status_code=403, detail="Fresh face verification is required before PIN authorization")

    try:
        face_claims = decode_jwt(req.face_token)
    except Exception:
        append_audit_log(db, voter_id, "VOTE_STEPUP_FACE", "FAILURE", f"Expired or invalid face token for election={req.election_id}", actor_role="voter")
        db.commit()
        raise HTTPException(status_code=403, detail="Face verification expired or invalid. Please verify your face again.") from None

    if (
        face_claims.get("role") != "vote_face_stepup"
        or face_claims.get("sub") != voter_id
        or int(face_claims.get("election_id") or 0) != req.election_id
        or not face_claims.get("jti")
    ):
        append_audit_log(db, voter_id, "VOTE_STEPUP_FACE", "FAILURE", f"Face token binding mismatch for election={req.election_id}", actor_role="voter")
        db.commit()
        raise HTTPException(status_code=403, detail="Face verification token does not match this voter or election.")

    stepup = (
        db.query(FaceStepUpToken)
        .filter(
            FaceStepUpToken.jti == face_claims["jti"],
            FaceStepUpToken.voter_id == voter_id,
            FaceStepUpToken.election_id == req.election_id,
        )
        .first()
    )
    now_utc = _utcnow()
    exp_utc = stepup.expires_at.replace(tzinfo=timezone.utc) if (stepup and stepup.expires_at.tzinfo is None) else (stepup.expires_at if stepup else None)
    if stepup is None or stepup.used or (exp_utc is not None and exp_utc < now_utc):
        append_audit_log(db, voter_id, "VOTE_STEPUP_FACE", "FAILURE", f"Reused or expired face token for election={req.election_id}", actor_role="voter")
        db.commit()
        raise HTTPException(status_code=403, detail="Face verification token already used or expired.")

    stepup.used = True

    client_ip = request.client.host if request.client else "127.0.0.1"
    _check_pin_rate_limit(db, voter_id, client_ip)

    if settings.pin_enabled:
        if voter.pin_locked:
            append_audit_log(db, voter_id, "PIN_AUTH", "LOCKED", "PIN locked after 3 failed attempts", actor_role="voter")
            db.commit()
            raise HTTPException(status_code=423, detail="PIN locked after 3 failed attempts. Re-verify via OTP to unlock.")

        if not voter.pin_hash:
            append_audit_log(db, voter_id, "PIN_AUTH", "FAILURE", "No PIN configured for voter", actor_role="voter")
            db.commit()
            raise HTTPException(status_code=400, detail="No 4-digit PIN enrolled for this voter")

        if not req.pin or not verify_pin_hash(req.pin, voter.pin_hash):
            voter.pin_failed_attempts += 1
            attempts = voter.pin_failed_attempts
            if attempts >= settings.pin_max_failed_attempts:
                voter.pin_locked = True
                append_audit_log(db, voter_id, "PIN_AUTH", "LOCKED", f"PIN locked after {attempts} failed attempts", actor_role="voter")
                db.commit()
                raise HTTPException(
                    status_code=423,
                    detail="PIN locked after 3 failed attempts. Re-verify via OTP to unlock.",
                )
            remaining = settings.pin_max_failed_attempts - attempts
            append_audit_log(db, voter_id, "PIN_AUTH", "FAILURE", f"Invalid PIN (attempt {attempts}/{settings.pin_max_failed_attempts})", actor_role="voter")
            db.commit()
            raise HTTPException(status_code=401, detail=f"Incorrect PIN ({remaining} attempt(s) remaining)")

        voter.pin_failed_attempts = 0

    election = db.query(ElectionRecord).filter(ElectionRecord.id == req.election_id).first()
    pos = (
        db.query(PositionRecord)
        .filter(PositionRecord.election_id == req.election_id, PositionRecord.id == req.position_id)
        .first()
    )
    if election is None or pos is None:
        raise HTTPException(status_code=404, detail="Election or position not found")

    if settings.vote_submission.lower() == "relayer":
        relayer_key = settings.authority_signer_key or settings.ea_private_key
        if not relayer_key:
            raise HTTPException(status_code=500, detail="Relayer key not configured")
        wallet_addr = Account.from_key(relayer_key).address
    else:
        if not req.wallet_address:
            raise HTTPException(status_code=400, detail="Connected MetaMask wallet address is required")
        wallet_addr = req.wallet_address
        if settings.ea_wallet_address and wallet_addr.lower() == settings.ea_wallet_address.lower():
            append_audit_log(db, voter_id, "PIN_AUTH", "FAILURE", "EA wallet rejected for voter castVote", actor_role="voter")
            db.commit()
            raise HTTPException(
                status_code=403,
                detail="Please switch to a voter wallet in MetaMask; the Electoral Authority wallet cannot cast a vote.",
            )

    target_contract = resolve_contract_address(req.contract_address)
    signed = sign_vote_voucher(
        voter_commitment=voter.voter_commitment,
        election_id=election.onchain_id,
        position_id=pos.onchain_position_id,
        wallet_address=wallet_addr,
        ciphertext_hash=req.ciphertext_hash,
        contract_address=target_contract,
    )
    signed["contractAddress"] = target_contract
    signed["chainId"] = int(settings.chain_id)
    append_audit_log(
        db,
        voter_id,
        "PIN_AUTH",
        "SUCCESS",
        f"Issued EIP-712 vote voucher for election={election.onchain_id}, position={pos.onchain_position_id}",
        nonce=signed["voucher"]["nonce"],
        actor_role="voter",
    )
    db.commit()
    return signed
