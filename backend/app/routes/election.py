import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.audit_service import append_audit_log
from app.config import settings
from app.crypto.chain_relayer import get_code_at_address, get_deployment_config, relay_cast_vote, resolve_contract_address
from app.crypto.paillier_service import PaillierService
from app.crypto.tally_scheduler import finalize_election_tally
from app.db import get_db
from app.models import AuditLog, ElectionRecord, EncryptedBallot, PositionRecord, Voter
from app.routes.auth_roles import require_role
from app.routes.session import get_current_session

router = APIRouter(prefix="/api/election", tags=["election"])

_paillier: PaillierService | None = None


def get_paillier_service() -> PaillierService:
    global _paillier
    if _paillier is None:
        _paillier = PaillierService()
    return _paillier


class CreateElectionInput(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    onchain_id: int = Field(default=1, ge=1)


class AddPositionInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    onchain_position_id: int = Field(default=1, ge=1)
    candidates: list[str] = Field(..., min_length=2)


class UpdateStateInput(BaseModel):
    state: str = Field(..., pattern="^(Created|Open|Closed|Tallied)$")


class PrepareBallotInput(BaseModel):
    voter_id: str = Field(..., min_length=1, max_length=128)
    election_id: int = Field(..., ge=1)
    position_id: int = Field(..., ge=1)
    candidate_index: int = Field(..., ge=0)


class SubmitEncryptedBallotInput(BaseModel):
    election_id: int = Field(..., ge=1)
    position_id: int = Field(..., ge=1)
    ciphertexts: list[str] = Field(..., min_length=2)
    ciphertext_hash: str = Field(..., min_length=66, max_length=66)


class ConfirmBallotInput(BaseModel):
    ballot_uuid: str
    tx_hash: str
    receipt_code: str


class RelayBallotInput(BaseModel):
    ballot_uuid: str
    voter_id: str = Field(..., min_length=1, max_length=128)
    contract_address: str | None = None


@router.get("/public-key")
def get_public_key(paillier: PaillierService = Depends(get_paillier_service)):
    return paillier.get_public_key_dict()


@router.post("/create")
def create_election(req: CreateElectionInput, db: Session = Depends(get_db)):
    cfg = get_deployment_config()
    row = ElectionRecord(
        title=req.title,
        onchain_id=req.onchain_id,
        state="Created",
        chain_id=cfg.get("chainId"),
        contract_address=cfg.get("contractAddress") or None,
        deployment_id=cfg.get("deploymentId") or None,
    )
    db.add(row)
    db.add(AuditLog(voter_id="EA", action="ELECTION_CREATED", result="SUCCESS", reason=req.title))
    db.commit()
    db.refresh(row)
    return {"id": row.id, "onchain_id": row.onchain_id, "title": row.title, "state": row.state}


@router.post("/{election_id}/positions")
def add_position(election_id: int, req: AddPositionInput, db: Session = Depends(get_db)):
    election = db.query(ElectionRecord).filter(ElectionRecord.id == election_id).first()
    if election is None:
        raise HTTPException(status_code=404, detail="Election not found")
    pos = PositionRecord(
        election_id=election_id,
        onchain_position_id=req.onchain_position_id,
        name=req.name,
        candidates_json=json.dumps(req.candidates),
    )
    db.add(pos)
    db.commit()
    db.refresh(pos)
    return {
        "id": pos.id,
        "election_id": election_id,
        "onchain_position_id": pos.onchain_position_id,
        "name": pos.name,
        "candidates": req.candidates,
    }


class OpenElectionInput(BaseModel):
    duration_seconds: int = Field(..., gt=0)


class CloseEarlyInput(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class TieBreakInput(BaseModel):
    winner_candidate_index: int = Field(..., ge=0)
    method: str = Field(..., min_length=2, max_length=128)
    reason: str = Field(..., min_length=3, max_length=500)


@router.post("/{election_id}/open")
def open_election_with_timer(
    election_id: int,
    req: OpenElectionInput,
    db: Session = Depends(get_db),
    session: dict = Depends(require_role("admin")),
):
    if req.duration_seconds > settings.max_election_duration_seconds:
        raise HTTPException(
            status_code=400,
            detail=f"Duration cannot exceed {settings.max_election_duration_seconds} seconds",
        )
    election = db.query(ElectionRecord).filter(ElectionRecord.id == election_id).first()
    if election is None:
        raise HTTPException(status_code=404, detail="Election not found")
    if election.state != "Created":
        raise HTTPException(status_code=400, detail=f"Election is {election.state}, must be Created")

    now = datetime.now(timezone.utc)
    end_time = now + timedelta(seconds=req.duration_seconds)
    cfg = get_deployment_config()
    election.state = "Open"
    election.start_time = now
    election.end_time = end_time
    election.duration_seconds = req.duration_seconds
    if not election.chain_id and cfg.get("chainId"):
        election.chain_id = cfg.get("chainId")
    if not election.contract_address and cfg.get("contractAddress"):
        election.contract_address = cfg.get("contractAddress")
    if not election.deployment_id and cfg.get("deploymentId"):
        election.deployment_id = cfg.get("deploymentId")
    append_audit_log(
        db,
        session["sub"],
        "ELECTION_OPENED",
        "SUCCESS",
        f"Opened election {election_id} for {req.duration_seconds}s (ends {end_time.isoformat()})",
        actor_role="admin",
    )
    db.commit()
    return {
        "id": election.id,
        "state": election.state,
        "start_time": now.isoformat(),
        "end_time": end_time.isoformat(),
        "duration_seconds": req.duration_seconds,
    }


@router.post("/{election_id}/close-early")
def close_election_early(
    election_id: int,
    req: CloseEarlyInput,
    db: Session = Depends(get_db),
    session: dict = Depends(require_role("admin")),
    paillier: PaillierService = Depends(get_paillier_service),
):
    election = db.query(ElectionRecord).filter(ElectionRecord.id == election_id).first()
    if election is None:
        raise HTTPException(status_code=404, detail="Election not found")
    if election.state != "Open":
        raise HTTPException(status_code=400, detail="Election is not Open")

    election.state = "Closed"
    election.close_reason = req.reason.strip()
    append_audit_log(
        db,
        session["sub"],
        "ELECTION_CLOSED_EARLY",
        "SUCCESS",
        f"Closed election {election_id} early: {election.close_reason}",
        actor_role="admin",
    )
    db.commit()
    return finalize_election_tally(db, election_id, paillier=paillier)


@router.post("/{election_id}/tie-break")
def record_tie_break(
    election_id: int,
    req: TieBreakInput,
    db: Session = Depends(get_db),
    session: dict = Depends(require_role("admin")),
):
    election = db.query(ElectionRecord).filter(ElectionRecord.id == election_id).first()
    if election is None:
        raise HTTPException(status_code=404, detail="Election not found")
    if election.state != "TIE" or not election.is_tie:
        raise HTTPException(status_code=400, detail="Tie-break is only allowed when election status is TIE")

    pos = db.query(PositionRecord).filter(PositionRecord.election_id == election_id).order_by(PositionRecord.id.asc()).first()
    if pos is None:
        raise HTTPException(status_code=404, detail="Position not found")
    candidates = json.loads(pos.candidates_json)
    if req.winner_candidate_index >= len(candidates):
        raise HTTPException(status_code=400, detail="Invalid candidate index")

    election.winner_candidate_index = req.winner_candidate_index
    election.winner_name = candidates[req.winner_candidate_index]
    election.is_tie = False
    election.state = "Tallied"
    election.tie_break_method = req.method.strip()
    election.tie_break_reason = req.reason.strip()

    append_audit_log(
        db,
        session["sub"],
        "ELECTION_TIE_BREAK",
        "SUCCESS",
        f"Election {election_id} tie-break winner={election.winner_name}, method={election.tie_break_method}, reason={election.tie_break_reason}",
        actor_role="admin",
    )
    db.commit()
    return {
        "election_id": election.id,
        "state": election.state,
        "winner_candidate_index": election.winner_candidate_index,
        "winner_name": election.winner_name,
        "tie_break_method": election.tie_break_method,
        "tie_break_reason": election.tie_break_reason,
    }


@router.get("/admin/voters")
def admin_list_voters(
    search: str = Query(default="", max_length=128),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    db: Session = Depends(get_db),
    _session: dict = Depends(require_role("admin")),
):
    """Returns Voter ID and Full Name only (no Aadhaar, contact, biometric, or PIN data)."""
    q = db.query(Voter)
    term = search.strip()
    if term:
        like = f"%{term}%"
        q = q.filter((Voter.voter_id.ilike(like)) | (Voter.full_name.ilike(like)))
    total = q.count()
    rows = (
        q.order_by(Voter.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "voters": [{"voter_id": v.voter_id, "full_name": v.full_name or "-"} for v in rows],
    }


@router.delete("/admin/voters/{voter_id}")
def admin_delete_voter(
    voter_id: str,
    db: Session = Depends(get_db),
    session: dict = Depends(require_role("admin")),
):
    voter = db.query(Voter).filter(Voter.voter_id == voter_id).first()
    if voter is None:
        raise HTTPException(status_code=404, detail="Voter not found")
    db.delete(voter)
    append_audit_log(
        db,
        session["sub"],
        "VOTER_DELETED",
        "SUCCESS",
        f"Deleted voter {voter_id}",
        actor_role="admin",
    )
    db.commit()
    return {"deleted": True, "voter_id": voter_id}


@router.post("/{election_id}/state")
def update_election_state(election_id: int, req: UpdateStateInput, db: Session = Depends(get_db)):
    election = db.query(ElectionRecord).filter(ElectionRecord.id == election_id).first()
    if election is None:
        raise HTTPException(status_code=404, detail="Election not found")
    election.state = req.state
    db.add(
        AuditLog(
            voter_id="EA",
            action="ELECTION_STATE",
            result="SUCCESS",
            reason=f"Election {election_id} -> {req.state}",
        )
    )
    db.commit()
    return {"id": election.id, "state": election.state}


def mark_stale_elections_on_startup(db: Session) -> int:
    """Mark Created/Open elections as STALE if their contract/deployment no longer exists on-chain."""
    cfg = get_deployment_config(force_refresh=True)
    active_addr = (cfg.get("contractAddress") or "").strip().lower()
    active_dep_id = (cfg.get("deploymentId") or "").strip()
    active_chain_id = cfg.get("chainId")

    rows = db.query(ElectionRecord).filter(ElectionRecord.state.in_(("Created", "Open"))).all()
    if not rows:
        return 0

    code_cache: dict[str, str | None] = {}
    marked = 0
    for e in rows:
        el_addr = (e.contract_address or "").strip().lower()
        el_dep = (e.deployment_id or "").strip()

        mismatch = False
        if e.chain_id is not None and active_chain_id and int(e.chain_id) != int(active_chain_id):
            mismatch = True
        elif el_addr and active_addr and el_addr != active_addr:
            mismatch = True
        elif el_dep and active_dep_id and el_dep != active_dep_id:
            mismatch = True
        else:
            check_addr = el_addr or active_addr
            if check_addr:
                if check_addr not in code_cache:
                    code_cache[check_addr] = get_code_at_address(check_addr)
                code = code_cache[check_addr]
                if code is not None and (code == "0x" or len(code) <= 2):
                    mismatch = True

        if mismatch:
            e.state = "STALE"
            marked += 1

    if marked:
        append_audit_log(
            db,
            "system",
            "ELECTIONS_MARKED_STALE",
            "SUCCESS",
            f"Marked {marked} election(s) STALE due to chain/contract reset",
            actor_role="system",
        )
        db.commit()
    return marked


@router.get("/list")
def list_elections(include_stale: bool = False, db: Session = Depends(get_db)):
    q = db.query(ElectionRecord)
    if not include_stale:
        q = q.filter(ElectionRecord.state != "STALE")
    elections = q.order_by(ElectionRecord.id.desc()).all()
    out = []
    for e in elections:
        votes_cast = db.query(EncryptedBallot).filter(EncryptedBallot.election_id == e.id).count()
        out.append(
            {
                "id": e.id,
                "onchain_id": e.onchain_id,
                "title": e.title,
                "state": e.state,
                "start_time": e.start_time.isoformat() if e.start_time else None,
                "end_time": e.end_time.isoformat() if e.end_time else None,
                "duration_seconds": e.duration_seconds,
                "votes_cast": votes_cast,
                "tally_hash": e.tally_hash if e.state in ("Tallied", "TIE", "Closed") else None,
                "winner_candidate_index": e.winner_candidate_index if e.state == "Tallied" else None,
                "winner_name": e.winner_name if e.state == "Tallied" else None,
                "is_majority": e.is_majority if e.state == "Tallied" else None,
                "is_tie": e.is_tie,
                "tie_break_method": e.tie_break_method,
                "tie_break_reason": e.tie_break_reason,
                "published_at": e.published_at.isoformat() if e.published_at else None,
                "publish_tx_hash": e.publish_tx_hash,
                "positions": [
                    {
                        "id": p.id,
                        "onchain_position_id": p.onchain_position_id,
                        "name": p.name,
                        "candidates": json.loads(p.candidates_json),
                        "tally_counts": json.loads(p.tally_counts_json) if (p.tally_counts_json and e.state in ("Tallied", "TIE")) else None,
                        "tally_hash": p.tally_hash if e.state in ("Tallied", "TIE") else None,
                    }
                    for p in e.positions
                ],
            }
        )
    return out


@router.get("/public-stats")
def public_stats(db: Session = Depends(get_db)):
    """Public aggregate counts only (no personal data)."""
    open_elections_count = db.query(ElectionRecord).filter(ElectionRecord.state == "Open").count()
    registered_voters_count = db.query(Voter).count()
    published_results_count = (
        db.query(ElectionRecord)
        .filter(ElectionRecord.state.in_(["Tallied", "TIE", "Closed"]))
        .count()
    )
    return {
        "open_elections_count": open_elections_count,
        "registered_voters_count": registered_voters_count,
        "published_results_count": published_results_count,
    }


@router.get("/public-results")
def public_results(db: Session = Depends(get_db)):
    """Public list of closed/published elections (no personal data)."""
    rows = (
        db.query(ElectionRecord)
        .filter(ElectionRecord.state.in_(["Tallied", "TIE", "Closed"]))
        .order_by(ElectionRecord.id.desc())
        .all()
    )
    return [
        {
            "id": e.id,
            "onchain_id": e.onchain_id,
            "title": e.title,
            "state": e.state,
            "winner_candidate_index": e.winner_candidate_index,
            "winner_name": e.winner_name,
            "is_majority": e.is_majority,
            "is_tie": e.is_tie,
            "tie_break_method": e.tie_break_method,
            "tie_break_reason": e.tie_break_reason,
            "tally_hash": e.tally_hash,
            "publish_tx_hash": e.publish_tx_hash,
            "published_at": e.published_at.isoformat() if e.published_at else None,
            "end_time": e.end_time.isoformat() if e.end_time else None,
            "positions": [
                {
                    "id": p.id,
                    "onchain_position_id": p.onchain_position_id,
                    "name": p.name,
                    "candidates": json.loads(p.candidates_json),
                    "tally_counts": json.loads(p.tally_counts_json) if p.tally_counts_json else None,
                    "tally_hash": p.tally_hash,
                }
                for p in e.positions
            ],
        }
        for e in rows
    ]


@router.get("/my-voted")
def my_voted_positions(
    db: Session = Depends(get_db),
    session: dict = Depends(get_current_session),
):
    """Returns position_ids already voted on-chain by the authenticated voter (computed via nullifier hash)."""
    if session.get("role") != "voter":
        return {"voted_positions": {}}
    voter_id = session["sub"]
    positions = db.query(PositionRecord).all()
    voted: dict[int, dict[str, str]] = {}
    for pos in positions:
        nh = "0x" + hashlib.sha256(f"{voter_id}:{pos.election_id}:{pos.id}".encode("utf-8")).hexdigest()
        b = db.query(EncryptedBallot).filter(EncryptedBallot.nullifier_hash == nh, EncryptedBallot.tx_hash.isnot(None)).first()
        if b is not None and b.tx_hash:
            voted[pos.id] = {"tx_hash": b.tx_hash, "receipt_code": b.receipt_code or ""}
    return {"voted_positions": voted}


@router.post("/ballot/submit-encrypted")
def submit_encrypted_ballot(
    req: SubmitEncryptedBallotInput,
    db: Session = Depends(get_db),
    session: dict = Depends(get_current_session),
):
    """Stores a browser-encrypted Paillier ciphertext vector without the server ever seeing the plaintext choice."""
    if session.get("role") != "voter":
        raise HTTPException(status_code=403, detail="Voter session required")
    voter_id = session["sub"]
    voter = db.query(Voter).filter(Voter.voter_id == voter_id).first()
    if voter is None:
        raise HTTPException(status_code=404, detail="Voter not registered")
    if not voter.otp_verified:
        raise HTTPException(status_code=403, detail="Complete authentication before voting")

    election = db.query(ElectionRecord).filter(ElectionRecord.id == req.election_id).first()
    if election is None:
        raise HTTPException(status_code=404, detail="Election not found")
    if election.state != "Open":
        raise HTTPException(status_code=400, detail=f"Election is {election.state}, not Open")

    pos = (
        db.query(PositionRecord)
        .filter(PositionRecord.election_id == req.election_id, PositionRecord.id == req.position_id)
        .first()
    )
    if pos is None:
        raise HTTPException(status_code=404, detail="Position not found")

    candidates = json.loads(pos.candidates_json)
    if len(req.ciphertexts) != len(candidates):
        raise HTTPException(status_code=400, detail="Encrypted vector length does not match candidates")

    nullifier_hash = "0x" + hashlib.sha256(
        f"{voter_id}:{req.election_id}:{req.position_id}".encode("utf-8")
    ).hexdigest()
    existing = db.query(EncryptedBallot).filter(EncryptedBallot.nullifier_hash == nullifier_hash).first()
    if existing is not None:
        if existing.tx_hash:
            raise HTTPException(status_code=409, detail="Ballot already cast for this position")
        db.delete(existing)
        db.flush()

    ballot_uuid = uuid.uuid4().hex
    offchain_pointer = f"offchain://ballot/{ballot_uuid}"
    db.add(
        EncryptedBallot(
            ballot_uuid=ballot_uuid,
            election_id=req.election_id,
            position_id=req.position_id,
            nullifier_hash=nullifier_hash,
            ciphertext_hash=req.ciphertext_hash,
            offchain_pointer=offchain_pointer,
            ciphertexts_json=json.dumps(req.ciphertexts),
        )
    )
    append_audit_log(
        db,
        voter_id,
        "BALLOT_ENCRYPTED",
        "SUCCESS",
        f"Stored browser-encrypted ballot for election={req.election_id}, position={req.position_id}",
        actor_role="voter",
    )
    db.commit()
    return {
        "ballot_uuid": ballot_uuid,
        "onchain_election_id": election.onchain_id,
        "onchain_position_id": pos.onchain_position_id,
        "voter_commitment": voter.voter_commitment,
        "nullifier_hash": nullifier_hash,
        "ciphertext_hash": req.ciphertext_hash,
        "offchain_pointer": offchain_pointer,
    }


@router.post("/ballot/prepare")
def prepare_ballot(
    req: PrepareBallotInput,
    db: Session = Depends(get_db),
    paillier: PaillierService = Depends(get_paillier_service),
):
    voter = db.query(Voter).filter(Voter.voter_id == req.voter_id).first()
    if voter is None:
        raise HTTPException(status_code=404, detail="Voter not registered")
    if not voter.otp_verified:
        raise HTTPException(status_code=403, detail="Complete authentication (face + OTP or fallback) before voting")

    election = db.query(ElectionRecord).filter(ElectionRecord.id == req.election_id).first()
    if election is None:
        raise HTTPException(status_code=404, detail="Election not found")
    if election.state != "Open":
        raise HTTPException(status_code=400, detail=f"Election is {election.state}, not Open")

    pos = (
        db.query(PositionRecord)
        .filter(PositionRecord.election_id == req.election_id, PositionRecord.id == req.position_id)
        .first()
    )
    if pos is None:
        raise HTTPException(status_code=404, detail="Position not found")

    candidates = json.loads(pos.candidates_json)
    if req.candidate_index >= len(candidates):
        raise HTTPException(status_code=400, detail="Invalid candidate index")

    nullifier_hash = "0x" + hashlib.sha256(
        f"{req.voter_id}:{req.election_id}:{req.position_id}".encode("utf-8")
    ).hexdigest()
    existing = db.query(EncryptedBallot).filter(EncryptedBallot.nullifier_hash == nullifier_hash).first()
    if existing is not None:
        if existing.tx_hash:
            raise HTTPException(status_code=409, detail="Ballot already cast for this position")
        # Previous attempt was never confirmed on-chain; replace it so voter isn't locked out
        db.delete(existing)
        db.flush()

    enc = paillier.encrypt_ballot(req.candidate_index, len(candidates))
    ballot_uuid = uuid.uuid4().hex
    offchain_pointer = f"offchain://ballot/{ballot_uuid}"

    db.add(
        EncryptedBallot(
            ballot_uuid=ballot_uuid,
            election_id=req.election_id,
            position_id=req.position_id,
            nullifier_hash=nullifier_hash,
            ciphertext_hash=enc["ciphertext_hash"],
            offchain_pointer=offchain_pointer,
            ciphertexts_json=json.dumps(enc["ciphertexts"]),
        )
    )
    db.add(
        AuditLog(
            voter_id=req.voter_id,
            action="BALLOT_ENCRYPTED",
            result="SUCCESS",
            reason=f"Prepared Paillier ballot for election={req.election_id}, position={req.position_id}",
        )
    )
    db.commit()

    return {
        "ballot_uuid": ballot_uuid,
        "onchain_election_id": election.onchain_id,
        "onchain_position_id": pos.onchain_position_id,
        "voter_commitment": voter.voter_commitment,
        "nullifier_hash": nullifier_hash,
        "ciphertext_hash": enc["ciphertext_hash"],
        "offchain_pointer": offchain_pointer,
    }


@router.post("/ballot/confirm")
def confirm_ballot(req: ConfirmBallotInput, db: Session = Depends(get_db)):
    ballot = db.query(EncryptedBallot).filter(EncryptedBallot.ballot_uuid == req.ballot_uuid).first()
    if ballot is None:
        raise HTTPException(status_code=404, detail="Ballot not found")
    ballot.tx_hash = req.tx_hash
    ballot.receipt_code = req.receipt_code
    db.add(
        AuditLog(
            voter_id=None,
            action="BALLOT_CONFIRMED",
            result="SUCCESS",
            reason=f"tx={req.tx_hash}, receipt={req.receipt_code}",
        )
    )
    db.commit()
    return {"status": "confirmed", "tx_hash": req.tx_hash, "receipt_code": req.receipt_code}


@router.post("/ballot/relay")
def relay_ballot(req: RelayBallotInput, db: Session = Depends(get_db)):
    ballot = db.query(EncryptedBallot).filter(EncryptedBallot.ballot_uuid == req.ballot_uuid).first()
    if ballot is None:
        raise HTTPException(status_code=404, detail="Ballot not found")
    if ballot.tx_hash:
        return {"status": "confirmed", "tx_hash": ballot.tx_hash, "receipt_code": ballot.receipt_code}

    voter = db.query(Voter).filter(Voter.voter_id == req.voter_id).first()
    if voter is None:
        raise HTTPException(status_code=404, detail="Voter not registered")
    election = db.query(ElectionRecord).filter(ElectionRecord.id == ballot.election_id).first()
    pos = db.query(PositionRecord).filter(PositionRecord.id == ballot.position_id).first()
    if election is None or pos is None:
        raise HTTPException(status_code=404, detail="Election or position not found")

    try:
        target_contract = resolve_contract_address(req.contract_address)
        tx_hash, receipt_code = relay_cast_vote(
            contract_address=target_contract,
            onchain_election_id=election.onchain_id,
            onchain_position_id=pos.onchain_position_id,
            voter_commitment=voter.voter_commitment,
            nullifier_hash=ballot.nullifier_hash,
            ciphertext_hash=ballot.ciphertext_hash,
            offchain_pointer=ballot.offchain_pointer,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Blockchain relay failed: {exc}") from exc

    ballot.tx_hash = tx_hash
    ballot.receipt_code = receipt_code
    db.add(
        AuditLog(
            voter_id=None,
            action="BALLOT_CONFIRMED",
            result="SUCCESS",
            reason=f"relayed tx={tx_hash}, receipt={receipt_code}",
        )
    )
    db.commit()
    return {"status": "confirmed", "tx_hash": tx_hash, "receipt_code": receipt_code}


@router.post("/{election_id}/tally/{position_id}")
def compute_homomorphic_tally(
    election_id: int,
    position_id: int,
    db: Session = Depends(get_db),
    paillier: PaillierService = Depends(get_paillier_service),
):
    election = db.query(ElectionRecord).filter(ElectionRecord.id == election_id).first()
    if election is None:
        raise HTTPException(status_code=404, detail="Election not found")
    if election.state not in ("Closed", "Tallied"):
        raise HTTPException(status_code=400, detail="Election must be Closed before tallying")

    pos = (
        db.query(PositionRecord)
        .filter(PositionRecord.election_id == election_id, PositionRecord.id == position_id)
        .first()
    )
    if pos is None:
        raise HTTPException(status_code=404, detail="Position not found")

    candidates = json.loads(pos.candidates_json)
    ballots = (
        db.query(EncryptedBallot)
        .filter(EncryptedBallot.election_id == election_id, EncryptedBallot.position_id == position_id)
        .all()
    )
    vectors = [json.loads(b.ciphertexts_json) for b in ballots]
    tally = paillier.homomorphic_sum_and_decrypt(vectors, len(candidates))

    pos.tally_counts_json = json.dumps(tally["counts"])
    pos.tally_hash = tally["tally_hash"]
    election.state = "Tallied"
    db.add(
        AuditLog(
            voter_id="EA",
            action="TALLY_COMPUTED",
            result="SUCCESS",
            reason=f"election={election_id}, position={position_id}, counts={tally['counts']}, hash={tally['tally_hash']}",
        )
    )
    db.commit()

    return {
        "election_id": election_id,
        "position_id": position_id,
        "onchain_election_id": election.onchain_id,
        "onchain_position_id": pos.onchain_position_id,
        "candidates": candidates,
        "counts": tally["counts"],
        "tally_hash": tally["tally_hash"],
        "total_ballots": len(vectors),
    }


@router.get("/admin/overview")
def admin_overview(db: Session = Depends(get_db)):
    voters = db.query(Voter).order_by(Voter.id.desc()).all()
    ballots = db.query(EncryptedBallot).order_by(EncryptedBallot.id.desc()).all()
    logs = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(100).all()
    return {
        "registered_voters_count": len(voters),
        "votes_cast_count": len(ballots),
        "voters": [
            {
                "voter_id": v.voter_id,
                "voter_commitment": v.voter_commitment,
                "face_verified": v.face_verified,
                "otp_verified": v.otp_verified,
                "face_locked": v.face_locked,
                "otp_fallback_triggered": v.otp_fallback_triggered,
            }
            for v in voters
        ],
        "ballots": [
            {
                "ballot_uuid": b.ballot_uuid,
                "election_id": b.election_id,
                "position_id": b.position_id,
                "ciphertext_hash": b.ciphertext_hash,
                "tx_hash": b.tx_hash,
                "receipt_code": b.receipt_code,
            }
            for b in ballots
        ],
        "audit_logs": [
            {
                "id": l.id,
                "voter_id": l.voter_id,
                "action": l.action,
                "result": l.result,
                "reason": l.reason,
                "timestamp": l.timestamp.isoformat(),
            }
            for l in logs
        ],
    }
