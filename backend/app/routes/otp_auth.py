from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.otp_service import OTPService, RateLimitError
from app.auth.session import create_jwt
from app.db import get_db
from app.models import AuditLog, Voter
from app.routes.session import set_session_cookie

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
