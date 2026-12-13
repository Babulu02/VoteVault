# Privacy, Data Inventory, Retention & DPDP Mapping (`docs/PRIVACY_AND_RETENTION.md`)

> **Research Prototype Notice:** VoteVault is a research prototype e-voting system. Date of birth entered during registration is self-declared and is not verified against an official government identity API.

## 1. Data Inventory

| Data Element | Where Stored | Protection / Representation | Never Stored |
| :--- | :--- | :--- | :--- |
| Full Name | PostgreSQL (`voters.full_name`, `admins.full_name`) | Plaintext string; excluded from public endpoints & on-chain state | On-chain |
| Date of Birth | **Not stored** | Used transiently in memory to check age >= 18; only `is_adult=true` and `age_verified_at` are persisted | Raw DOB |
| Aadhaar Number | PostgreSQL (`voters` / `admins`) | HMAC-SHA256 blind index (`AADHAAR_PEPPER`), last 4 digits, optional AES-256-GCM ciphertext (`AADHAAR_ENC_KEY`) when `STORE_AADHAAR_ENCRYPTED=true` | Plaintext 12-digit Aadhaar, logs |
| Email / Mobile (E.164) | PostgreSQL (`voters`, `admins`, `approvers`) | Used for single-channel/admin OTP delivery & notifications | Public API responses |
| Face Biometrics | PostgreSQL (`encrypted_embeddings`) | AES-256-GCM encrypted 512-D embeddings (`BIOMETRIC_ENC_KEY`, random 12-byte nonce) | Raw camera frames/images, on-chain biometrics |
| 4-Digit Voting PIN | PostgreSQL (`voters.pin_hash`) | Argon2id hash with server-side `PIN_PEPPER` | Plaintext PIN, logs |
| Passwords (Admin/Approver) | PostgreSQL (`admins`, `approvers`) | Argon2id hash with `PASSWORD_PEPPER` | Plaintext password, logs |
| Consent Record | PostgreSQL (`voters`) | `consent_version`, `consent_at`, SHA-256 `consent_hash` | — |
| Voter ID & Commitment | PostgreSQL + On-chain (`bytes32`) | Random 6-char ID (`ABC123`) + `keccak256` voter commitment | Link between Voter ID and candidate choice |
| Encrypted Ballot | PostgreSQL + On-chain (`bytes32` hash) | Paillier homomorphic ciphertext off-chain; `ciphertextHash` + `nullifierHash` on-chain | Plaintext vote choice |
| Audit Logs | PostgreSQL (`audit_logs`) | Hash-chained rows (`prev_hash`, `row_hash`); verified via `GET /api/audit/verify` | OTPs, PINs, passwords, Aadhaar, private keys |

## 2. Retention & Deletion Policy

- **Transient Challenge Data (`face_challenges`, `otp_challenges`, `admin_nonces`):** Short TTL (90s–300s); single-use and eligible for periodic purge after expiry.
- **Biometric Embeddings & Voter PII:** Retained only for active voter eligibility during the research study/election lifecycle. Upon account deletion request (cascade delete on `voters`), `encrypted_embeddings` are deleted via `ON DELETE CASCADE`.
- **On-Chain Records:** Immutable by design (`voterCommitment`, `nullifierHash`, `ciphertextHash`, `tallyHash`, `ResultPublished`). No personal data, raw biometrics, or plaintext votes are written on-chain.
- **Audit Logs:** Retained as tamper-evident hash-chained records; contain actor/action/status metadata without secrets or PII.

## 3. DPDP Act (2023) Principle Mapping

| DPDP Principle | VoteVault Implementation |
| :--- | :--- |
| **Notice & Explicit Consent (Sec. 5–6)** | Registration Step 2 presents a plain-language privacy summary and requires an unchecked consent checkbox before the camera can start; `consent_version`, `consent_at`, and `consent_hash` are recorded. |
| **Purpose Limitation & Data Minimisation (Sec. 4, 8)** | Only age eligibility (`is_adult`), encrypted embeddings (no raw images), blind-indexed Aadhaar, and salted/peppered hashes are stored. Admin voter list exposes `voter_id` and `full_name` only. |
| **Accuracy & Self-Declaration Notice** | UI and documentation explicitly disclose that self-declared DOB is not verified against an external authority. |
| **Storage Limitation & Right to Erasure (Sec. 8(7), 12)** | Short-lived OTP/face challenges expire automatically; deleting a voter cascades to `encrypted_embeddings`, while on-chain commitments remain pseudonymous. |
| **Reasonable Security Safeguards (Sec. 8(5))** | Argon2id + peppers for PINs/passwords, AES-256-GCM for embeddings and optional Aadhaar ciphertext, HMAC blind index for duplicate checks, rate limiting, lockouts, and hash-chained audit logs. |
