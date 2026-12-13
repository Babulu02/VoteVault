# VoteVault — Threat Model (`docs/THREAT_MODEL.md`)

This document models security threats against the software-only verifiable e-voting prototype using **STRIDE** (**S**poofing, **T**ampering, **R**epudiation, **I**nformation Disclosure, **D**enial of Service, **E**levation of Privilege).

---

## 1. Protected Assets
1. **Voter Biometric Templates & Raw Frames:** 512-D ArcFace embeddings (off-chain) and transient webcam frames.
2. **Authentication Tokens:** Randomized face challenge nonces and 6-digit OTPs.
3. **Ballot Secrecy & Integrity:** Paillier-encrypted one-hot vote vectors, ciphertext hashes, and hash-chained on-chain records.
4. **Election Lifecycle & Tally Integrity:** `EVoting.sol` state transitions, `tallyHash`, and EA Paillier private key (`private_key.json`).
5. **RAG Knowledge Base & Isolation:** `/chatbot/knowledge/*.md` and strict separation from voter/ballot/blockchain stores.

---

## 2. STRIDE Threat Analysis Table

| STRIDE Category | Asset Targeted | Threat Scenario | Implemented Mitigation | Residual Risk |
| :--- | :--- | :--- | :--- | :--- |
| **Spoofing (S)** | Face Auth / Voter Identity | Attacker replays a previously captured valid face challenge response or uses a static printed photo / screen replay. | Server issues a fresh **randomized pose sequence** (`left`/`center`/`right`) with a single-use **nonce** and 90s TTL; MediaPipe + `solvePnP` checks head yaw order; replayed/expired nonces are rejected. | A sophisticated real-time 3D deepfake or live video puppetry attack matching all 3 poses in real time could still bypass passive yaw checks without depth/IR hardware. |
| **Spoofing (S)** | OTP Auth | Attacker guesses 6-digit OTP via brute force. | CSPRNG generation (`secrets.randbelow`), 5-min TTL (3-min in fallback), max 3 attempts (2 in fallback), and invalidation of all active channel OTPs on lockout. | If an attacker compromises both the voter's email and mobile SIM simultaneously, they can receive the OTPs. |
| **Tampering (T)** | Encrypted Ballots / Tally | Attacker modifies a Paillier ciphertext off-chain or submits a tampered ciphertext hash not matching the ballot. | `ciphertextHash` (SHA-256 of canonical ciphertext vector) is anchored on-chain in `EVoting.sol` and chained into `lastRecordHash`; `publishTally` commits `tallyHash`. | If the backend database is compromised before on-chain confirmation, or if `castVote` is called directly on-chain with a non-Paillier `ciphertextHash` without off-chain verification, tallying must validate hashes before summing. |
| **Tampering (T)** | Off-Chain Biometric DB | Attacker alters stored face embeddings in SQLite/PostgreSQL. | Embeddings are encrypted with **AES-256-GCM** (`BIOMETRIC_ENC_KEY` in `.env`); any bit-flip fails GCM authentication tag verification (`InvalidTag`). | Compromise of `.env` (`BIOMETRIC_ENC_KEY`) alongside the DB allows re-encryption of templates. |
| **Repudiation (R)** | Auth & Voting Actions | Voter denies attempting authentication, triggering OTP fallback, or casting a ballot. | Every enrollment, challenge, verification, OTP request/verify, fallback trigger (`FALLBACK_TRIGGERED`, `FALLBACK_OTP_USED`), and ballot action is logged in `audit_logs` with UTC timestamp; `VoteCast` emits an immutable on-chain `receiptCode`. | Local SQLite `audit_logs` could be truncated by a malicious host OS admin (mitigated in production by append-only/WORM remote syslog). |
| **Information Disclosure (I)** | Biometrics & Vote Choices | Raw face images, embeddings, PII, or individual vote choices leak via blockchain or chatbot. | Zero raw images saved (`BIOMETRIC_DEBUG_SAVE_IMAGES=false`); zero biometrics/PII on-chain (`voterCommitment` hash only); Paillier HE sums ballots before decrypting totals; RAG chatbot has no DB/blockchain imports and enforces guardrails. | In single-key EA mode, a compromised EA holding `private_key.json` could decrypt individual off-chain ciphertexts (mitigated by the 2-of-2 split-key stretch goal in `docs/SECURITY.md`). |
| **Denial of Service (D)** | OTP & Auth Endpoints | Attacker floods `/api/auth/otp/request` or locks out legitimate voters. | Per-user and per-IP sliding-window rate limiting (`429 Too Many Requests`); 3-failure face lockout triggers audited OTP fallback rather than permanent disenfranchisement. | Distributed botnet from many IPs could trigger per-user rate limits for targeted Voter IDs. |
| **Elevation of Privilege (E)** | Smart Contract & Chatbot | Non-EA address calls `openVoting`/`publishTally`, or attacker uses prompt injection to make the chatbot leak secrets/recommend candidates. | `EVoting.sol` enforces `onlyEA` modifier on all admin functions; `chatbot/guardrails.py` blocks injection patterns, candidate advice, and private-data queries, and sanitizes retrieved chunks. | Novel obfuscated prompt-injection phrasings not matching regex/similarity rules could attempt to bypass filters if an external generative LLM is enabled without strict output filtering. |
