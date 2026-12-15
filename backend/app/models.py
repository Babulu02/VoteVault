from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, LargeBinary, String, Text
from sqlalchemy.orm import relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Voter(Base):
    __tablename__ = "voters"

    id = Column(Integer, primary_key=True, index=True)
    voter_id = Column(String(128), unique=True, nullable=False, index=True)
    voter_commitment = Column(String(66), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=True)
    aadhaar_blind_index = Column(String(64), unique=True, nullable=True, index=True)
    aadhaar_last4 = Column(String(4), nullable=True)
    aadhaar_ciphertext = Column(LargeBinary, nullable=True)
    contact_channel = Column(String(16), nullable=True)  # email | sms
    contact_value = Column(String(255), nullable=True)
    email = Column(String(255), nullable=True)
    phone = Column(String(32), nullable=True)
    is_adult = Column(Boolean, default=False, nullable=False)
    age_verified_at = Column(DateTime(timezone=True), nullable=True)
    consent_version = Column(String(32), nullable=True)
    consent_at = Column(DateTime(timezone=True), nullable=True)
    consent_hash = Column(String(64), nullable=True)
    preferred_language = Column(String(16), default="en", nullable=False)
    status = Column(String(32), default="ACTIVE", nullable=False)
    failed_face_attempts = Column(Integer, default=0, nullable=False)
    face_locked = Column(Boolean, default=False, nullable=False)
    face_verified = Column(Boolean, default=False, nullable=False)
    otp_verified = Column(Boolean, default=False, nullable=False)
    otp_fallback_triggered = Column(Boolean, default=False, nullable=False)
    pin_hash = Column(Text, nullable=True)
    pin_failed_attempts = Column(Integer, default=0, nullable=False)
    pin_locked = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    embeddings = relationship("EncryptedEmbedding", back_populates="voter", cascade="all, delete-orphan")


class EncryptedEmbedding(Base):
    __tablename__ = "encrypted_embeddings"

    id = Column(Integer, primary_key=True, index=True)
    voter_id = Column(Integer, ForeignKey("voters.id", ondelete="CASCADE"), nullable=False, index=True)
    pose = Column(String(16), nullable=False)  # center, left, right
    nonce = Column(LargeBinary(12), nullable=False)
    ciphertext = Column(LargeBinary, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    voter = relationship("Voter", back_populates="embeddings")


class FaceChallenge(Base):
    __tablename__ = "face_challenges"

    id = Column(Integer, primary_key=True, index=True)
    nonce = Column(String(64), unique=True, nullable=False, index=True)
    voter_id = Column(String(128), nullable=False, index=True)
    poses_json = Column(Text, nullable=False)  # e.g. '["left", "center", "right"]'
    used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class FaceStepUpToken(Base):
    __tablename__ = "face_stepup_tokens"

    id = Column(Integer, primary_key=True, index=True)
    jti = Column(String(64), unique=True, nullable=False, index=True)
    voter_id = Column(String(128), nullable=False, index=True)
    election_id = Column(Integer, nullable=False, index=True)
    mode = Column(String(16), default="face", nullable=False)  # "face" | "fallback"
    used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    voter_id = Column(String(128), nullable=True, index=True)
    actor_role = Column(String(32), nullable=True)
    action = Column(String(64), nullable=False)
    result = Column(String(32), nullable=False)  # SUCCESS, FAILURE, LOCKED, FALLBACK_TRIGGERED
    reason = Column(Text, nullable=True)
    nonce = Column(String(128), nullable=True)
    prev_hash = Column(String(64), nullable=True)
    row_hash = Column(String(64), nullable=True, index=True)
    timestamp = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class OTPChallenge(Base):
    __tablename__ = "otp_challenges"

    id = Column(Integer, primary_key=True, index=True)
    voter_id = Column(String(128), nullable=False, index=True)
    channel = Column(String(16), nullable=False)  # email, sms
    salt = Column(LargeBinary(16), nullable=False)
    otp_hash = Column(String(64), nullable=False)
    is_fallback = Column(Boolean, default=False, nullable=False)
    attempts = Column(Integer, default=0, nullable=False)
    max_attempts = Column(Integer, default=3, nullable=False)
    used = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class OTPRateLimit(Base):
    __tablename__ = "otp_rate_limits"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(160), nullable=False, index=True)  # e.g. "user:voter-1" or "ip:127.0.0.1"
    requested_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class AdminNonce(Base):
    __tablename__ = "admin_nonces"

    id = Column(Integer, primary_key=True, index=True)
    address = Column(String(64), nullable=False, index=True)
    nonce = Column(String(64), unique=True, nullable=False, index=True)
    message = Column(Text, nullable=False)
    used = Column(Boolean, default=False, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class ElectionRecord(Base):
    __tablename__ = "elections"

    id = Column(Integer, primary_key=True, index=True)
    onchain_id = Column(Integer, nullable=False, index=True)
    chain_id = Column(Integer, nullable=True)
    contract_address = Column(String(42), nullable=True)
    deployment_id = Column(String(64), nullable=True)
    title = Column(String(255), nullable=False)
    state = Column(String(32), default="Created", nullable=False)  # Created, Open, Closed, Tallied, TIE, STALE
    start_time = Column(DateTime(timezone=True), nullable=True)
    end_time = Column(DateTime(timezone=True), nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    close_reason = Column(Text, nullable=True)
    tally_hash = Column(String(66), nullable=True)
    winner_candidate_index = Column(Integer, nullable=True)
    winner_name = Column(String(255), nullable=True)
    is_majority = Column(Boolean, nullable=True)
    is_tie = Column(Boolean, default=False, nullable=False)
    tie_break_method = Column(String(128), nullable=True)
    tie_break_reason = Column(Text, nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    publish_tx_hash = Column(String(66), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    positions = relationship("PositionRecord", back_populates="election", cascade="all, delete-orphan")


class AdminAccount(Base):
    __tablename__ = "admins"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    aadhaar_blind_index = Column(String(64), unique=True, nullable=False, index=True)
    aadhaar_last4 = Column(String(4), nullable=False)
    aadhaar_ciphertext = Column(LargeBinary, nullable=True)
    password_hash = Column(Text, nullable=False)
    status = Column(String(32), default="PENDING_APPROVAL", nullable=False, index=True)  # PENDING_APPROVAL|APPROVED|REJECTED|LOCKED
    approved_by = Column(String(64), nullable=True)
    rejection_reason = Column(Text, nullable=True)
    failed_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ApproverAccount(Base):
    __tablename__ = "approvers"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(Text, nullable=False)
    must_change_password = Column(Boolean, default=True, nullable=False)
    failed_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class PositionRecord(Base):
    __tablename__ = "positions"

    id = Column(Integer, primary_key=True, index=True)
    election_id = Column(Integer, ForeignKey("elections.id", ondelete="CASCADE"), nullable=False, index=True)
    onchain_position_id = Column(Integer, nullable=False)
    name = Column(String(255), nullable=False)
    candidates_json = Column(Text, nullable=False)  # JSON list of candidate names
    tally_counts_json = Column(Text, nullable=True)
    tally_hash = Column(String(66), nullable=True)

    election = relationship("ElectionRecord", back_populates="positions")


class EncryptedBallot(Base):
    __tablename__ = "encrypted_ballots"

    id = Column(Integer, primary_key=True, index=True)
    ballot_uuid = Column(String(64), unique=True, nullable=False, index=True)
    election_id = Column(Integer, nullable=False, index=True)
    position_id = Column(Integer, nullable=False, index=True)
    nullifier_hash = Column(String(66), unique=True, nullable=False, index=True)
    ciphertext_hash = Column(String(66), nullable=False)
    offchain_pointer = Column(String(255), nullable=False)
    ciphertexts_json = Column(Text, nullable=False)
    tx_hash = Column(String(66), nullable=True)
    receipt_code = Column(String(66), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
