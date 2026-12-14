import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.auth.otp_templates import format_otp_messages
from app.auth.providers import EmailProvider, ProviderDeliveryError, SmsProvider, build_default_providers
from app.config import settings
from app.models import AuditLog, OTPChallenge, OTPRateLimit, Voter


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def generate_otp_code() -> str:
    """Generates a 6-digit OTP using a cryptographically secure PRNG."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(otp_code: str, salt: bytes) -> str:
    """Computes salted PBKDF2-HMAC-SHA256 hash of the OTP."""
    return hashlib.pbkdf2_hmac("sha256", otp_code.encode("utf-8"), salt, 100_000).hex()


def verify_otp_hash(otp_code: str, salt: bytes, expected_hash: str) -> bool:
    candidate = hash_otp(otp_code, salt)
    return hmac.compare_digest(candidate, expected_hash)


def _log_audit(
    db: Session,
    voter_id: str,
    action: str,
    result: str,
    reason: str,
) -> None:
    db.add(
        AuditLog(
            voter_id=voter_id,
            action=action,
            result=result,
            reason=reason,
        )
    )


class RateLimitError(Exception):
    pass


class OTPService:
    """Handles dual-channel OTP issuance, verification, rate limiting, and fallback policy."""

    def __init__(
        self,
        email_provider: EmailProvider | None = None,
        sms_provider: SmsProvider | None = None,
    ) -> None:
        default_email, default_sms = build_default_providers()
        self.email_provider = email_provider or default_email
        self.sms_provider = sms_provider or default_sms

    def _check_and_record_rate_limit(self, db: Session, voter_id: str, client_ip: str) -> None:
        window_start = _utcnow() - timedelta(seconds=settings.otp_rate_limit_window_seconds)
        for key in (f"user:{voter_id}", f"ip:{client_ip}"):
            recent_count = (
                db.query(OTPRateLimit)
                .filter(OTPRateLimit.key == key, OTPRateLimit.requested_at >= window_start)
                .count()
            )
            if recent_count >= settings.otp_rate_limit_max:
                _log_audit(
                    db,
                    voter_id,
                    "OTP_REQUEST",
                    "FAILURE",
                    f"Rate limit exceeded for {key}",
                )
                db.commit()
                raise RateLimitError(f"Too many OTP requests ({key}). Try again later.")

        now = _utcnow()
        db.add(OTPRateLimit(key=f"user:{voter_id}", requested_at=now))
        db.add(OTPRateLimit(key=f"ip:{client_ip}", requested_at=now))

    def _channels_for_request(self, is_fallback: bool) -> list[str]:
        if is_fallback:
            # Stricter fallback policy: both channels mandatory
            return ["email", "sms"]
        mode = settings.otp_required_channels.lower().strip()
        if mode in ("both", "either"):
            return ["email", "sms"]
        if mode in ("email", "sms"):
            return [mode]
        return ["email", "sms"]

    def request_otp(
        self,
        db: Session,
        voter_id: str,
        client_ip: str = "127.0.0.1",
        fallback: bool = False,
        language: str | None = None,
    ) -> dict[str, Any]:
        voter = db.query(Voter).filter(Voter.voter_id == voter_id).first()
        if voter is None:
            raise LookupError("Voter not found")
        if language:
            voter.preferred_language = language
        lang = voter.preferred_language or "en"

        self._check_and_record_rate_limit(db, voter_id, client_ip)

        if fallback:
            if not voter.face_locked and not voter.otp_fallback_triggered:
                raise PermissionError("OTP fallback is only allowed after 3 failed face attempts")
        else:
            if not voter.face_verified:
                _log_audit(db, voter_id, "OTP_REQUEST", "FAILURE", "Face verification required before OTP")
                db.commit()
                raise PermissionError("Complete face verification before requesting login OTP")

        channels = self._channels_for_request(is_fallback=fallback)
        ttl = settings.otp_fallback_expiry_seconds if fallback else settings.otp_expiry_seconds
        max_attempts = settings.otp_fallback_max_attempts if fallback else settings.otp_max_attempts
        now = _utcnow()
        expires_at = now + timedelta(seconds=ttl)

        # Invalidate previous unused OTPs for this voter
        db.query(OTPChallenge).filter(
            OTPChallenge.voter_id == voter_id,
            OTPChallenge.used == False,  # noqa: E712
        ).update({"used": True})

        sent_channels: list[str] = []
        try:
            for ch in channels:
                code = generate_otp_code()
                salt = secrets.token_bytes(16)
                otp_hash = hash_otp(code, salt)
                db.add(
                    OTPChallenge(
                        voter_id=voter_id,
                        channel=ch,
                        salt=salt,
                        otp_hash=otp_hash,
                        is_fallback=fallback,
                        attempts=0,
                        max_attempts=max_attempts,
                        used=False,
                        expires_at=expires_at,
                    )
                )
                msg_texts = format_otp_messages(lang, code, ttl)
                if ch == "email":
                    target = voter.email or f"{voter_id}@example.local"
                    self.email_provider.send_email(
                        target,
                        msg_texts["email_subject"],
                        msg_texts["email_body"],
                    )
                elif ch == "sms":
                    target = voter.phone or "+10000000000"
                    self.sms_provider.send_sms(
                        target,
                        msg_texts["sms_body"],
                    )
                sent_channels.append(ch)
        except ProviderDeliveryError as exc:
            # Do not consume rate-limit allowance or leave usable OTPChallenge rows behind
            db.rollback()
            _log_audit(
                db,
                voter_id,
                "OTP_DELIVERY_FAILED",
                "FAILURE",
                f"Provider delivery failed: {exc.provider}:{exc.reason_code}",
            )
            db.commit()
            raise

        action = "FALLBACK_OTP_REQUEST" if fallback else "OTP_REQUEST"
        _log_audit(
            db,
            voter_id,
            action,
            "SUCCESS",
            f"Issued OTP on channels={sent_channels}, fallback={fallback}, ttl={ttl}s, max_attempts={max_attempts}",
        )
        db.commit()

        return {
            "status": "otp_sent",
            "voter_id": voter_id,
            "channels": sent_channels,
            "language": lang,
            "is_fallback": fallback,
            "expires_in_seconds": ttl,
            "max_attempts": max_attempts,
        }

    def verify_otp(
        self,
        db: Session,
        voter_id: str,
        codes: dict[str, str],
    ) -> dict[str, Any]:
        voter = db.query(Voter).filter(Voter.voter_id == voter_id).first()
        if voter is None:
            raise LookupError("Voter not found")

        active = (
            db.query(OTPChallenge)
            .filter(OTPChallenge.voter_id == voter_id, OTPChallenge.used == False)  # noqa: E712
            .all()
        )
        if not active:
            _log_audit(db, voter_id, "OTP_VERIFY", "FAILURE", "No active OTP challenge")
            db.commit()
            return {"authenticated": False, "reason": "No active OTP challenge"}

        is_fallback = any(c.is_fallback for c in active)
        now = _utcnow()

        # Check expiry & max attempts first
        for ch_row in active:
            if _ensure_utc(ch_row.expires_at) < now:
                ch_row.used = True
                _log_audit(db, voter_id, "OTP_VERIFY", "FAILURE", f"OTP expired ({ch_row.channel})")
                db.commit()
                return {"authenticated": False, "reason": "OTP expired"}
            if ch_row.attempts >= ch_row.max_attempts:
                ch_row.used = True
                _log_audit(db, voter_id, "OTP_VERIFY", "FAILURE", f"Max OTP attempts exceeded ({ch_row.channel})")
                db.commit()
                return {"authenticated": False, "reason": "Max OTP verification attempts exceeded"}

        require_both = is_fallback or settings.otp_required_channels.lower().strip() == "both"

        if require_both:
            missing = [c.channel for c in active if not codes.get(c.channel)]
            if missing:
                return {
                    "authenticated": False,
                    "reason": f"Missing OTP code for channel(s): {', '.join(missing)}",
                }
            for ch_row in active:
                ch_row.attempts += 1
                if not verify_otp_hash(codes[ch_row.channel], ch_row.salt, ch_row.otp_hash):
                    if ch_row.attempts >= ch_row.max_attempts:
                        for row in active:
                            row.used = True
                    _log_audit(
                        db,
                        voter_id,
                        "FALLBACK_OTP_VERIFY" if is_fallback else "OTP_VERIFY",
                        "FAILURE",
                        f"Invalid OTP for {ch_row.channel} (attempt {ch_row.attempts}/{ch_row.max_attempts})",
                    )
                    db.commit()
                    return {
                        "authenticated": False,
                        "reason": f"Invalid OTP for {ch_row.channel}",
                        "attempts_used": ch_row.attempts,
                        "max_attempts": ch_row.max_attempts,
                    }
        else:
            # "either" or single-channel mode
            matched = False
            provided_channels = [c for c in active if codes.get(c.channel)]
            if not provided_channels:
                return {"authenticated": False, "reason": "No OTP code provided"}
            for ch_row in provided_channels:
                ch_row.attempts += 1
                if verify_otp_hash(codes[ch_row.channel], ch_row.salt, ch_row.otp_hash):
                    matched = True
                    break
                if ch_row.attempts >= ch_row.max_attempts:
                    ch_row.used = True
            if not matched:
                _log_audit(db, voter_id, "OTP_VERIFY", "FAILURE", "Invalid OTP code")
                db.commit()
                return {"authenticated": False, "reason": "Invalid OTP code"}

        # Success: mark all active OTPs single-use consumed & reset PIN lockout
        for ch_row in active:
            ch_row.used = True
        voter.otp_verified = True
        voter.pin_failed_attempts = 0
        voter.pin_locked = False

        action = "FALLBACK_OTP_USED" if is_fallback else "OTP_VERIFY"
        _log_audit(
            db,
            voter_id,
            action,
            "SUCCESS",
            "Authenticated via stricter OTP fallback" if is_fallback else "Authenticated via face + OTP",
        )
        db.commit()
        return {
            "authenticated": True,
            "auth_mode": "otp_fallback" if is_fallback else "face_plus_otp",
            "voter_commitment": voter.voter_commitment,
        }
