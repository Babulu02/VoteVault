# Glossary (`docs/GLOSSARY.md`)

- **Blind Index:** Deterministic keyed `HMAC-SHA256` digest of normalized Aadhaar (`AADHAAR_PEPPER`) stored in `aadhaar_blind_index` to detect duplicate registrations without storing plaintext Aadhaar (`aadhaar_service.py`).
- **EIP-712 Voucher (`VoteVoucher`):** Typed structured data signed by `AUTHORITY_SIGNER_KEY` binding `{ voterCommitment, electionId, positionId, wallet, ciphertextHash, nonce, expiry }` to `chainId` and `verifyingContract` (`pin_service.py`, `EVoting.sol`).
- **EER / FAR / FRR / TAR:** Equal Error Rate, False Acceptance Rate, False Rejection Rate, and True Acceptance Rate measured on LFW in `evaluation/biometrics_eval.py`.
- **Nullifier (`nullifierHash`):** Deterministic one-way hash (`keccak256(abi.encodePacked(electionId, positionId, voterCommitment))`) recorded on-chain and in `encrypted_ballots` to prevent double voting without linking `voter_id` to candidate choice.
- **Paillier Homomorphic Encryption (PHE):** Asymmetric cryptosystem (`phe` on backend, `BigInt` modular arithmetic in `frontend/src/utils/paillier.ts`) where multiplying ciphertexts adds plaintexts, allowing totals to be decrypted without decrypting individual ballots.
- **Verhoeff Checksum:** Dihedral-group check-digit algorithm (`aadhaar_service.py`, `aadhaar.ts`) used to validate 12-digit Aadhaar numbers against typos and adjacent transpositions.
- *(Note: QBFT consensus is NOT used in this project; VoteVault uses Hardhat local EVM with automining.)*
