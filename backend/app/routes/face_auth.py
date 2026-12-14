import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.audit_service import append_audit_log
from app.auth.pin_service import hash_pin
from app.auth.session import create_jwt, decode_jwt
from app.biometrics.service import FaceAuthService
from app.db import get_db
from app.models import AuditLog, EncryptedEmbedding, FaceStepUpToken, Voter
from app.routes.session import COOKIE_NAME

router = APIRouter(prefix="/api/face", tags=["face-auth"])

_default_service: FaceAuthService | None = None


def get_face_service() -> FaceAuthService:
    global _default_service
    if _default_service is None:
        _default_service = FaceAuthService()
    return _default_service


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _extract_bearer(request: Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


class EnrollRequest(BaseModel):
    voter_id: str = Field(..., min_length=1, max_length=128)
    frames: dict[str, str | list[str]]  # keys: "center", "left", "right" -> base64 or 3..5 frame burst
    email: str | None = None
    phone: str | None = None
    language: str = "en"
    pin: str | None = Field(default=None, min_length=4, max_length=4)
    pin_confirm: str | None = Field(default=None, min_length=4, max_length=4)
    consent_accepted: bool = False
    registration_token: str | None = None


class ChallengeRequest(BaseModel):
    voter_id: str = Field(..., min_length=1, max_length=128)


class PoseFrameInput(BaseModel):
    pose: str
    image: str | None = None
    images: list[str] | None = None


class VerifyRequest(BaseModel):
    voter_id: str = Field(..., min_length=1, max_length=128)
    nonce: str = Field(..., min_length=1, max_length=64)
    frames: list[PoseFrameInput]
    election_id: int | None = Field(default=None, ge=1)


class PosePreviewRequest(BaseModel):
    image: str
    target_pose: str = "center"


@router.post("/pose-preview")
def pose_preview(
    req: PosePreviewRequest,
    service: FaceAuthService = Depends(get_face_service),
):
    try:
        return service.preview_pose(req.image, target_pose=req.target_pose)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/enroll")
def enroll_face(
    req: EnrollRequest,
    request: Request,
    db: Session = Depends(get_db),
    service: FaceAuthService = Depends(get_face_service),
):
    # Enrollment is allowed ONLY inside registration with a verified registration token + consent.
    # Reject logged-in voter sessions or bare Voter ID calls.
    session_cookie = request.cookies.get(COOKIE_NAME)
    if session_cookie:
        try:
            sess_claims = decode_jwt(session_cookie)
            if sess_claims.get("role") in ("voter", "admin", "approver"):
                raise HTTPException(status_code=403, detail="Enrollment is only permitted during registration")
        except HTTPException:
            raise
        except Exception:
            pass

    reg_token = _extract_bearer(request) or req.registration_token
    if not reg_token:
        raise HTTPException(status_code=403, detail="Registration verification token is required for face enrollment")
    try:
        claims = decode_jwt(reg_token)
    except Exception:
        raise HTTPException(status_code=403, detail="Invalid or expired registration verification token") from None

    if claims.get("role") != "voter_reg_verified":
        raise HTTPException(status_code=403, detail="Enrollment is only permitted during registration")

    if not req.consent_accepted:
        raise HTTPException(status_code=403, detail="Privacy policy and face scanning consent must be accepted")

    existing_voter = db.query(Voter).filter(Voter.voter_id == req.voter_id).first()
    if existing_voter is not None:
        emb_count = db.query(EncryptedEmbedding).filter(EncryptedEmbedding.voter_id == existing_voter.id).count()
        if emb_count > 0:
            raise HTTPException(status_code=409, detail="Face templates are already enrolled for this Voter ID")

    try:
        pin_hash = None
        if req.pin is not None or req.pin_confirm is not None:
            if req.pin != req.pin_confirm or not req.pin:
                raise ValueError("PIN confirmation does not match")
            pin_hash = hash_pin(req.pin)
        return service.enroll(
            db,
            req.voter_id,
            req.frames,
            email=req.email,
            phone=req.phone,
            language=req.language,
            pin_hash=pin_hash,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/challenge")
def create_challenge(
    req: ChallengeRequest,
    db: Session = Depends(get_db),
    service: FaceAuthService = Depends(get_face_service),
):
    try:
        return service.issue_challenge(db, req.voter_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=423, detail=str(exc)) from exc


@router.post("/verify")
def verify_face(
    req: VerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
    service: FaceAuthService = Depends(get_face_service),
):
    if req.election_id is not None:
        raw_token = _extract_bearer(request) or request.cookies.get(COOKIE_NAME)
        if not raw_token:
            raise HTTPException(status_code=401, detail="Voter session required for vote face verification")
        try:
            sess = decode_jwt(raw_token)
        except Exception:
            raise HTTPException(status_code=401, detail="Invalid or expired voter session") from None
        if sess.get("role") != "voter" or sess.get("sub") != req.voter_id:
            raise HTTPException(status_code=403, detail="Voter session does not match Voter ID")

    try:
        frame_dicts = [
            {"pose": f.pose, "image": f.image or "", "images": f.images}
            for f in req.frames
        ]
        res = service.verify_challenge(db, req.voter_id, req.nonce, frame_dicts)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if req.election_id is not None:
        el_tag = f"election={req.election_id}"
        if res.get("verified"):
            jti = secrets.token_hex(16)
            now = _utcnow()
            expires_at = now + timedelta(seconds=120)
            db.add(
                FaceStepUpToken(
                    jti=jti,
                    voter_id=req.voter_id,
                    election_id=req.election_id,
                    mode="face",
                    used=False,
                    expires_at=expires_at,
                )
            )
            face_token = create_jwt(
                sub=req.voter_id,
                role="vote_face_stepup",
                ttl_seconds=120,
                extra_claims={"jti": jti, "election_id": req.election_id, "mode": "face"},
            )
            append_audit_log(
                db,
                req.voter_id,
                "VOTE_FACE_VERIFY",
                "SUCCESS",
                f"Issued single-use face step-up token for {el_tag}",
                actor_role="voter",
            )
            db.commit()
            res["face_token"] = face_token
            res["expires_in_seconds"] = 120
        else:
            append_audit_log(
                db,
                req.voter_id,
                "VOTE_FACE_VERIFY",
                "FAILURE",
                f"{el_tag}; {res.get('reason') or 'Face mismatch'}",
                actor_role="voter",
            )
            last_reset = (
                db.query(AuditLog)
                .filter(
                    AuditLog.voter_id == req.voter_id,
                    AuditLog.action.in_(["VOTE_FACE_VERIFY", "FALLBACK_OTP_USED"]),
                    AuditLog.result == "SUCCESS",
                    AuditLog.reason.like(f"%{el_tag}%"),
                )
                .order_by(AuditLog.id.desc())
                .first()
            )
            fail_q = db.query(AuditLog).filter(
                AuditLog.voter_id == req.voter_id,
                AuditLog.action == "VOTE_FACE_VERIFY",
                AuditLog.result == "FAILURE",
                AuditLog.reason.like(f"%{el_tag}%"),
            )
            if last_reset is not None:
                fail_q = fail_q.filter(AuditLog.id > last_reset.id)
            fail_count = fail_q.count()
            res["failed_attempts"] = fail_count
            if fail_count >= 3:
                voter = db.query(Voter).filter(Voter.voter_id == req.voter_id).first()
                if voter is not None:
                    voter.otp_fallback_triggered = True
                append_audit_log(
                    db,
                    req.voter_id,
                    "VOTE_FACE_FALLBACK",
                    "FALLBACK_TRIGGERED",
                    f"{el_tag}; 3 failed face attempts at vote authorization",
                    actor_role="voter",
                )
                res["fallback_required"] = True
            db.commit()

    return res


@router.get("/audit/{voter_id}")
def get_audit_logs(voter_id: str, db: Session = Depends(get_db)):
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.voter_id == voter_id)
        .order_by(AuditLog.id.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": r.id,
            "voter_id": r.voter_id,
            "action": r.action,
            "result": r.result,
            "reason": r.reason,
            "nonce": r.nonce,
            "timestamp": r.timestamp.isoformat(),
        }
        for r in rows
    ]
