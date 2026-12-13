from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.pin_service import hash_pin
from app.biometrics.service import FaceAuthService
from app.db import get_db
from app.models import AuditLog

router = APIRouter(prefix="/api/face", tags=["face-auth"])

_default_service: FaceAuthService | None = None


def get_face_service() -> FaceAuthService:
    global _default_service
    if _default_service is None:
        _default_service = FaceAuthService()
    return _default_service


class EnrollRequest(BaseModel):
    voter_id: str = Field(..., min_length=1, max_length=128)
    frames: dict[str, str | list[str]]  # keys: "center", "left", "right" -> base64 or 3..5 frame burst
    email: str | None = None
    phone: str | None = None
    language: str = "en"
    pin: str | None = Field(default=None, min_length=4, max_length=4)
    pin_confirm: str | None = Field(default=None, min_length=4, max_length=4)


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
    db: Session = Depends(get_db),
    service: FaceAuthService = Depends(get_face_service),
):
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
    db: Session = Depends(get_db),
    service: FaceAuthService = Depends(get_face_service),
):
    try:
        frame_dicts = [
            {"pose": f.pose, "image": f.image or "", "images": f.images}
            for f in req.frames
        ]
        return service.verify_challenge(db, req.voter_id, req.nonce, frame_dicts)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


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
