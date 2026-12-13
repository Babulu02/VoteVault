# 06. Smart Contracts

Contract source: `contracts/contracts/EVoting.sol` (`pragma solidity ^0.8.24;`).

## 1. State Variables & Structs
- `electoralAuthority` (`address immutable`): Set to `msg.sender` in `constructor()` (`EVoting.sol:135-138`).
- `authoritySigner` (`address public`): Initially `msg.sender`; updatable by `onlyEA` via `setAuthoritySigner(address newSigner)`.
- `electionCount` (`uint256 public`): Incrementing ID counter.
- `EIP712_DOMAIN_TYPEHASH`: `keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)")` with `name="VoteVault"`, `version="1"`, `chainId=block.chainid`, `verifyingContract=address(this)` (`domainSeparator()`, lines 146-154).
- `VOTE_VOUCHER_TYPEHASH`: `keccak256("VoteVoucher(bytes32 voterCommitment,uint256 electionId,uint256 positionId,address wallet,bytes32 ciphertextHash,bytes32 nonce,uint256 expiry)")`.
- **Structs & Mappings:** `Election` (`title`, `state`, `positionCount`, `lastRecordHash`, `totalVotes`, `startTime`, `endTime`, `tallyHash`, `winnerId`, `isTie`, `resultPublished`, `exists`), `Position`, `VoteVoucher`, `BallotRecord`, `registeredVoters[electionId][commitment]`, `hasVoted[electionId][positionId][nullifierHash]`, `usedNonces[nonce]`, `tallyPublished[electionId][positionId]`, `receipts[electionId][receiptCode]`.

## 2. Functions, Events & Custom Errors
- **Admin (`onlyEA`):** `createElection(title)`, `addPosition(electionId, name)`, `addCandidate(electionId, positionId, name)`, `registerVoter(electionId, voterCommitment)`, `registerVotersBatch(electionId, commitments)`, `openVoting(electionId, durationSeconds)` (sets `startTime = block.timestamp`, `endTime = block.timestamp + durationSeconds`), `closeVoting(electionId)`.
- **Voting (`castVote`):** `castVote(bytes32 ciphertextHash, string offchainPointer, VoteVoucher voucher, bytes signature)`:
  1. Reverts `NotAuthorized()` if `msg.sender == electoralAuthority`.
  2. Verifies `_recoverVoucherSigner(voucher, signature) == authoritySigner` (`InvalidSignature()`).
  3. Verifies `msg.sender == voucher.wallet` (`WrongSender()`), `ciphertextHash == voucher.ciphertextHash` (`InvalidSignature()`), `block.timestamp <= voucher.expiry` (`VoucherExpired()`).
  4. Checks election is `Open` and `block.timestamp >= startTime && block.timestamp <= endTime` (`ElectionClosed()`).
  5. Checks `registeredVoters[electionId][voterCommitment]` (`NotAuthorized()`), `!usedNonces[voucher.nonce]` and `!hasVoted[electionId][positionId][nullifierHash]` (`AlreadyVoted()`).
  6. Marks `usedNonces`, `hasVoted`, computes rolling `lastRecordHash` & `receiptCode`, emits `VoteCast`.
- **Results:** `publishResult(electionId, tallyHash, winnerId, isTie)` callable only by `authoritySigner` (`NotAuthorized()`) after `endTime` (`ElectionClosed()`), once (`ResultAlreadyPublished()`), emitting `ResultPublished`. `verifyReceipt(electionId, receiptCode)` view helper.
- **Custom Errors:** `OnlyElectoralAuthority()`, `NotAuthorized()`, `VoucherExpired()`, `InvalidSignature()`, `WrongSender()`, `ResultAlreadyPublished()`, `ElectionNotFound()`, `PositionNotFound()`, `InvalidElectionState()`, `ElectionClosed()`, `VoterNotRegistered()`, `VoterAlreadyRegistered()`, `AlreadyVoted()`, `InvalidCandidateCount()`, `EmptyInput()`.

## 3. Deployment & Observed Gas Report
- **Deploy Script (`contracts/scripts/deploy.js`):** Deploys `EVoting`, waits for receipt, and writes `contracts/deployments/{network}.json` with `{ address, contractAddress, chainId, deployedBlock, abiVersion: "2.0.0", network, electoralAuthority, deployedAt }`.
- **Observed Gas Report (from `npx hardhat test` run on 2026-12-13, `EVoting.test.js`):**
  - `castVote`: **`263992` gas**
  - `publishResult`: **`65491` gas**
