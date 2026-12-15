import json
import logging
from datetime import datetime, timezone
from typing import Any

from apscheduler.schedulers.background import BackgroundScheduler
from eth_abi import encode as abi_encode
from eth_account import Account
from eth_utils import keccak
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth.audit_service import append_audit_log
from app.crypto.chain_relayer import _rpc_call, _send_tx, _to_bytes32, resolve_contract_address
from app.crypto.paillier_service import PaillierService
from app.config import settings
from app.db import SessionLocal
from app.models import ElectionRecord, EncryptedBallot, PositionRecord

logger = logging.getLogger("evoting.scheduler")
_scheduler: BackgroundScheduler | None = None
_paillier: PaillierService | None = None


def _get_paillier() -> PaillierService:
    global _paillier
    if _paillier is None:
        _paillier = PaillierService()
    return _paillier


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _publish_result_onchain(election_onchain_id: int, tally_hash: str, winner_id: int, is_tie: bool) -> str | None:
    signer_key = settings.authority_signer_key or settings.ea_private_key
    if not signer_key:
        return None
    try:
        contract_addr = resolve_contract_address(None)
        acct = Account.from_key(signer_key)
        nonce = int(_rpc_call("eth_getTransactionCount", [acct.address, "pending"]), 16)
        gas_price = int(_rpc_call("eth_gasPrice", []), 16)
        selector = keccak(b"publishResult(uint256,bytes32,uint256,bool)")[:4]
        data = selector + abi_encode(
            ["uint256", "bytes32", "uint256", "bool"],
            [int(election_onchain_id), _to_bytes32(tally_hash), int(winner_id), bool(is_tie)],
        )
        receipt = _send_tx(acct, contract_addr, data, nonce, gas_price)
        return receipt.get("transactionHash")
    except Exception as exc:
        logger.warning("On-chain publishResult skipped/failed: %s", exc)
        return None


def finalize_election_tally(db: Session, election_id: int, paillier: PaillierService | None = None) -> dict[str, Any]:
    """Closes an election (if open), runs homomorphic tally, computes plurality/majority/tie, and publishes."""
    election = db.query(ElectionRecord).filter(ElectionRecord.id == election_id).first()
    if election is None:
        raise LookupError("Election not found")
    if election.state in ("Tallied", "TIE"):
        return {
            "election_id": election.id,
            "state": election.state,
            "is_tie": election.is_tie,
            "winner_name": election.winner_name,
            "winner_candidate_index": election.winner_candidate_index,
            "is_majority": election.is_majority,
            "tally_hash": election.tally_hash,
        }

    p_svc = paillier or _get_paillier()
    positions = (
        db.query(PositionRecord)
        .filter(PositionRecord.election_id == election_id)
        .order_by(PositionRecord.id.asc())
        .all()
    )
    if not positions:
        raise ValueError("Election has no positions")

    # Compute homomorphic tally for each position; primary position determines election winner/tie
    primary_pos = positions[0]
    for pos in positions:
        candidates = json.loads(pos.candidates_json)
        ballots = (
            db.query(EncryptedBallot)
            .filter(EncryptedBallot.election_id == election_id, EncryptedBallot.position_id == pos.id)
            .all()
        )
        vectors = [json.loads(b.ciphertexts_json) for b in ballots]
        tally = p_svc.homomorphic_sum_and_decrypt(vectors, len(candidates))
        pos.tally_counts_json = json.dumps(tally["counts"])
        pos.tally_hash = tally["tally_hash"]

    counts = json.loads(primary_pos.tally_counts_json)
    candidates = json.loads(primary_pos.candidates_json)
    total_valid = sum(counts)
    max_votes = max(counts) if counts else 0
    top_indices = [i for i, c in enumerate(counts) if c == max_votes]

    election.tally_hash = primary_pos.tally_hash
    election.published_at = _utcnow()

    if len(top_indices) > 1 or total_valid == 0:
        election.state = "TIE"
        election.is_tie = True
        election.winner_candidate_index = None
        election.winner_name = None
        election.is_majority = False
        tx_hash = _publish_result_onchain(election.onchain_id, primary_pos.tally_hash, 0, True)
        if tx_hash:
            election.publish_tx_hash = tx_hash
        append_audit_log(
            db,
            "SYSTEM",
            "ELECTION_TALLIED_TIE",
            "SUCCESS",
            f"Election {election.id} ended in a TIE (counts={counts})",
            actor_role="system",
        )
    else:
        win_idx = top_indices[0]
        win_votes = counts[win_idx]
        election.state = "Tallied"
        election.is_tie = False
        election.winner_candidate_index = win_idx
        election.winner_name = candidates[win_idx]
        election.is_majority = win_votes > (total_valid / 2)
        tx_hash = _publish_result_onchain(election.onchain_id, primary_pos.tally_hash, win_idx, False)
        if tx_hash:
            election.publish_tx_hash = tx_hash
        append_audit_log(
            db,
            "SYSTEM",
            "ELECTION_TALLIED",
            "SUCCESS",
            f"Election {election.id} winner={election.winner_name} (majority={election.is_majority}, counts={counts})",
            actor_role="system",
        )

    db.commit()
    return {
        "election_id": election.id,
        "state": election.state,
        "is_tie": election.is_tie,
        "winner_candidate_index": election.winner_candidate_index,
        "winner_name": election.winner_name,
        "is_majority": election.is_majority,
        "counts": counts,
        "candidates": candidates,
        "tally_hash": election.tally_hash,
        "publish_tx_hash": election.publish_tx_hash,
    }


_TALLY_ADVISORY_LOCK_ID = 88421001


def _try_acquire_tally_lock(sess: Session) -> bool:
    """Acquire a non-blocking PostgreSQL advisory lock so overlapping instances never double-tally."""
    bind = sess.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        acquired = sess.execute(
            text("SELECT pg_try_advisory_lock(:lock_id)"),
            {"lock_id": _TALLY_ADVISORY_LOCK_ID},
        ).scalar()
        return bool(acquired)
    return True


def _release_tally_lock(sess: Session) -> None:
    bind = sess.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        try:
            sess.execute(
                text("SELECT pg_advisory_unlock(:lock_id)"),
                {"lock_id": _TALLY_ADVISORY_LOCK_ID},
            )
        except Exception:
            pass


def run_due_tallies(db: Session | None = None, paillier: PaillierService | None = None) -> int:
    """Checks for Open elections whose end_time has passed and finalizes them."""
    own_db = db is None
    sess = db or SessionLocal()
    count = 0
    lock_acquired = False
    try:
        lock_acquired = _try_acquire_tally_lock(sess)
        if not lock_acquired:
            logger.info("run_due_tallies skipped: another worker holds the advisory lock")
            return 0
        now = _utcnow()
        open_elections = (
            sess.query(ElectionRecord)
            .filter(ElectionRecord.state == "Open", ElectionRecord.end_time.isnot(None))
            .all()
        )
        for el in open_elections:
            if _ensure_utc(el.end_time) <= now:
                finalize_election_tally(sess, el.id, paillier=paillier)
                count += 1
        return count
    except Exception as exc:
        if own_db:
            logger.warning("run_due_tallies skipped due to transient error: %s", type(exc).__name__)
            return count
        raise
    finally:
        if lock_acquired:
            _release_tally_lock(sess)
        if own_db:
            sess.close()


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        return
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(run_due_tallies, "interval", seconds=5, id="auto_tally_due_elections", replace_existing=True)
    _scheduler.start()


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
        _scheduler = None
