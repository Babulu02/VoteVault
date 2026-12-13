# 14. Comparison with Base Paper (`base_paper.pdf` / `docs/base_paper_summary.md`)

| Capability | Base Paper (SSVEVS, IEEE Access 2025) | VoteVault as Built Now | Status |
| :--- | :--- | :--- | :--- |
| **Hardware & Capture** | Raspberry Pi 4 + FPM10A fingerprint sensor + RFID reader + Pi Camera | Software-only web app (standard webcam + browser; no Pi/RFID/fingerprint hardware) | **IMPLEMENTED AND TESTED** (Software replacement) |
| **Biometric Modality** | Multimodal (Fingerprint Gabor + Face/Iris Hough/Gabor + DCNN) | Multi-pose Face (`center/left/right`) via MediaPipe `FaceLandmarker` + InsightFace ArcFace 512-D | **IMPLEMENTED AND TESTED** |
| **Liveness / Anti-Spoofing** | Static capture (no active pose challenge) | Active randomized 3-pose challenge + oval gating; optional `SilentFaceAntiSpoofDetector` (`false` by default) | **PARTIAL** (Active tested; passive off by default) |
| **2FA & Fallback** | Hard lockout after 3 biometric failures | OTP auth + stricter OTP-only fallback (3m TTL, 2 attempts, both channels) after 3 face failures | **IMPLEMENTED AND TESTED** |
| **Identity & Eligibility** | RFID tag + biodata | Verhoeff-validated Aadhaar (blind index + last4), >=18 self-declared DOB check, consent gate, random `ABC123` Voter ID | **IMPLEMENTED AND TESTED** |
| **Ballot Encryption & Tally** | Paillier HE; EA decrypts total sum | Browser-side Paillier encryption (`paillier.ts`); server homomorphic sum & total-only decrypt (`paillier_service.py`) | **IMPLEMENTED AND TESTED** |
| **Split-Key Tally** | Single EA private key | 2-of-2 split-key helper tested (`test_paillier_and_voting.py`), live scheduler uses single `private_key.json` | **PARTIAL** |
| **Blockchain & Contract** | Ethereum Sepolia (`web3.js`/MetaMask), single-tx voting | Hardhat local (`31337`), `EVoting.sol` (`0.8.24`) with on-chain timer, wallet-bound EIP-712 vouchers, `publishResult` | **IMPLEMENTED AND TESTED** |
| **Voter Assistance & i18n** | English only, no chatbot | `en`, `te`, `hi` UI + OTP templates; grounded ChromaDB RAG chatbot (`POST /chat`) with guardrails | **IMPLEMENTED AND TESTED** |
| **Approver & Audit Chain** | Single EA role | 3 roles (Voter, Admin, Approver), pending-approval workflow, SHA-256 hash-chained `audit_logs` + integrity check | **IMPLEMENTED AND TESTED** |
