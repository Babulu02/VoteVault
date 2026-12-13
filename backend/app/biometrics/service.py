import hashlib
import json
import random
import secrets
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Protocol

import cv2
import numpy as np
from sqlalchemy.orm import Session

from app.biometrics.face_embedder import FaceEmbedderProtocol, build_embedder, cosine_similarity
from app.biometrics.liveness import SilentFaceAntiSpoofDetector
from app.biometrics.pose_estimator import (
    MediaPipePoseEstimator,
    PoseEstimation,
    classify_yaw,
    pose_hint,
)
from app.biometrics.quality import QualityResult, check_image_quality, decode_base64_image
from app.config import settings
from app.crypto.vault import decrypt_embedding, encrypt_embedding
from app.models import AuditLog, EncryptedEmbedding, FaceChallenge, Voter

REQUIRED_POSES = ("center", "left", "right")


class PoseEstimatorProtocol(Protocol):
    def estimate(self, image_bgr: np.ndarray) -> PoseEstimation: ...


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _log_audit(
    db: Session,
    voter_id: str | None,
    action: str,
    result: str,
    reason: str,
    nonce: str | None = None,
) -> None:
    db.add(
        AuditLog(
            voter_id=voter_id,
            action=action,
            result=result,
            reason=reason,
            nonce=nonce,
        )
    )


def _maybe_save_debug_image(voter_id: str, pose: str, image_bgr: np.ndarray) -> None:
    if not settings.biometric_debug_save_images:
        return
    out_dir = Path(settings.biometric_debug_dir) / voter_id
    out_dir.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_dir / f"{pose}.jpg"), image_bgr)


def _normalize_burst(frame_or_list: str | list[str]) -> list[str]:
    if isinstance(frame_or_list, str):
        return [frame_or_list] if frame_or_list else []
    return [f for f in frame_or_list if f]


class FaceAuthService:
    """Orchestrates multi-frame face enrollment, randomized pose challenges, verification, and audit logging."""

    def __init__(
        self,
        pose_estimator: PoseEstimatorProtocol | None = None,
        embedder: FaceEmbedderProtocol | None = None,
        liveness_detector: SilentFaceAntiSpoofDetector | None = None,
    ) -> None:
        self.pose_estimator = pose_estimator or MediaPipePoseEstimator()
        self.embedder = embedder or build_embedder()
        self.liveness_detector = liveness_detector or SilentFaceAntiSpoofDetector()

    def preview_pose(self, image_b64: str, target_pose: str = "center") -> dict[str, Any]:
        image_bgr = decode_base64_image(image_b64)
        est = self.pose_estimator.estimate(image_bgr)
        quality = check_image_quality(image_bgr, est.face_count)
        return {
            "face_count": est.face_count,
            "yaw_deg": round(float(est.yaw_deg), 2) if est.yaw_deg is not None else None,
            "pitch_deg": round(float(est.pitch_deg), 2) if est.pitch_deg is not None else None,
            "roll_deg": round(float(est.roll_deg), 2) if est.roll_deg is not None else None,
            "detected_pose": est.detected_pose,
            "quality_ok": quality.ok,
            "quality_reason": quality.reason,
            "position_ok": est.position_ok,
            "position_hint": est.position_hint,
            "oval_width_ratio": est.oval_width_ratio,
            "width": quality.width,
            "height": quality.height,
            "blur_score": round(quality.blur_score, 2),
            "brightness": round(quality.brightness, 2),
            "hint": quality.reason if not quality.ok else pose_hint(target_pose, est),
        }

    def _evaluate_pose_burst(
        self, expected_pose: str, b64_frames: list[str]
    ) -> tuple[bool, str, np.ndarray | None, dict[str, Any]]:
        """
        Evaluates 1..5 frames for a pose:
          - Filters by image quality (640x480, single face, blur, brightness).
          - Computes median yaw across valid frames and checks tolerance band (<=60 deg).
          - Picks the sharpest (highest blur_score) frame for embedding extraction.
        """
        if not b64_frames:
            return False, f"No frames provided for pose '{expected_pose}'", None, {}

        valid_entries: list[tuple[np.ndarray, PoseEstimation, QualityResult]] = []
        last_error = "No valid frames"

        for b64 in b64_frames[:5]:
            img = decode_base64_image(b64)
            est = self.pose_estimator.estimate(img)
            quality = check_image_quality(img, est.face_count)
            if not quality.ok:
                last_error = quality.reason
                continue
            if est.yaw_deg is None:
                last_error = "Unable to compute facial transformation matrix."
                continue
            valid_entries.append((img, est, quality))

        if not valid_entries:
            return False, last_error, None, {}

        yaws = [float(e.yaw_deg) for _, e, _ in valid_entries]
        pitches = [float(e.pitch_deg or 0.0) for _, e, _ in valid_entries]
        rolls = [float(e.roll_deg or 0.0) for _, e, _ in valid_entries]

        med_yaw = float(statistics.median(yaws))
        med_pitch = float(statistics.median(pitches))
        med_roll = float(statistics.median(rolls))
        detected = classify_yaw(med_yaw)

        debug_pose = {
            "median_yaw": round(med_yaw, 2),
            "median_pitch": round(med_pitch, 2),
            "median_roll": round(med_roll, 2),
            "detected_pose": detected,
            "valid_frames": len(valid_entries),
        }

        if detected == "unreliable":
            return (
                False,
                f"Head turn too extreme (median yaw={med_yaw:.1f}° > {settings.face_reject_yaw_deg:.0f}°); rejected as unreliable.",
                None,
                debug_pose,
            )

        if detected != expected_pose:
            return (
                False,
                f"Pose '{expected_pose}' mismatch: detected '{detected}' (median yaw={med_yaw:.1f}°)",
                None,
                debug_pose,
            )

        best_img, _best_est, best_q = max(valid_entries, key=lambda item: item[2].blur_score)
        debug_pose["best_blur_score"] = round(best_q.blur_score, 2)
        debug_pose["best_brightness"] = round(best_q.brightness, 2)

        if settings.passive_liveness_enabled:
            live = self.liveness_detector.check(best_img)
            if not live.is_live:
                return False, live.reason, None, debug_pose

        return True, "ok", best_img, debug_pose

    def extract_and_check_unique_poses(
        self,
        db: Session,
        frames: dict[str, str | list[str]],
        exclude_voter_id: int | None = None,
    ) -> dict[str, np.ndarray]:
        """Evaluates 3 pose bursts, extracts embeddings, and rejects duplicate faces across existing voters."""
        missing = [p for p in REQUIRED_POSES if p not in frames or not _normalize_burst(frames[p])]
        if missing:
            raise ValueError(f"Missing required poses: {', '.join(missing)}")

        extracted: dict[str, np.ndarray] = {}
        for pose in REQUIRED_POSES:
            burst = _normalize_burst(frames[pose])
            ok, msg, best_img, _meta = self._evaluate_pose_burst(pose, burst)
            if not ok or best_img is None:
                raise ValueError(msg)
            emb = self.embedder.extract_embedding(best_img)
            if emb is None:
                raise ValueError(f"Failed to extract face embedding for pose '{pose}'")
            extracted[pose] = emb

        # Compare center embedding against existing enrolled voters' center embeddings
        existing_rows = db.query(EncryptedEmbedding).filter(EncryptedEmbedding.pose == "center").all()
        for row in existing_rows:
            if exclude_voter_id is not None and row.voter_id == exclude_voter_id:
                continue
            ref_emb = decrypt_embedding(row.nonce, row.ciphertext)
            sim = cosine_similarity(extracted["center"], ref_emb)
            if sim >= settings.face_duplicate_threshold:
                raise FileExistsError("A matching face is already registered.")

        return extracted

    def enroll(
        self,
        db: Session,
        voter_id: str,
        frames: dict[str, str | list[str]],
        email: str | None = None,
        phone: str | None = None,
        language: str = "en",
        pin_hash: str | None = None,
    ) -> dict[str, Any]:
        missing = [p for p in REQUIRED_POSES if p not in frames or not _normalize_burst(frames[p])]
        if missing:
            reason = f"Missing required poses: {', '.join(missing)}"
            _log_audit(db, voter_id, "ENROLL", "FAILURE", reason)
            db.commit()
            raise ValueError(reason)

        commitment = "0x" + hashlib.sha256(voter_id.encode("utf-8")).hexdigest()
        voter = db.query(Voter).filter(Voter.voter_id == voter_id).first()
        if voter is None:
            voter = Voter(
                voter_id=voter_id,
                voter_commitment=commitment,
                email=email,
                phone=phone,
                preferred_language=language or "en",
                pin_hash=pin_hash,
                pin_failed_attempts=0,
                pin_locked=False,
            )
            db.add(voter)
            db.flush()
        else:
            db.query(EncryptedEmbedding).filter(EncryptedEmbedding.voter_id == voter.id).delete()
            voter.failed_face_attempts = 0
            voter.face_locked = False
            voter.otp_fallback_triggered = False
            if pin_hash is not None:
                voter.pin_hash = pin_hash
                voter.pin_failed_attempts = 0
                voter.pin_locked = False
            if language:
                voter.preferred_language = language

        quality_summary: dict[str, Any] = {}
        debug_pose_log: dict[str, Any] = {}

        for pose in REQUIRED_POSES:
            burst = _normalize_burst(frames[pose])
            ok, msg, best_img, pose_meta = self._evaluate_pose_burst(pose, burst)
            debug_pose_log[pose] = pose_meta
            if not ok or best_img is None:
                db.rollback()
                audit_msg = msg
                if settings.biometric_debug_log_pose and pose_meta:
                    audit_msg = f"{msg} | debug_pose={pose_meta}"
                _log_audit(db, voter_id, "ENROLL", "FAILURE", audit_msg)
                db.commit()
                raise ValueError(msg)

            embedding = self.embedder.extract_embedding(best_img)
            if embedding is None:
                db.rollback()
                reason = f"Failed to extract face embedding for pose '{pose}'"
                _log_audit(db, voter_id, "ENROLL", "FAILURE", reason)
                db.commit()
                raise ValueError(reason)

            nonce, ciphertext = encrypt_embedding(embedding)
            db.add(
                EncryptedEmbedding(
                    voter_id=voter.id,
                    pose=pose,
                    nonce=nonce,
                    ciphertext=ciphertext,
                )
            )
            _maybe_save_debug_image(voter_id, pose, best_img)
            quality_summary[pose] = pose_meta

        success_msg = "Enrolled 3 encrypted pose embeddings"
        if settings.biometric_debug_log_pose:
            success_msg += f" | debug_pose={json.dumps(debug_pose_log)}"
        _log_audit(db, voter_id, "ENROLL", "SUCCESS", success_msg)
        db.commit()
        return {
            "status": "enrolled",
            "voter_id": voter_id,
            "voter_commitment": voter.voter_commitment,
            "poses_stored": list(REQUIRED_POSES),
            "raw_images_retained": settings.biometric_debug_save_images,
            "quality": quality_summary,
        }

    def issue_challenge(self, db: Session, voter_id: str) -> dict[str, Any]:
        voter = db.query(Voter).filter(Voter.voter_id == voter_id).first()
        if voter is None:
            _log_audit(db, voter_id, "CHALLENGE_ISSUED", "FAILURE", "Voter not enrolled")
            db.commit()
            raise LookupError("Voter is not enrolled")

        if voter.face_locked:
            _log_audit(db, voter_id, "CHALLENGE_ISSUED", "LOCKED", "Face auth locked; OTP fallback required")
            db.commit()
            raise PermissionError("Face authentication is locked; use OTP fallback")

        poses = list(REQUIRED_POSES)
        random.SystemRandom().shuffle(poses)
        nonce = secrets.token_hex(16)
        now = _utcnow()
        expires_at = now + timedelta(seconds=settings.face_challenge_ttl_seconds)

        db.add(
            FaceChallenge(
                nonce=nonce,
                voter_id=voter_id,
                poses_json=json.dumps(poses),
                used=False,
                expires_at=expires_at,
            )
        )
        _log_audit(db, voter_id, "CHALLENGE_ISSUED", "SUCCESS", f"Issued pose sequence {poses}", nonce=nonce)
        db.commit()

        return {
            "nonce": nonce,
            "poses": poses,
            "expires_at": expires_at.isoformat(),
            "ttl_seconds": settings.face_challenge_ttl_seconds,
        }

    def _record_failure(
        self,
        db: Session,
        voter: Voter | None,
        voter_id: str,
        reason: str,
        nonce: str | None = None,
        count_attempt: bool = True,
        debug_meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        locked = False
        otp_fallback = False
        attempts = voter.failed_face_attempts if voter else 0

        audit_reason = reason
        if settings.biometric_debug_log_pose and debug_meta:
            audit_reason = f"{reason} | debug_pose={json.dumps(debug_meta)}"

        if voter is not None and count_attempt:
            voter.failed_face_attempts += 1
            attempts = voter.failed_face_attempts
            if attempts >= settings.face_max_failed_attempts:
                voter.face_locked = True
                voter.otp_fallback_triggered = True
                locked = True
                otp_fallback = True
                _log_audit(
                    db,
                    voter_id,
                    "VERIFY",
                    "FALLBACK_TRIGGERED",
                    f"{audit_reason} (failed {attempts} times; OTP fallback triggered)",
                    nonce=nonce,
                )
            else:
                _log_audit(db, voter_id, "VERIFY", "FAILURE", audit_reason, nonce=nonce)
        else:
            _log_audit(db, voter_id, "VERIFY", "FAILURE", audit_reason, nonce=nonce)

        db.commit()
        return {
            "verified": False,
            "reason": reason,
            "failed_attempts": attempts,
            "attempts_remaining": max(0, settings.face_max_failed_attempts - attempts) if not locked else 0,
            "face_locked": locked or (voter.face_locked if voter else False),
            "otp_fallback_triggered": otp_fallback or (voter.otp_fallback_triggered if voter else False),
        }

    def verify_challenge(
        self,
        db: Session,
        voter_id: str,
        nonce: str,
        frames: list[dict[str, Any]],
    ) -> dict[str, Any]:
        voter = db.query(Voter).filter(Voter.voter_id == voter_id).first()
        if voter is None:
            return self._record_failure(db, None, voter_id, "Voter not enrolled", nonce=nonce, count_attempt=False)

        if voter.face_locked:
            _log_audit(db, voter_id, "VERIFY", "LOCKED", "Account already locked; OTP fallback active", nonce=nonce)
            db.commit()
            return {
                "verified": False,
                "reason": "Face authentication is locked; OTP fallback active",
                "failed_attempts": voter.failed_face_attempts,
                "attempts_remaining": 0,
                "face_locked": True,
                "otp_fallback_triggered": True,
            }

        challenge = db.query(FaceChallenge).filter(FaceChallenge.nonce == nonce).first()
        if challenge is None or challenge.voter_id != voter_id:
            return self._record_failure(db, voter, voter_id, "Invalid challenge nonce", nonce=nonce)

        if challenge.used:
            return self._record_failure(db, voter, voter_id, "Replayed challenge nonce", nonce=nonce)

        challenge.used = True

        if _ensure_utc(challenge.expires_at) < _utcnow():
            return self._record_failure(db, voter, voter_id, "Challenge expired", nonce=nonce)

        expected_poses: list[str] = json.loads(challenge.poses_json)
        if len(frames) != len(expected_poses):
            return self._record_failure(
                db,
                voter,
                voter_id,
                f"Expected {len(expected_poses)} pose steps, got {len(frames)}",
                nonce=nonce,
            )

        enrolled_rows = db.query(EncryptedEmbedding).filter(EncryptedEmbedding.voter_id == voter.id).all()
        enrolled_by_pose = {row.pose: decrypt_embedding(row.nonce, row.ciphertext) for row in enrolled_rows}

        similarities: dict[str, float] = {}
        debug_all: dict[str, Any] = {}

        for idx, expected_pose in enumerate(expected_poses):
            frame_item = frames[idx]
            if frame_item.get("pose") != expected_pose:
                return self._record_failure(
                    db,
                    voter,
                    voter_id,
                    f"Pose order mismatch at step {idx + 1}: expected '{expected_pose}', got '{frame_item.get('pose')}'",
                    nonce=nonce,
                )

            burst = frame_item.get("images") or _normalize_burst(frame_item.get("image", ""))
            ok, msg, best_img, pose_meta = self._evaluate_pose_burst(expected_pose, burst)
            debug_all[expected_pose] = pose_meta
            if not ok or best_img is None:
                return self._record_failure(db, voter, voter_id, msg, nonce=nonce, debug_meta=debug_all)

            live_emb = self.embedder.extract_embedding(best_img)
            if live_emb is None:
                return self._record_failure(
                    db,
                    voter,
                    voter_id,
                    f"Could not extract embedding at pose '{expected_pose}'",
                    nonce=nonce,
                    debug_meta=debug_all,
                )

            ref_emb = enrolled_by_pose.get(expected_pose)
            if ref_emb is None:
                return self._record_failure(
                    db,
                    voter,
                    voter_id,
                    f"Missing enrolled embedding for pose '{expected_pose}'",
                    nonce=nonce,
                    debug_meta=debug_all,
                )

            sim = cosine_similarity(live_emb, ref_emb)
            similarities[expected_pose] = round(sim, 4)
            if sim < settings.face_match_threshold:
                return self._record_failure(
                    db,
                    voter,
                    voter_id,
                    f"Face mismatch at pose '{expected_pose}' (similarity={sim:.3f} < {settings.face_match_threshold:.3f})",
                    nonce=nonce,
                    debug_meta=debug_all,
                )

        voter.failed_face_attempts = 0
        voter.face_verified = True
        success_msg = f"Verified poses {expected_poses} (similarities={similarities})"
        if settings.biometric_debug_log_pose:
            success_msg += f" | debug_pose={json.dumps(debug_all)}"
        _log_audit(db, voter_id, "VERIFY", "SUCCESS", success_msg, nonce=nonce)
        db.commit()
        return {
            "verified": True,
            "reason": "Face liveness and identity verified",
            "similarities": similarities,
            "failed_attempts": 0,
            "attempts_remaining": settings.face_max_failed_attempts,
            "face_locked": False,
            "otp_fallback_triggered": False,
        }
