# 08. Cryptography & Homomorphic Tally

## 1. Paillier Keypair Management (`backend/app/crypto/paillier_service.py`)
- **Key Generation & Storage:** `PaillierService.ensure_keys()` loads or generates a Paillier keypair (`n_length = settings.paillier_key_bits`, `2048` in `.env.example`, `1024` default in `config.py:45`) and persists `public_key.json` (`n, g`) and `private_key.json` (`p, q`) under `backend/data/paillier_keys/`.
- **Public Key Distribution:** `GET /api/election/public-key` serves `{ n, g }` to the browser.

## 2. In-Browser Ballot Encryption (`frontend/src/utils/paillier.ts`)
- Ballots are encrypted **in the browser** (`encryptBallotInBrowser(candidateIndex, numCandidates, nStr)`), so the backend never receives the plaintext candidate choice during normal voting (`BallotCast.tsx` -> `POST /api/election/ballot/submit-encrypted`). *(Note: Legacy `POST /api/election/ballot/prepare` still exists in `election.py` for backward compatibility.)*
- Each ballot is encoded as a one-hot vector of length `numCandidates` (`1` at `candidateIndex`, `0` elsewhere) and encrypted under `pk = (n, g)` using modular arithmetic (`BigInt`).
- **Ciphertext Hash:** Canonical JSON `{"n": "<n>", "ciphertexts": [...]}` hashed with SHA-256 (`0x` + 64 hex chars), bound into the EIP-712 `VoteVoucher` and stored on-chain (`castVote`).

## 3. Homomorphic Tally & Total-Only Decryption (`paillier_service.py`, `tally_scheduler.py`)
- **Homomorphic Sum (`homomorphic_sum_and_decrypt`):** For each candidate slot `j`, encrypted ciphertexts across all ballots in `encrypted_ballots` are summed homomorphically via `phe.paillier.EncryptedNumber` addition (modular multiplication mod `n^2`), then **only the final candidate totals** are decrypted using `priv`.
- **Tally Hash:** `0x` + SHA-256 of canonical JSON `{"counts": counts, "num_candidates": num_candidates}`.
- **Auto-Tally & Tie Handling (`tally_scheduler.py`):**
  - APScheduler (`BackgroundScheduler`, 15s interval) runs `run_due_tallies()`.
  - When `end_time <= now` (or Admin calls `POST /api/election/{id}/close-early`), `finalize_election_tally()` computes counts, `is_majority = win_votes > (total_valid / 2)`, detects ties (`len(top_indices) > 1 -> state = "TIE", is_tie = True`), and publishes `(tallyHash, winnerId, isTie)` on-chain via `publishResult`.
- **Ballot Validity Checks:** There is **no zero-knowledge proof (ZKP)** verifying that an encrypted vector is strictly `{0, 1}` with sum `1`. In `evaluation/results/attack_results.md` (`ATK-TAMPER-CIPHERTEXT`), modifying an off-chain ciphertext vector without matching `ciphertext_hash` caused the tally to return `[0, 50]` instead of `[1, 0]` because `finalize_election_tally` / `tally_position` sums `ciphertexts_json` without re-verifying `ciphertext_hash` against the on-chain hash before decryption (recorded in `KNOWN_ISSUES.md`).
- **Split-Key Option:** `PaillierService.decrypt_with_partial_shares` (`paillier_service.py`) demonstrates 2-of-2 additive private-key sharing in tests (`test_paillier_and_voting.py`), while live election tallying uses the single `private_key.json`.
