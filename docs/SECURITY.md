# VoteVault — Security & Key Management Architecture (`docs/SECURITY.md`)

## 1. Key Inventory & Custody

| Key / Secret | Algorithm | Holder | Storage Location | On-Chain? |
| :--- | :--- | :--- | :--- | :--- |
| **Biometric Vault Key (`BIOMETRIC_ENC_KEY`)** | AES-256-GCM | Backend Server (Off-Chain) | `.env` (never committed) | **No** |
| **Paillier Public Key (`n, g`)** | Paillier HE | Public (EA, Backend, Voters) | `data/paillier_keys/public_key.json` | Optional reference |
| **Paillier Private Key (`p, q` / `λ, μ`)** | Paillier HE | Electoral Authority (EA) | `data/paillier_keys/private_key.json` | **Never** |
| **EA Wallet Private Key** | ECDSA (secp256k1) | Electoral Authority (MetaMask / Hardhat) | MetaMask / `.env` | Public address only |
| **Voter Commitment & Nullifier** | Keccak256 / SHA-256 | Derived per voter/election | On-chain (`EVoting.sol`) | **Hash only** (no PII) |

---

## 2. Paillier Private Key Custody & Ballot Privacy

- **Individual Ballot Secrecy:** Voters' choices are encrypted as one-hot vectors `[E(0), ..., E(1), ..., E(0)]` under the EA's Paillier public key `pk = (n, g)`. Only ciphertext hashes and off-chain pointers are anchored on the local Hardhat blockchain.
- **No Individual Decryption:** The backend tallying routine (`PaillierService.homomorphic_sum_and_decrypt`) aggregates all encrypted ballot vectors homomorphically (`E(v1) * E(v2) mod n^2 = E(v1 + v2)`) **before** invoking `priv.decrypt(...)`. Consequently, the private key is used strictly to decrypt the final candidate totals, never individual ballots.
- **Trust Assumption (Single-Key EA):** In the baseline single-key mode, a malicious EA holding `private_key.json` could theoretically decrypt individual ciphertexts observed off-chain.

### Optional Stretch Goal: 2-of-2 Split-Key Tally Decryption
To mitigate single-party key compromise, `PaillierService` includes `split_private_key_shares()` and `decrypt_with_split_shares()`:
- The Paillier secret exponent `λ` is split additively into two shares (`λ = s1 + s2`):
  - **Share 1 (`s1`)** held by the **Electoral Authority (EA)**.
  - **Share 2 (`s2`)** held by an **Independent Auditor / Observer**.
- Neither party can decrypt any ciphertext alone; both shares must be combined at tally time to decrypt the aggregate sum. (In a multi-node production deployment, this extends naturally to `(t, n)` threshold Paillier via Damgård–Jurik.)

---

## 3. Biometric & OTP Data Protection

- **Zero Raw Biometrics Retained:** Webcam frames are processed in memory for quality (blur/lighting/single-face), MediaPipe head-yaw estimation, and 512-D ArcFace embedding extraction, then discarded immediately (`BIOMETRIC_DEBUG_SAVE_IMAGES=false` by default).
- **Off-Chain Encrypted Templates:** Embeddings are encrypted with AES-256-GCM (`BIOMETRIC_ENC_KEY`) and stored in off-chain SQLite/PostgreSQL. No biometric data or PII is ever written to the blockchain.
- **OTP Storage:** 6-digit CSPRNG OTPs are stored exclusively as salted PBKDF2-HMAC-SHA256 hashes (`16`-byte salt, `100,000` iterations) with 5-minute expiry, single-use invalidation, max 3 attempts, and per-user/IP rate limiting.

---

## 4. Voucher-Gated Voting & 4-Digit PIN Security

### 4.1 EIP-712 Voucher Design
- Before MetaMask can submit `castVote(ciphertextHash, offchainPointer, voucher, signature)`, the voter must authenticate via `POST /vote/authorize` (requiring an active voter session from Face + OTP or logged OTP fallback, plus their 4-digit PIN).
- The backend signs a typed EIP-712 `VoteVoucher(bytes32 voterCommitment, uint256 electionId, uint256 positionId, bytes32 nonce, uint256 expiry)` under domain `{ name: "VoteVault", version: "1", chainId, verifyingContract }` with a **2-minute (`120s`) expiry** and a 256-bit random `nonce`.
- On-chain, `EVoting.castVote` verifies `ecrecover` against `authoritySigner`, checks `block.timestamp <= voucher.expiry`, checks `ElectionState.Open`, checks `registeredVoters[electionId][voterCommitment]`, and marks both `usedVoucherNonces[voucher.nonce]` and `usedNullifiers[electionId][positionId][nullifierHash]` as consumed.

### 4.2 4-Digit PIN Threat Analysis
- **Entropy & Offline Risk:** A 4-digit PIN has only $10^4$ ($10,000$) possible values (and trivial values `0000`, `1234`, and repeated digits are rejected at enrollment). Therefore, **PIN verification must remain strictly online**.
- **Storage & Mitigations:** PINs are hashed with **Argon2id** (`argon2-cffi`, time cost 2, 64 MiB memory) combined with a server-side pepper (`PIN_PEPPER` in `.env`, never stored in the database or sent to clients). PINs are never logged or returned in API responses.
- **Online Guessing Mitigation:** `POST /vote/authorize` enforces **3 failed attempts -> `pin_locked = True`** (HTTP `423`), per-voter and per-IP rate limiting, and full audit logging (`PIN_AUTH`). Unlocking requires re-completing OTP verification (`verify_otp`).

### 4.3 Wallet-to-Vote Linkability
- Even though the ballot choice is Paillier-encrypted and the on-chain receipt uses `voterCommitment` + `nullifierHash` (no PII), **submitting `castVote` directly from a voter's personal MetaMask wallet links `msg.sender` (the Ethereum address) to the `VoteCast` transaction timestamp and `nullifierHash`**.
- **Mitigation:** Voters who use the backend relayer (`/api/election/ballot/relay`) or a dedicated ephemeral/unlinked wallet avoid exposing a personal Ethereum address on-chain; however, `msg.sender` anonymity against a global network observer still requires relayer separation or privacy-preserving gas funding.

### 4.4 Authority-Signer Trust Assumption
- `AUTHORITY_SIGNER_KEY` (stored only in backend `.env`, never in frontend code) is trusted to issue `VoteVoucher` signatures **only** after verifying the voter's session and 4-digit PIN.
- **Blast Radius:** If `AUTHORITY_SIGNER_KEY` were compromised, an attacker could issue vouchers for registered `voterCommitment`s that have not yet voted (until `setAuthoritySigner` rotates the key on-chain). They still cannot bypass `registeredVoters`, vote twice (`usedNullifiers`), or decrypt Paillier ballots. In production, `AUTHORITY_SIGNER_KEY` should reside in an HSM/KMS rather than a `.env` file.
