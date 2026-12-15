# 02. System Architecture

## 1. High-Level System Architecture

```mermaid
flowchart LR
  User["Browser (React + Vite + MetaMask)"] -->|"HTTPS / REST JSON + httpOnly JWT"| API["FastAPI Backend (app/main.py)"]
  User -->|"JSON-RPC castVote / verifyReceipt"| Chain["EVM Chain (Hardhat 31337 / Sepolia 11155111, EVoting.sol)"]
  API -->|"SQLAlchemy + Alembic"| DB["PostgreSQL / SQLite (voters, admins, elections, audit_logs)"]
  API -->|"APScheduler + eth_account"| Chain
  API -->|"SMTP (Brevo) / Twilio / DevConsole"| Providers["Email & SMS Providers (providers.py)"]
  API -->|"POST /chat"| RAG["RAG Chatbot (ChromaDB + MiniLM)"]
```

## 2. Core Data-Flow Diagrams

### A. Voter Registration & Login
```mermaid
sequenceDiagram
  participant V as Voter Browser
  participant API as FastAPI
  participant DB as Database
  V->>API: POST /api/voter/register/otp (email or sms)
  API->>DB: Store hashed OTPChallenge (5m TTL)
  V->>API: POST /api/voter/register/verify-otp
  API-->>V: Short-lived verification_token (30m)
  Note over V: Step 2 Consent + Step 3 3-Pose Face + Step 4 4-Digit PIN
  V->>API: POST /api/voter/register (verification_token, frames, PIN, Aadhaar, DOB)
  API->>DB: Store is_adult, blind_index, last4, Argon2id PIN, AES-GCM embeddings, ABC123 Voter ID
  Note over V,API: Login Flow
  V->>API: POST /api/face/challenge -> POST /api/face/verify
  V->>API: POST /api/auth/otp/request -> POST /api/auth/otp/verify
  API-->>V: httpOnly vv_session JWT + access_token
```

### B. Voting, Tally, and Result Publishing
```mermaid
sequenceDiagram
  participant V as Voter Browser
  participant API as FastAPI
  participant MM as MetaMask
  participant SC as EVoting.sol
  V->>API: GET /api/election/public-key
  Note over V: Encrypt one-hot ballot with Paillier pk in browser
  V->>API: POST /vote/authorize (PIN + wallet + ciphertext_hash)
  API-->>V: EIP-712 Voucher + Signature + contractAddress
  V->>MM: preflightContractCheck() -> castVote(ctHash, ptr, voucher, sig)
  MM->>SC: Submit tx -> VoteCast event + receiptCode
  Note over API,SC: After end_time (APScheduler) or Close Early
  API->>API: Homomorphic sum + decrypt totals -> plurality/majority/TIE
  API->>SC: authoritySigner calls publishResult(electionId, tallyHash, winnerId, isTie)
```

## 3. On-Chain vs Off-Chain Storage & Key Custody

| Artifact | Stored On-Chain (`EVoting.sol`) | Stored Off-Chain (DB / Filesystem) |
| :--- | :--- | :--- |
| Voter Identity | `keccak256` `voterCommitment` (`bytes32`) | `voters` (`voter_id`, `full_name`, `aadhaar_blind_index`, `aadhaar_last4`, optional `aadhaar_ciphertext`, `pin_hash`) |
| Face Biometrics | **Nothing** | `encrypted_embeddings` (AES-256-GCM 512-D vectors; raw frames discarded) |
| Ballots | `ciphertextHash`, `nullifierHash`, `offchainPointer`, `receiptCode` | `encrypted_ballots` (Paillier ciphertext vector JSON, `tx_hash`, `receipt_code`) |
| Tally & Results | `tallyHash`, `winnerId`, `isTie`, `resultPublished` | `elections` & `positions` (`tally_counts_json`, `winner_name`, `is_majority`, `tie_break_*`) |

### Key Custody (`backend/app/config.py`)
- **Paillier Private Key (`p, q`):** Held on backend filesystem (`backend/data/paillier_keys/private_key.json`, `paillier_service.py`).
- **Authority Signer Key (`AUTHORITY_SIGNER_KEY`):** Held by backend `.env` to sign EIP-712 vote vouchers (`pin_service.py`) and call `publishResult` (`tally_scheduler.py`).
- **Biometric & Aadhaar Encryption Keys (`BIOMETRIC_ENC_KEY`, `AADHAAR_ENC_KEY`):** 32-byte AES-256-GCM keys in backend `.env`.
- **Peppers & Session Secret (`PIN_PEPPER`, `PASSWORD_PEPPER`, `AADHAAR_PEPPER`, `SESSION_SECRET`):** Server-side `.env` only; never sent to frontend.
- **EA Wallet (`EA_WALLET_ADDRESS` / Hardhat #0 in dev, fresh wallet on Sepolia):** Used by Admin in MetaMask for `createElection`, `addPosition`, `addCandidate`, `registerVotersBatch`, `openVoting`, `closeVoting`.

### Public Visibility Note (Sepolia / Public EVM)
When deployed to Sepolia (`11155111`), **wallet addresses, `voterCommitment`, `nullifierHash`, `ciphertextHash`, `offchainPointer`, `receiptCode`, and `tallyHash` are publicly visible on Etherscan**. Raw ballots (Paillier ciphertexts), face embeddings, Aadhaar, names, OTPs, and PINs stay off-chain.
