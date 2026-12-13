# Election Schedule & Lifecycle FAQs

## Q: What are the phases of an election in this system?
Every election progresses through four states on-chain and off-chain: `Created` (positions and candidates added), `Open` (voters can cast encrypted ballots), `Closed` (voting ended, no new ballots accepted), and `Tallied` (homomorphic totals decrypted and `tallyHash` published).

## Q: Can I cast a vote before the election is opened or after it is closed?
No. The `EVoting.sol` smart contract enforces `ElectionState.Open` in `castVote()` and reverts any ballot submitted while the election is `Created`, `Closed`, or `Tallied`.

## Q: When are the final election results calculated and published?
Results are calculated only after the Electoral Authority closes voting (`closeVoting`). The backend homomorphically sums the encrypted ballots per candidate, decrypts the totals, and the EA publishes the counts and `tallyHash` on-chain via `publishTally()`.

## Q: How can I verify that the published tally has not been tampered with?
You can inspect the `TallyPublished` event and `getPosition()` on the smart contract to verify the published candidate counts and `tallyHash`, and verify your individual ballot's inclusion using your `receiptCode` via `verifyReceipt()`.

## Q: Can I vote for multiple positions in the same election?
Yes. Elections support multiple positions (for example, President and Secretary), and your nullifier is scoped per `(voter, election, position)` so you can cast one ballot for each position.

## Q: How do I know when an election is open for voting?
Check the "Encrypted Ballot & Receipt Verification" section on the portal and click "Refresh". Open elections display `(Open)` next to their title and enable the vote submission button.

## Q: Who is authorized to create elections, open/close voting, and publish tallies?
Only the Electoral Authority (`electoralAuthority`, the deployer address of `EVoting.sol`) is authorized to perform administrative actions; any unauthorized address is rejected by the `onlyEA` contract modifier.
