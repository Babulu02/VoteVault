# Base Paper Architecture Summary

**Title:** Blockchain Integration With Multimodal Biometric Authentication System for Secure Smart Verifiable Electronic Voting System  
**Authors:** Lukman Adewale Ajao, Buhari Ugbede Umar, Henry Ohiani Ohize, Eustace Mananyi Dogo, Ebenezer Esenogho, and Modisane Cameron  
**Publication:** *IEEE Access*, Vol. 13, 2025, pp. 189850–189868 (DOI: `10.1109/ACCESS.2025.3618970`)

---

## 1. High-Level Overview

The paper proposes a **Secure, Smart, Verifiable Electronic Voting System (SSVEVS)** that combines:
1. **Hardware-based multimodal biometric & RFID authentication** on a Raspberry Pi 4 controller.
2. **Deep-learning image processing (DLIP / DCNN)** for facial and fingerprint template enhancement, feature extraction, and matching.
3. **Paillier Homomorphic Encryption (PHE)** for encrypting voter registration data, ballots, and computing an encrypted tally without decrypting individual votes.
4. **Ethereum Blockchain + Solidity Smart Contracts** (deployed on Ethereum Sepolia Testnet via `web3.js` / `ethers.js` and MetaMask) to record immutable, auditable ballot transactions.

---

## 2. System Architecture

### A. Hardware Layer (Polling Unit)
- **Controller:** Raspberry Pi 4 (64-bit quad-core ARM Cortex-A76/A72 SoC, 5VDC/5A buck-boost power supply, 32 GB SD flash storage).
- **Facial Capture:** Raspberry Pi Camera Module connected via CSI/MIPI (with near-infrared illumination mentioned in Algorithm 2).
- **Fingerprint Capture:** FPM10A optical fingerprint sensor (FTIR protocol) connected via UART (GPIO pins 14 & 15), storing up to 127 templates in onboard flash.
- **Voter Identification:** Wireless RFID reader + passive/active RFID tags interfaced via GPIO pins as the initial eligibility check.

### B. Biometric Processing & Authentication Pipeline
1. **Preprocessing & Enhancement:**
   - Color-to-8-bit grayscale conversion, resizing (256×288 for fingerprint), normalization, and histogram equalization.
   - Segmentation and noise removal (median filtering, binarization/inverse transform).
2. **Feature Extraction:**
   - **Fingerprint (Algorithm 1):** Gabor filter bank (`h(x, y; α, f)`) to extract ridge orientation/frequency templates.
   - **Facial / Iris (Algorithm 2):** Hough transform for circular/region localization (`(x - a)^2 + (y - b)^2 = r^2`) followed by Gabor filtering and Hamming distance (`HD score`) comparison against enrolled `.mat` templates.
   - **Classification / Matching:** Deep Convolutional Neural Network (DCNN) with convolutional layers, cross-channel normalization, max pooling, ReLU, and fully connected layers trained on enrolled templates.
3. **Authentication Flow:**
   - Login -> RFID tag detection & verification -> Multimodal biometric capture (facial + fingerprint) -> Threshold matching (max 3 attempts; mismatch locks out the voter).

### C. Cryptographic Layer (Paillier Homomorphic Encryption)
- **Key Generation:** Electoral Authority (EA) generates Paillier public key `pk = (n, g)` and private key `sk = (λ, μ)` during the pre-voting phase.
- **Encryption:** Voter biodata and cast ballots are encrypted with `pk`.
- **Homomorphic Tallying:** Encrypted ballots are aggregated homomorphically (additive property of Paillier) to produce a single encrypted sum, which the EA decrypts with `sk` at the end of the election to publish the final tally.
- **Auditability:** Voters receive an email with their encrypted ballot cipher and a unique PIN/tracking link to verify their ballot against the public ledger.

### D. Blockchain & Smart Contract Layer
- **Platform:** Ethereum (Sepolia Testnet) with Solidity smart contracts, deployed using `migrations.sol` / `migration.js`, `web3.js`, `ethers.js`, and MetaMask.
- **Roles:**
  - **Electoral Authority (EA / Admin):** Enrolls voters, manages election lifecycle (start/stop), funds voter wallets with gas tokens, triggers final tallying, and publishes results.
  - **Electorate (Voter):** Enrolls biodata + biometrics, authenticates via RFID + biometrics, casts encrypted ballot via MetaMask, and audits the ledger.
- **Consensus Claimed in Paper:** The paper inconsistently refers to Proof-of-Stake (PoS) and Delegated Proof-of-Stake (DPoS) in its narrative (while deploying on Ethereum Sepolia Testnet) and mentions SQL-based record "mining" alongside smart contract state transitions.

---

## 3. Core Features & Algorithms

### Core Features
- **Multimodal Hardware Biometrics:** Combines RFID tag identification, FPM10A optical fingerprint sensing, and Raspberry Pi Camera facial capture.
- **On-Unit Deep Learning:** Preprocessing and DCNN matching executed on a Raspberry Pi 4 (ARM Cortex-A76/A72).
- **Homomorphic Ballot Privacy:** Uses Paillier Homomorphic Encryption (PHE) so ballots remain encrypted until final tally decryption by the Electoral Authority (EA).
- **Blockchain Auditability:** Records hashed/encrypted ballot transactions on Ethereum (Sepolia Testnet) with email receipt/PIN verification.

### Algorithms Described in the Paper
1. **Algorithm 1 — Fingerprint Authentication (Gabor Filter):**
   - RGB to 8-bit grayscale -> resize (`256×288` / `258×288`) -> normalization -> histogram equalization -> segmentation (`R_xx`, `R_yy`, `R_xy`, orientation `Θ(x,y)`) -> Gabor filter bank (`h(x, y; α, f)`) -> affine feature template generation.
2. **Algorithm 2 — Facial / Iris Authentication (Hough Transform + Gabor + Hamming Distance):**
   - Near-infrared capture -> 8-bit grayscale -> segmentation -> circular Hough transform localization (`(x - a)^2 + (y - b)^2 = r^2`) -> Gabor feature extraction -> Hamming distance (`HD score`) matching against stored `.mat` templates.
3. **DCNN Classification & Matching:**
   - Convolutional layers, cross-channel normalization, max pooling, ReLU activation, and fully connected layers trained on enrolled bimodal templates.
4. **Algorithm 3 & 4 — Hash Block Creation & Smart Contract Execution:**
   - Checks gas fee availability (`Etb >= Tc`), executes smart contract state transitions (`Ps = run_smart_contract_code(state, Tf)`), validates final state (`r in Sc and r = Fsc`), and reverts on failure.

## 4. Reported Experimental Evaluation (Base Paper)
- **Field Trial:** 2024 NACOMES election (FUT Minna), 2,500 eligible students, 2,423 enrolled, 2,422 accepted (99.96%), 1 rejected (0.04% policy compromise).
- **Biometric Metrics Reported:** 0.00% FAR, 0.00% FRR, 100% TAR, 0.04% TPIR (on their trial).
- **Timing:** Registration 125–240 s; verification & voting 90–150 s; overall average 302.5 s per candidate.
- **Blockchain Metrics Reported:** 1,424.501 TPS (10,000 transactions, 7.02 s mining time); Sepolia transaction fee up to 0.00029199 ETH; certificate size 82.55–86.99 bytes.

---

## 5. Key Gaps & Limitations Motivating Our Extension
1. **Hardware Dependency:** Requires Raspberry Pi 4, FPM10A fingerprint sensor, and RFID hardware, limiting remote/web accessibility.
2. **Static Biometric Capture:** Lacks active liveness detection (e.g., randomized pose challenges), making camera-only verification vulnerable to photo/replay spoofing.
3. **No Multi-Channel OTP Fallback:** Relies solely on RFID + biometrics with hard lockout after 3 failures; lacks email/SMS OTP 2FA and logged fallback.
4. **Inconsistent Consensus & Storage Claims:** Conflates PoS/DPoS and SQL mining; lacks clear off-chain vs. on-chain privacy separation for biometric embeddings.
5. **No Voter Assistance / Accessibility:** No multilingual UI and no grounded FAQ/help chatbot for voters.
6. **Limited Security Testing:** Lacks a formal threat model, simulated attack suite, and full ROC/EER/FAR/FRR biometric curve analysis.
