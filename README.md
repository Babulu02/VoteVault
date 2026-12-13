# VoteVault

**Multi-Pose Face Liveness • Dual-Channel OTP • Homomorphic Tally**

A software-only, privacy-preserving electronic voting prototype extending Ajao et al. (*IEEE Access*, 2025) with:
- **Randomized Multi-Pose Face Verification** (MediaPipe landmarks + InsightFace/ArcFace embeddings encrypted off-chain; no fingerprint or RFID hardware).
- **Dual-Channel OTP (Email + SMS)** with **logged OTP fallback** if face verification fails.
- **Paillier Homomorphic Encryption (`phe`)** for encrypted ballots and homomorphic tallying.
- **Ethereum + Solidity Smart Contracts** running on a **local Hardhat development chain** (`Chain ID 31337`, MetaMask-compatible).
- **Grounded Multilingual RAG Chatbot** (`ChromaDB` + multilingual `sentence-transformers`) strictly scoped to project FAQ/website content, with zero access to voter/ballot/blockchain records.
- **Multilingual UI & Chatbot** (English, Telugu, Hindi + configurable language list).
- **Reproducible Biometric Metrics & Threat-Model Attack Suite** (`evaluation/`).

> **Note on Blockchain:** The smart contracts run on a local Hardhat development chain for reproducible prototyping and MetaMask testing. No PoS/DPoS consensus claims are made for this local dev chain.

---

## Repository Structure

```text
├── frontend/      # React + Vite + TypeScript + i18next + ethers.js
├── backend/       # FastAPI server, Paillier crypto, MediaPipe/ArcFace biometrics, OTP
├── contracts/     # Hardhat + Solidity smart contracts
├── chatbot/       # Grounded multilingual RAG knowledge base & ingestion/query module
├── evaluation/    # Reproducible ROC/EER/FAR/FRR & simulated attack scripts
├── docs/          # Base paper summary, PLAN.md, threat model, FAQ content
└── scripts/       # Startup and utility scripts
```

---

## Prerequisites

- **Node.js** `>= 20` (tested on `v24.20.0`) and **npm**
- **Python** `>= 3.11` (tested on `3.11.9`)

---

## Setup

1. **Configure Environment Variables:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Edit `.env` if needed (defaults work for local development with mocked Email/SMS OTP).

2. **Install Contracts Dependencies:**
   ```powershell
   cd contracts
   npm install
   cd ..
   ```

3. **Install Backend Dependencies:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r backend\requirements.txt
   ```

4. **Install Frontend Dependencies:**
   ```powershell
   cd frontend
   npm install
   cd ..
   ```

---

## Running All Services

### Option A: PowerShell Startup Script (Windows)
Starts the Hardhat local node (`:8545`), FastAPI backend (`:8000`), and Vite frontend (`:5173`) in separate windows:
```powershell
.\scripts\start_all.ps1
```

### Option B: Individual Terminals (or `Makefile`)
- **Hardhat Node:** `make node` (or `cd contracts && npx hardhat node`)
- **Backend API:** `make backend` (or `uvicorn app.main:app --app-dir backend --reload --port 8000`)
- **Frontend UI:** `make frontend` (or `cd frontend && npm run dev`)

### Health Check
Once the backend is running:
```powershell
curl http://127.0.0.1:8000/health
```
Expected response: `{"status":"ok","service":"evoting-backend"}`

---

## Documentation
- [Base Paper Summary](docs/base_paper_summary.md)
- [Implementation Plan & Feature Comparison](docs/PLAN.md)
- [Changelog](CHANGELOG.md)
