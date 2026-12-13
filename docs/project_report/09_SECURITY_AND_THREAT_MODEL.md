# 09. Security & Threat Model

## 1. STRIDE Threat Summary (Traceable to Code)

| Category | Asset / Target | Threat | Implemented Mitigation & File Ref | Residual Risk |
| :--- | :--- | :--- | :--- | :--- |
| **Spoofing (S)** | Face Login | Photo / replay spoofing | Randomized 3-pose challenge, 90s single-use nonce (`service.py`), >3-attempt lockout (`face_auth.py`), optional `SilentFaceAntiSpoofDetector` (`liveness.py`) | Passive liveness is `false` by default; virtual camera injection not blocked |
| **Spoofing (S)** | OTP & PIN Auth | Brute force / guessing | Salted PBKDF2 OTP, 3-attempt max, 5m TTL, sliding-window rate limits (`otp_service.py`); Argon2id PIN + 3-attempt lockout (`pin_service.py`, `vote_auth.py`) | SMS/Email channel compromise; SIM swap |
| **Tampering (T)** | Audit Logs | Log history alteration | SHA-256 hash chain (`prev_hash`, `row_hash`) in `audit_service.py` + `GET /api/audit/verify` | DB admin with direct write access could truncate/recompute entire table |
| **Tampering (T)** | Vote Authorization | Forged / cross-contract voucher | EIP-712 `VoteVoucher` bound to `chainId`, `verifyingContract`, `wallet`, `ciphertextHash`, `nonce`, `expiry` (`pin_service.py`, `EVoting.sol`) | Compromise of `AUTHORITY_SIGNER_KEY` on backend allows forging vouchers |
| **Tampering (T)** | Off-Chain Ballots | Ciphertext swap before tally | `ciphertextHash` stored on-chain (`EVoting.sol:castVote`) | Off-chain tally does not re-verify `ciphertext_hash` or ZKP range (`ATK-TAMPER-CIPHERTEXT` failed) |
| **Repudiation (R)** | Vote Casting | Voter denies or double-votes | `VoteCast` event + `receiptCode` on-chain (`EVoting.sol`); `hasVoted` + `usedNonces` | — |
| **Info Disclosure (I)** | Aadhaar / Biometrics | DB leak exposes PII/faces | HMAC blind index + AES-256-GCM embeddings (`vault.py`, `aadhaar_service.py`); DOB not stored | Keys live in `.env` on same backend host |
| **Elevation of Privilege (E)** | Admin / Approver | Unauthorized admin actions | Pending-approval gate, 5-failure lockout, `require_role()` (`auth_roles.py`), `onlyEA` (`EVoting.sol`) | Legacy routes `/api/election/create`, `/positions`, `/state`, `/admin/overview` lack `require_role("admin")` (see `KNOWN_ISSUES.md`) |

## 2. Trust Assumptions & Linkability
- **Single-Server Key Custody:** The FastAPI backend holds the Paillier private key (`private_key.json`), `AUTHORITY_SIGNER_KEY`, `BIOMETRIC_ENC_KEY`, and `AADHAAR_ENC_KEY`. A compromised backend could decrypt off-chain ballots or sign unauthorized vouchers.
- **MetaMask Mode Linkability:** In `VOTE_SUBMISSION=metamask`, the voter's Ethereum wallet address is visible on the `castVote` transaction on-chain (and sent to `/vote/authorize` to bind the voucher), creating a public link between wallet address and `nullifierHash` (though not the plaintext vote choice).
- **Relayer Mode Trust:** In `VOTE_SUBMISSION=relayer`, the backend relayer submits `castVote` on behalf of the voter, requiring trust in the relayer not to censor ballots.

## 3. What This System Does NOT Protect Against
- **Remote-Voting Coercion / Vote Buying:** Voters authenticating remotely can be observed or coerced while casting their ballot.
- **Virtual Camera / Deepfake Injection:** Browser `getUserMedia` frames can be spoofed by virtual camera drivers or real-time face-swap pipelines; `PASSIVE_LIVENESS_ENABLED` defaults to `false`.
- **Self-Declared Date of Birth:** Age (`>= 18`) is computed from user-entered DOB without government/UIDAI API verification (`voter_reg.py`).
- **Compromised Server / `.env` Host:** Full-server compromise exposes Paillier decryption, authority signing, and AES keys.

## 4. Automated Attack Simulation Suite (`evaluation/attacks/`)
- `evaluation/attacks/run_all.py` runs 15 automated attacks (`attack_face_replay.py`, `attack_spoof_samples.py`, `attack_otp.py`, `attack_double_vote.py`, `attack_tampered_ciphertext.py`, `attack_unauthorized_admin.py`, `attack_chatbot_injection.py`) and writes `evaluation/results/attack_results.md` & `.json`.
- **Recorded Result (`attack_results.md`):** **14/15 Blocked (`PASS`)**, **1/15 Succeeded (`FAIL`: `ATK-TAMPER-CIPHERTEXT`)**. *(Note: `contracts/scripts/attack_checks.js` is outdated against the Phase 3 `EVoting.sol` ABI.)*
