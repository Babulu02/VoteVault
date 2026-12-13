# Privacy Policy & Security FAQs

## Q: Are my raw face photos or biometric embeddings stored on the blockchain?
Never. Raw webcam frames are discarded immediately after embedding extraction, and 512-D face embeddings are encrypted with AES-256-GCM (`BIOMETRIC_ENC_KEY`) and stored strictly off-chain. Only hashed voter commitments and ballot references are stored on-chain.

## Q: How does Paillier homomorphic encryption protect my vote?
Your vote is encrypted as a one-hot vector `[E(0), ..., E(1), ..., E(0)]` using the Electoral Authority's Paillier public key. During tallying, the encrypted ballots are summed homomorphically so the Electoral Authority decrypts only the final candidate totals—never individual ballots.

## Q: Who holds the Paillier private key?
The Electoral Authority (EA) holds the Paillier private key (`data/paillier_keys/private_key.json`) off-chain. The system also supports an optional 2-of-2 split-key mode where the secret exponent is shared between the EA and an Independent Auditor.

## Q: Can the support chatbot see my voter record, OTP, or how I voted?
No. The support chatbot is completely isolated from the voter database, ballot storage, and blockchain RPC. It can only read the public project FAQ documents in `/chatbot/knowledge`.

## Q: Can the chatbot tell me which candidate to vote for?
No. By strict policy guardrail, the chatbot refuses all questions asking for candidate recommendations, political opinions, or how to vote for a specific candidate.

## Q: What kind of blockchain does this prototype use?
The prototype runs Ethereum Solidity smart contracts on a local Hardhat development chain (`Chain ID 31337`) for reproducible research and MetaMask testing. It does not claim a production Proof-of-Stake or Delegated Proof-of-Stake consensus network.

## Q: Are all authentication attempts logged?
Yes. Every enrollment, face challenge, verification success/failure, OTP request/verification, and fallback trigger is recorded with a timestamp and reason in the off-chain `audit_logs` table.
