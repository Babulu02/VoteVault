# VoteVault — Conference Paper Assets (`docs/PAPER_ASSETS.md`)

> All figures, parameters, and metrics below are derived directly from the implemented prototype and reproducible evaluation scripts in `/evaluation`.

---

## 1. System Architecture Diagram

```mermaid
flowchart TB
    subgraph Client["Voter & EA Browser Client (React + Vite + i18next)"]
        UI["Multilingual UI (en, te, hi)"]
        Cam["Webcam Capture (Center, Left, Right)"]
        MM["MetaMask Wallet (ethers.js v6)"]
        ChatUI["FAQ Support Chat Widget"]
    end

    subgraph Backend["FastAPI Backend (Off-Chain Services)"]
        FaceSvc["Face Auth Service (MediaPipe + ArcFace)"]
        Vault["AES-256-GCM Vault (BIOMETRIC_ENC_KEY)"]
        OTPSvc["Dual-Channel OTP (CSPRNG + PBKDF2)"]
        Paillier["Paillier HE Service (python-paillier)"]
        DB[("SQLite / Postgres-Ready DB")]
    end

    subgraph Chatbot["Isolated RAG Support Module (/chatbot)"]
        Guard["Prompt-Injection & Policy Guardrails"]
        Chroma[("ChromaDB (paraphrase-multilingual-MiniLM-L12-v2)")]
        KB["42 Public FAQs (/chatbot/knowledge/*.md)"]
    end

    subgraph Chain["Local Hardhat Dev Chain (Chain ID 31337)"]
        SC["EVoting.sol (Commitments, Nullifiers, Hash-Chained Receipts, Tally)"]
    end

    UI --> Cam --> FaceSvc
    FaceSvc --> Vault --> DB
    FaceSvc --> OTPSvc --> DB
    UI --> Paillier --> DB
    MM --> SC
    ChatUI --> Guard --> Chroma --> KB
```

---

## 2. Authentication Sequence Diagrams

### A. Normal Flow: Randomized Multi-Pose Face Liveness + Dual-Channel OTP

```mermaid
sequenceDiagram
    actor Voter
    participant FE as Frontend (React + Webcam)
    participant API as FastAPI Backend
    participant DB as Off-Chain DB + AES-GCM Vault

    Voter->>FE: Request verification
    FE->>API: POST /api/face/challenge (voter_id)
    API->>DB: Store shuffled poses + 128-bit nonce (TTL 90s)
    API-->>FE: Return randomized poses e.g. [left, center, right] + nonce
    Voter->>FE: Perform poses in prompted order
    FE->>API: POST /api/face/verify (nonce, frames)
    API->>API: Check blur, brightness, single face, MediaPipe yaw order
    API->>DB: Decrypt enrolled 512-D ArcFace embeddings (AES-GCM)
    API->>API: Cosine similarity >= 0.45
    API->>DB: Mark nonce used, set face_verified=true, log AuditLog
    API-->>FE: verified=true

    FE->>API: POST /api/auth/otp/request (voter_id, language)
    API->>DB: Store salted PBKDF2 hashes (TTL 300s, max 3 attempts)
    API-->>Voter: Send 6-digit OTP via Email + SMS in preferred language
    Voter->>FE: Enter Email & SMS OTPs
    FE->>API: POST /api/auth/otp/verify
    API->>DB: Verify hashes, mark single-use consumed, set otp_verified=true
    API-->>FE: authenticated=true (face_plus_otp)
```

### B. Fallback Flow: 3 Failed Face Attempts -> Audited Stricter OTP Path

```mermaid
sequenceDiagram
    actor Voter
    actor Admin as Electoral Authority
    participant FE as Frontend
    participant API as FastAPI Backend
    participant DB as Off-Chain DB & AuditLog

    loop 3 Failed Face Attempts
        FE->>API: POST /api/face/verify (wrong pose / mismatch / expired)
        API->>DB: Increment failed_face_attempts, log FAILURE
    end
    Note over API,DB: On 3rd failure: face_locked=true, otp_fallback_triggered=true
    API->>DB: Log FALLBACK_TRIGGERED in AuditLog
    API-->>FE: face_locked=true, otp_fallback_triggered=true

    FE->>API: POST /api/auth/otp/request (fallback=true)
    API->>DB: Enforce stricter policy (both channels, TTL 180s, max 2 attempts)
    API->>DB: Log FALLBACK_OTP_REQUEST
    API-->>Voter: Send Email + SMS OTPs
    FE->>API: POST /api/auth/otp/verify
    API->>DB: Verify both OTPs, log FALLBACK_OTP_USED
    API-->>FE: authenticated=true (otp_fallback)
    Admin->>API: GET /api/auth/admin/fallback-events
    API-->>Admin: Return flagged voters & fallback audit trail
```

---

## 3. System Parameters

| Subsystem | Parameter | Configured Value | Source |
| :--- | :--- | :--- | :--- |
| **Image Quality** | `face_min_blur_var` | `45.0` (Laplacian variance) | `backend/app/config.py` |
| **Image Quality** | `face_min_brightness` / `max` | `40.0` / `220.0` (grayscale mean) | `backend/app/config.py` |
| **Pose Liveness** | `face_yaw_threshold_deg` | `12.0°` (`left <= -12°`, `right >= +12°`) | `backend/app/config.py` |
| **Pose Liveness** | `face_center_max_yaw_deg` | `10.0°` (`|yaw| <= 10°`) | `backend/app/config.py` |
| **Face Matching** | `face_match_threshold` | `0.45` (cosine similarity, 512-D ArcFace) | `backend/app/config.py` |
| **Challenge Security** | `face_challenge_ttl_seconds` | `90 s` (single-use 128-bit nonce) | `backend/app/config.py` |
| **Lockout Policy** | `face_max_failed_attempts` | `3` (triggers audited OTP fallback) | `backend/app/config.py` |
| **Biometric Storage** | `BIOMETRIC_ENC_KEY` | AES-256-GCM (32-byte key in `.env`) | `backend/app/crypto/vault.py` |
| **Raw Image Policy** | `biometric_debug_save_images` | `false` (zero raw frames retained) | `backend/app/config.py` |
| **Normal OTP** | `otp_expiry_seconds` / `max_attempts` | `300 s` / `3` attempts (PBKDF2-HMAC-SHA256) | `backend/app/config.py` |
| **Fallback OTP** | `otp_fallback_expiry_seconds` / `max_attempts` | `180 s` / `2` attempts (both channels mandatory) | `backend/app/config.py` |
| **Rate Limiting** | `otp_rate_limit_max` / `window` | `5` requests per `300 s` (per user & per IP) | `backend/app/config.py` |
| **Cryptography** | `paillier_key_bits` | `1024` (benchmarked) / `2048` (`.env.example`) | `paillier_service.py` / `.env.example` |
| **Blockchain** | Local Hardhat Dev Chain | `chainId = 31337`, Solidity `0.8.24` | `contracts/hardhat.config.js` |
| **RAG Chatbot** | `embedding_model` / `min_similarity` | `paraphrase-multilingual-MiniLM-L12-v2` / `0.28` | `chatbot/rag.py` |

---

## 4. Final Comparison vs. Base Paper (Ajao et al., *IEEE Access* 2025)

| Dimension | Base Paper (Ajao et al., 2025) | Our Extended Prototype |
| :--- | :--- | :--- |
| **Hardware Requirement** | Dedicated Raspberry Pi 4, Pi Camera, FPM10A fingerprint sensor, and RFID reader | **Software-only** web application (standard webcam, browser, MetaMask) |
| **Biometric & Liveness** | Static facial + fingerprint + RFID templates stored on SD card (`.mat`) | **Randomized multi-pose face challenge** (MediaPipe yaw + ArcFace) with **AES-256-GCM encrypted off-chain embeddings** |
| **2FA & Fallback** | Email receipt/PIN; hard lockout after 3 biometric mismatches | **Dual-channel CSPRNG OTP** (Email + SMS) + **stricter audited OTP fallback** after 3 face failures |
| **Blockchain Environment** | Ethereum Sepolia Testnet (narrative mixes PoS/DPoS and SQL mining) | **Local Hardhat Ethereum dev chain** (`31337`), MetaMask-compatible, hash-chained `castVote()` + `verifyReceipt()` |
| **Ballot Privacy** | Paillier Homomorphic Encryption | **Paillier HE (`phe`)** one-hot vectors + total-only decryption + optional 2-of-2 split-key decryption |
| **Voter Support** | None | **Isolated Multilingual RAG Chatbot** (42 FAQs, ChromaDB, prompt-injection & policy guardrails) |
| **Multilingual Support** | English-only GUI | **English, Telugu, Hindi** UI, OTP messages, and chatbot answers (drop-in JSON locales) |
| **Measured Biometric Metrics** | Single-point trial (`FAR=0.00%`, `FRR=0.00%` reported) | **LFW (`n=194`, `seed=42`):** `AUC=1.0`, `EER=0.0` (thresh `0.1673`); at `0.45`: `FAR=0.0`, `FRR=2.08%` |
| **Measured Chain Performance** | `1,424.501 TPS` reported on 10,000 txs | **Hardhat EVM:** `192.30–221.34 TPS` (`4.51–5.19 ms`/vote across `10–5,000` votes); `castVote = 224,489 gas` |
| **Security Validation** | Informal discussion | **STRIDE Threat Model** + **15 automated attack simulations** (14 blocked, 1 gap honestly reported) |

---

## 5. Limitations & Open Challenges

1. **Remote-Voting Coercion & Vote-Buying Risk:** Because voting occurs on personal devices outside a supervised polling booth, an adversary physically present beside the voter (or controlling their screen) can observe or coerce the vote choice. Software-only e-voting cannot provide receipt-freeness against physical coercion without specialized physical-booth or coercion-resistant re-voting protocols.
2. **Key Management & Single-Key EA Trust:** In the baseline configuration, the Electoral Authority holds `private_key.json` off-chain; a compromised EA could decrypt individual off-chain ciphertexts. While `PaillierService` includes a 2-of-2 split-key prototype (`EA + Independent Auditor`), production deployments require `(t, n)` threshold decryption across independent trustees and hardware security modules (HSMs).
3. **Local Development Blockchain:** All smart-contract benchmarks and tests run on a single-node **local Hardhat development chain** (`Chain ID 31337`). Throughput (`~208–221 TPS`) and latency (`~4.5–5.2 ms`) reflect local EVM execution without peer-to-peer network propagation or public validator consensus overhead.
4. **Off-Chain Ciphertext Integrity Verification Gap:** Our automated attack suite (`ATK-TAMPER-CIPHERTEXT`) demonstrated that tampering with `ciphertexts_json` in the off-chain SQLite database before tallying was not caught by `compute_homomorphic_tally()` because it did not re-verify each row's SHA-256 hash against the on-chain `ciphertextHash`. Adding pre-tally hash verification and zero-knowledge range proofs (`v in {0, 1}`) is required for full end-to-end verifiability.
5. **Passive Head-Yaw Liveness vs. Advanced Spoofing:** Randomized head-yaw challenges block static photos and non-interactive replays, but a real-time 3D deepfake or adversarial video injection pipeline could mimic head turns without depth/IR sensors.
6. **Restricted Liveness Datasets & Machine Translations:** Public liveness benchmarks (Replay-Attack, CASIA-FASD, OULU-NPU) require institutional EULAs and were not bundled. Additionally, Telugu and Hindi translations in `frontend/src/i18n/locales/` and `otp_templates.py` require native-speaker review (`docs/TRANSLATION_REVIEW.md`).
