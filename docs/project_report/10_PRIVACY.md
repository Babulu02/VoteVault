# 10. Privacy & Data Protection

> **Disclaimer:** The DPDP Act mapping below reflects **system design intent** for a research prototype and **does not constitute legal advice**.

## 1. Data Minimization & Consent Capture
- **No Raw Images:** Camera frames are decoded in memory to extract 512-D embeddings, encrypted via `AES-256-GCM`, and immediately discarded (`backend/app/biometrics/service.py`).
- **No Date of Birth Stored:** `_verify_adult_dob()` (`backend/app/routes/voter_reg.py:73-84`) checks `age >= 18` transiently and persists only `is_adult = True` and `age_verified_at`. Both UI and docs disclose that DOB is self-declared.
- **Aadhaar Minimization:** Normalized 12-digit Aadhaar is stored as an `HMAC-SHA256` blind index (`AADHAAR_PEPPER`) and `aadhaar_last4` (`aadhaar_service.py`); AES-256-GCM ciphertext is stored only when `STORE_AADHAAR_ENCRYPTED=true`.
- **Explicit Consent Gate:** Step 2 of `RegisterPage.tsx` requires an unchecked consent checkbox before the camera can start or registration can proceed; `consent_version`, `consent_at`, and SHA-256 `consent_hash` are stored on `voters`.

## 2. Retention & Deletion / Withdrawal
- **Transient Challenges:** `face_challenges` (90s TTL), `otp_challenges` (180s–300s TTL), and `admin_nonces` expire automatically, though no automated background purge cron is implemented.
- **Voter Deletion:** `DELETE /api/election/admin/voters/{voter_id}` (`backend/app/routes/election.py:270-289`, admin-only) deletes the `Voter` row and cascade-deletes `encrypted_embeddings` (`ON DELETE CASCADE`). Self-service voter withdrawal is **not implemented** (`PLANNED BUT NOT BUILT`).
- **On-Chain Immutability:** `voterCommitment`, `nullifierHash`, `ciphertextHash`, and `ResultPublished` on-chain are immutable and contain no names, Aadhaar, emails, or biometrics.

## 3. DPDP Act (2023) Design-Intent Mapping

| DPDP Principle | VoteVault Implementation (Design Intent) |
| :--- | :--- |
| **Notice & Consent (Sec. 5–6)** | Plain-language privacy notice + unchecked consent checkbox gating camera (`RegisterPage.tsx`), persisted `consent_version`/`consent_hash`. |
| **Data Minimization (Sec. 4, 8)** | Only `is_adult`, encrypted embeddings, blind-indexed Aadhaar, and `voter_id`+`full_name` in Admin table (`GET /api/election/admin/voters`). |
| **Right to Erasure (Sec. 12)** | Admin `DELETE /api/election/admin/voters/{voter_id}` cascades to `encrypted_embeddings`; self-service deletion not yet built. |
| **Security Safeguards (Sec. 8(5))** | Argon2id + peppers, AES-256-GCM, HMAC blind index, rate limiting, lockouts, hash-chained audit logs. |
