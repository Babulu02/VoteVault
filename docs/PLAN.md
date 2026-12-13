# VoteVault — Project Implementation Plan

## 1. Proposed Tech Stack & Flagged Recommendations

| Layer | Proposed Choice | Status / Flagged Change & Rationale |
| :--- | :--- | :--- |
| **Frontend** | React + Vite + TypeScript + `i18next` + `ethers.js` v6 | **Keep.** Clean, fast, MetaMask-compatible, and `i18next` handles `en`, `te`, `hi`, and any configurable language list cleanly. |
| **Backend** | FastAPI (Python 3.11) + Uvicorn | **Keep.** Ideal for uniting PyTorch/ONNX, MediaPipe, `phe`, and ChromaDB in one typed REST API. |
| **Database** | SQLite (Postgres-ready) | **Keep, via SQLAlchemy 2.0.** Using SQLAlchemy ORM + `DATABASE_URL` in `.env` (defaulting to `sqlite:///./data/evoting.db`) makes switching to PostgreSQL a one-line `.env` change without rewriting queries. |
| **Blockchain** | Hardhat + Solidity (`^0.8.24`) | **Keep.** Run on a local Hardhat development node (Chain ID `31337`), MetaMask-compatible. Never claim PoS/DPoS consensus; document accurately as a local dev chain. |
| **Liveness & Pose** | MediaPipe Face Landmarker / Face Mesh | **Keep.** Reliable 3D facial landmarks for yaw/pitch head-pose estimation (`turn_left`, `center`, `turn_right`) in randomized order. |
| **Face Embeddings** | InsightFace (ArcFace) **or** `face_recognition` | **Flagged Recommendation: Use InsightFace (ArcFace via `onnxruntime`), NOT `face_recognition`.** On Windows + Python 3.11, `face_recognition` requires compiling `dlib` from C++ source (often failing without MSVC Build Tools). `insightface` + `onnxruntime` installs via prebuilt wheels, is faster, and ArcFace is stronger for academic benchmarks (ROC/EER). |
| **Homomorphic Encryption** | `python-paillier` (`phe`) | **Keep + Flagged Enhancement:** Use `phe` on the backend for key generation, homomorphic tallying, and EA decryption, AND optionally use `paillier-bigint` in the browser (using the EA's public key `(n, g)`) so plaintext vote choices never leave the voter's browser. |
| **RAG Chatbot** | ChromaDB + multilingual `sentence-transformers` | **Keep + Flagged Note:** `paraphrase-multilingual-MiniLM-L12-v2` supports English, Telugu, and Hindi natively in a single embedding space. Note that `sentence-transformers` pulls PyTorch (~2 GB). Pair with deterministic multilingual FAQ templates + optional LLM API in `.env` so answers work 100% offline without external API keys. |
| **Security & Auth** | Fernet / AES-GCM + Dual-Channel OTP | Encrypt face embeddings at rest off-chain (`BIOMETRIC_ENC_KEY` in `.env`). Dual-channel OTP (SMTP email + Twilio-compatible SMS, with local dev mock logger when creds are absent) + logged OTP fallback on face failure. |

---

## 2. Folder Structure

```text
c:\Shareef\
├── base_paper.pdf
├── .env.example
├── .gitignore
├── README.md
├── CHANGELOG.md
├── docs/
│   ├── base_paper_summary.md        # Summary of IEEE Access 2025 base paper
│   ├── PLAN.md                      # This implementation plan
│   ├── threat_model.md              # STRIDE / attack surface & mitigations
│   └── faq_content/                 # Grounded knowledge base for RAG chatbot
│       ├── faq_en.md
│       ├── faq_te.md
│       └── faq_hi.md
├── contracts/                       # Hardhat + Solidity workspace
│   ├── package.json
│   ├── hardhat.config.js
│   ├── contracts/
│   │   └── EVoting.sol
│   ├── scripts/
│   │   └── deploy.js
│   └── test/
│       └── EVoting.test.js
├── backend/                         # FastAPI + Biometrics + Crypto + RAG
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py                # Loads .env settings
│   │   ├── db.py                    # SQLAlchemy 2.0 (SQLite / Postgres-ready)
│   │   ├── models.py                # Voter, EncryptedEmbedding, OTPLog, AuditLog
│   │   ├── crypto/
│   │   │   ├── paillier_service.py  # phe keygen, encrypt, homomorphic add, decrypt
│   │   │   └── vault.py             # AES-GCM/Fernet encryption for face embeddings
│   │   ├── biometrics/
│   │   │   ├── pose_challenge.py    # Randomized pose sequence + MediaPipe yaw/pitch
│   │   │   └── face_embedder.py     # InsightFace/ArcFace embedding & cosine matching
│   │   ├── auth/
│   │   │   ├── otp_service.py       # Dual-channel Email + SMS OTP + dev mock
│   │   │   └── fallback_logger.py   # Explicit audit logging for OTP fallback
│   │   ├── rag/
│   │   │   ├── ingest.py            # Indexes docs/faq_content into ChromaDB
│   │   │   ├── guardrails.py        # Refuses candidate/how-to-vote/private queries
│   │   │   └── chatbot.py           # Multilingual grounded QA
│   │   └── routes/
│   │       ├── voters.py
│   │       ├── auth.py
│   │       ├── election.py
│   │       └── chatbot.py
│   └── tests/
│       ├── test_paillier.py
│       ├── test_biometrics.py
│       ├── test_otp_fallback.py
│       ├── test_rag_guardrails.py
│       └── test_api_flow.py
├── frontend/                        # React + Vite + TypeScript + i18next
│   ├── package.json
│   ├── index.html
│   └── src/
│       ├── i18n/
│       │   ├── config.ts            # Configurable language list (en, te, hi, ...)
│       │   ├── en.json
│       │   ├── te.json
│       │   └── hi.json
│       ├── services/
│       │   ├── api.ts
│       │   └── web3.ts              # MetaMask + ethers.js v6 contract calls
│       ├── components/
│       │   ├── LanguageSwitcher.tsx
│       │   ├── FaceChallenge.tsx    # Webcam + randomized pose instructions
│       │   ├── OtpVerification.tsx  # Email + SMS OTP & fallback trigger
│       │   ├── BallotCast.tsx       # Encrypted vote submission via MetaMask
│       │   ├── AdminTally.tsx       # EA lifecycle + homomorphic tally view
│       │   └── RagChatbot.tsx       # Grounded multilingual FAQ widget
│       └── App.tsx
└── scripts/                         # Reproducible paper evaluation scripts
    ├── evaluate_biometrics.py       # Computes ROC, AUC, EER, FAR, FRR + plots
    └── simulate_attacks.py          # Runs threat-model attack simulations & report
```

---

## 3. Module List

1. **`contracts/EVoting.sol`**: Manages election states (`Registration`, `Voting`, `Ended`, `Tallied`), candidate registry, voter eligibility registration (wallet address only—no biometrics), encrypted ballot submission (`castBallot`), double-vote prevention (`hasVoted`), and final tally publication.
2. **`backend/app/crypto/paillier_service.py`**: Wraps `phe` for EA keypair generation, vote vector encryption, homomorphic ciphertext aggregation, and final tally decryption.
3. **`backend/app/crypto/vault.py`**: Encrypts/decrypts biometric embeddings at rest using keys from `.env` (never plaintext, never on-chain).
4. **`backend/app/biometrics/pose_challenge.py`**: Generates randomized multi-pose challenges (e.g., `["turn_left", "center", "turn_right"]` shuffled per session with nonce/TTL) and validates head yaw/pitch via MediaPipe landmarks.
5. **`backend/app/biometrics/face_embedder.py`**: Extracts normalized 512-D ArcFace embeddings and computes cosine similarity against off-chain encrypted templates.
6. **`backend/app/auth/otp_service.py` & `fallback_logger.py`**: Sends and verifies dual-channel OTPs (Email + SMS) and logs explicit `FALLBACK_OTP_USED` audit events when face verification fails.
7. **`backend/app/rag/`**: ChromaDB + `paraphrase-multilingual-MiniLM-L12-v2` indexer and QA service strictly scoped to `docs/faq_content/`, with policy guardrails blocking candidate/voting-advice/data-access queries.
8. **`frontend/`**: Multilingual React UI (`en`, `te`, `hi`, configurable) with MetaMask integration, webcam pose challenge, OTP/fallback flow, EA dashboard, and FAQ chatbot.
9. **`scripts/evaluate_biometrics.py` & `scripts/simulate_attacks.py`**: Reproducible scripts generating ROC/AUC/EER/FAR/FRR metrics and simulated attack pass/block results.

---

## 4. Milestones

- **Milestone 1 — Project Scaffold & Smart Contracts:** Initialize `.env.example`, `.gitignore`, `CHANGELOG.md`, Hardhat project, `EVoting.sol`, deployment script, and Hardhat unit tests.
- **Milestone 2 — Cryptography & Off-Chain Database:** Implement SQLAlchemy models (`SQLite`, Postgres-ready), `vault.py`, `paillier_service.py`, and unit tests.
- **Milestone 3 — Biometrics, Randomized Pose Liveness & Dual OTP:** Implement MediaPipe pose challenge, ArcFace embedder, Email/SMS OTP + logged fallback, and biometric/auth unit tests.
- **Milestone 4 — Grounded Multilingual RAG Chatbot:** Author `docs/faq_content/` (`en`, `te`, `hi`), build ChromaDB ingestion + guardrails + QA endpoint, and test refusal/grounding rules.
- **Milestone 5 — Multilingual Frontend & MetaMask Integration:** Build React + Vite + `i18next` UI connecting webcam liveness, OTP/fallback, Paillier ballot submission via MetaMask, EA tally, and chatbot.
- **Milestone 6 — Evaluation Scripts, Threat Model & Documentation:** Write `docs/threat_model.md`, `scripts/evaluate_biometrics.py`, `scripts/simulate_attacks.py`, `README.md` with full run steps, and verify all tests pass.

---

## 5. Feature Comparison: Base Paper vs. Proposed System

| Feature / Dimension | Base Paper (Ajao et al., *IEEE Access* 2025) | Our Proposed System |
| :--- | :--- | :--- |
| **Deployment Model** | Hardware polling unit (Raspberry Pi 4, Pi Camera, FPM10A fingerprint sensor, RFID reader) | **Software-only web application** (standard webcam + browser + MetaMask; zero specialized hardware) |
| **Primary Biometric** | Static facial + optical fingerprint + RFID tag | **Multi-pose face verification** with **randomized liveness challenge** (shuffled `left`/`center`/`right` poses) |
| **Biometric Storage** | Templates stored on Raspberry Pi SD card (`.mat` files) | **Encrypted 512-D embeddings stored off-chain** (AES-GCM/Fernet); **never** raw images or on-chain |
| **2FA & Fallback** | Email receipt/PIN; hard lockout after 3 biometric mismatches | **Dual-channel OTP (Email + Mobile SMS)** + **logged OTP fallback** if face verification fails |
| **Blockchain Network** | Ethereum Sepolia Testnet (paper inconsistently claims PoS/DPoS & SQL mining) | **Local Hardhat Ethereum dev node** (`Chain ID 31337`), MetaMask-compatible, accurately documented |
| **Ballot Privacy** | Paillier Homomorphic Encryption (PHE) | **Paillier Homomorphic Encryption (`phe`)** for per-candidate encrypted ballots and homomorphic tallying |
| **Voter Assistance** | None | **Grounded Multilingual RAG Chatbot** (ChromaDB + `sentence-transformers`), strictly limited to project FAQ/website content |
| **Accessibility / i18n** | English-only GUI | **Multilingual UI & Chatbot** (English, Telugu, Hindi + configurable language list via `i18next`) |
| **Biometric Evaluation** | Single-point trial metrics (FAR/FRR = 0.00%, TAR = 100%) | **Full reproducible evaluation scripts** computing **ROC curve, AUC, EER, FAR, FRR** |
| **Security Validation** | Informal discussion | **Formal threat model (`docs/threat_model.md`) + automated simulated attack suite** |
