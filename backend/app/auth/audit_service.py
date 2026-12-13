import hashlib
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog

GENESIS_HASH = "0" * 64


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _compute_row_hash(
    prev_hash: str,
    ts_iso: str,
    voter_id: str | None,
    actor_role: str | None,
    action: str,
    result: str,
    reason: str | None,
    nonce: str | None,
) -> str:
    payload = "|".join(
        [
            prev_hash,
            ts_iso,
            voter_id or "",
            actor_role or "",
            action,
            result,
            reason or "",
            nonce or "",
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def append_audit_log(
    db: Session,
    voter_id: str | None,
    action: str,
    result: str,
    reason: str | None = None,
    nonce: str | None = None,
    actor_role: str | None = None,
) -> AuditLog:
    """Appends a hash-chained audit log entry linked to the previous row's hash."""
    last = (
        db.query(AuditLog)
        .filter(AuditLog.row_hash.isnot(None))
        .order_by(AuditLog.id.desc())
        .first()
    )
    prev_hash = last.row_hash if last and last.row_hash else GENESIS_HASH
    ts = _utcnow()
    ts_iso = ts.isoformat()
    row_hash = _compute_row_hash(prev_hash, ts_iso, voter_id, actor_role, action, result, reason, nonce)

    entry = AuditLog(
        voter_id=voter_id,
        actor_role=actor_role,
        action=action,
        result=result,
        reason=reason,
        nonce=nonce,
        prev_hash=prev_hash,
        row_hash=row_hash,
        timestamp=ts,
    )
    db.add(entry)
    db.flush()
    return entry


def verify_audit_chain(db: Session) -> dict[str, Any]:
    """Recomputes and verifies the SHA-256 hash chain across all chained audit_logs rows."""
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.row_hash.isnot(None))
        .order_by(AuditLog.id.asc())
        .all()
    )
    expected_prev = GENESIS_HASH
    for row in rows:
        ts = row.timestamp
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        recomputed = _compute_row_hash(
            expected_prev,
            ts.isoformat(),
            row.voter_id,
            row.actor_role,
            row.action,
            row.result,
            row.reason,
            row.nonce,
        )
        if row.prev_hash != expected_prev or row.row_hash != recomputed:
            return {
                "valid": False,
                "checked_rows": len(rows),
                "broken_row_id": row.id,
                "reason": f"Hash mismatch at audit_logs.id={row.id}",
            }
        expected_prev = row.row_hash

    return {
        "valid": True,
        "checked_rows": len(rows),
        "broken_row_id": None,
        "reason": "Audit log hash chain verified intact",
    }
