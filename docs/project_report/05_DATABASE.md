# 05. Database Schema & Data Inventory

Schema defined in `backend/app/models.py` and migrated via `backend/alembic/versions/0001_phase1_schema.py` (supports PostgreSQL/Neon and local SQLite).

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
  voters ||--o{ encrypted_embeddings : "has (CASCADE)"
  elections ||--o{ positions : "has (CASCADE)"
  voters {
    int id PK
    string voter_id UK
    string voter_commitment UK
    string full_name
    string aadhaar_blind_index UK
    string aadhaar_last4
    bytes aadhaar_ciphertext
    bool is_adult
    datetime age_verified_at
    string consent_version
    datetime consent_at
    string consent_hash
    text pin_hash
    bool pin_locked
    bool face_verified
    bool otp_verified
    bool otp_fallback_triggered
  }
  encrypted_embeddings {
    int id PK
    int voter_id FK
    string pose
    bytes nonce
    bytes ciphertext
  }
  admins {
    int id PK
    string username UK
    string email UK
    string aadhaar_blind_index UK
    string aadhaar_last4
    text password_hash
    string status
    string approved_by
  }
  approvers {
    int id PK
    string username UK
    string email UK
    text password_hash
    bool must_change_password
  }
  elections {
    int id PK
    int onchain_id
    string title
    string state
    datetime start_time
    datetime end_time
    string tally_hash
    string winner_name
    bool is_majority
    bool is_tie
  }
  positions {
    int id PK
    int election_id FK
    int onchain_position_id
    string name
    text candidates_json
    text tally_counts_json
  }
  encrypted_ballots {
    int id PK
    string ballot_uuid UK
    int election_id
    int position_id
    string nullifier_hash UK
    string ciphertext_hash
    text ciphertexts_json
    string tx_hash
    string receipt_code
  }
  audit_logs {
    int id PK
    string voter_id
    string actor_role
    string action
    string result
    string prev_hash
    string row_hash
  }
```

## 2. Tables & Key Columns (`backend/app/models.py`)
- **`voters`:** `id` (PK), `voter_id` (unique `String(128)`, indexed), `voter_commitment` (unique `String(66)`), `full_name`, `aadhaar_blind_index` (unique `String(64)`), `aadhaar_last4`, `aadhaar_ciphertext` (`LargeBinary`, nullable), `contact_channel`, `contact_value`, `email`, `phone`, `is_adult` (`Boolean`), `age_verified_at`, `consent_version`, `consent_at`, `consent_hash`, `preferred_language`, `status`, `failed_face_attempts`, `face_locked`, `face_verified`, `otp_verified`, `otp_fallback_triggered`, `pin_hash` (`Text`), `pin_failed_attempts`, `pin_locked`, `created_at`.
- **`encrypted_embeddings`:** `id`, `voter_id` (`FK -> voters.id ON DELETE CASCADE`), `pose` (`center|left|right`), `nonce` (`LargeBinary(12)`), `ciphertext` (`LargeBinary`), `created_at`.
- **`face_challenges`:** `id`, `nonce` (unique), `voter_id`, `poses_json`, `used`, `created_at`, `expires_at`.
- **`audit_logs`:** `id`, `voter_id`, `actor_role`, `action`, `result`, `reason`, `nonce`, `prev_hash` (`String(64)`), `row_hash` (`String(64)`), `timestamp`.
- **`otp_challenges` & `otp_rate_limits`:** Salted PBKDF2-HMAC-SHA256 `otp_hash`, `salt` (`LargeBinary(16)`), `attempts`, `max_attempts`, `used`, `expires_at`; sliding-window rate-limit timestamps (`key`, `requested_at`).
- **`admin_nonces`:** SIWE nonces (`address`, `nonce`, `message`, `used`, `expires_at`).
- **`admins`:** `id`, `username` (unique), `full_name`, `email` (unique), `aadhaar_blind_index` (unique), `aadhaar_last4`, `aadhaar_ciphertext`, `password_hash`, `status` (`PENDING_APPROVAL|APPROVED|REJECTED|LOCKED`), `approved_by`, `rejection_reason`, `failed_attempts`, `locked_until`, `created_at`.
- **`approvers`:** `id`, `username` (unique), `email` (unique), `password_hash`, `must_change_password`, `failed_attempts`, `locked_until`, `created_at`.
- **`elections` & `positions`:** `onchain_id`, `title`, `state`, `start_time`, `end_time`, `duration_seconds`, `close_reason`, `tally_hash`, `winner_candidate_index`, `winner_name`, `is_majority`, `is_tie`, `tie_break_method`, `tie_break_reason`, `published_at`, `publish_tx_hash`; `positions` stores `candidates_json`, `tally_counts_json`, `tally_hash`.
- **`encrypted_ballots`:** `ballot_uuid` (unique), `election_id`, `position_id`, `nullifier_hash` (unique `String(66)` — no `voter_id` column!), `ciphertext_hash`, `offchain_pointer`, `ciphertexts_json`, `tx_hash`, `receipt_code`.

## 3. Data Inventory (Stored vs Deliberately Not Stored)
- **Stored Encrypted:** Face 512-D embeddings (`AES-256-GCM` in `encrypted_embeddings`); optional Aadhaar (`AES-256-GCM` when `STORE_AADHAAR_ENCRYPTED=true`); Paillier ballot vectors (`encrypted_ballots`).
- **Stored Hashed:** 4-digit PIN (`Argon2id + PIN_PEPPER`), Admin/Approver passwords (`Argon2id + PASSWORD_PEPPER`), Aadhaar uniqueness (`HMAC-SHA256` blind index with `AADHAAR_PEPPER`), OTPs (`PBKDF2-HMAC-SHA256` with 16-byte random salt), consent text (`SHA-256`).
- **Deliberately NOT Stored:** Raw camera frames/images, raw Date of Birth (only `is_adult=true` and `age_verified_at`), plaintext 12-digit Aadhaar (when `STORE_AADHAAR_ENCRYPTED=false` or in logs), plaintext PINs/passwords/OTPs, and any `voter_id -> candidate` or `voter_id -> ballot_uuid` foreign key.
