# Translation Review Checklist (`docs/TRANSLATION_TODO.md`)

All Telugu (`te`) and Hindi (`hi`) strings added for VoteVault were machine-translated and **must be reviewed by native speakers** before production or user studies.

## Phase 2 Strings Flagged for Human Review

| Key Namespace | English Source Summary | Notes for Reviewers |
| :--- | :--- | :--- |
| `register.*` (`te.json`, `hi.json`) | Voter 5-step registration (`Details`, `Privacy & Consent`, `Face Scan`, `Voting PIN`, `Voter ID`), self-declared DOB notice, Aadhaar validation, and Admin pending approval notice | Verify formal/civic tone, natural phrasing of privacy consent checkbox, and fit on 390px screens. |
| `forgotId.*` (`te.json`, `hi.json`) | Forgot Voter ID modal/card strings (`Recover Your Voter ID`, `Verify & Send Voter ID`) | Verify concise, clear recovery instructions. |
| `pin.*` & `contractErrors.*` (`te.json`, `hi.json`) | 4-digit PIN prompts and decoded Solidity revert messages | Also listed in `docs/TRANSLATION_REVIEW.md`. |
| `voterArea.*` (`te.json`, `hi.json`) | Voter welcome header, Available Elections nav, Voted badge, countdown, and MetaMask gas/connect prompts | Verify natural phrasing in Telugu and Hindi. |

## Phase 5 Strings Flagged for Human Review

| Key Namespace | English Source Summary | Notes for Reviewers |
| :--- | :--- | :--- |
| `approver*` (`te.json`, `hi.json`) | Approver sign-in, OTP prompt, forced password change, pending admin approvals table, approve/reject reason prompts | Verify formal administrative tone and clarity for rejection reason errors. |
| `adminNav*`, `openElectionBtn`, `closeEarly*`, `tie*`, `verifyLogIntegrityBtn` (`te.json`, `hi.json`) | Admin 3-section navbar (`Registered Voters`, `Dashboard`, `Audit Logs`), timer fields, close-early reason, tie-break decision form, and audit chain integrity verification messages | Verify natural phrasing of "Majority (>50%)" vs "Plurality" and audit integrity status messages. |

## Phase 6 Strings Flagged for Human Review

| Key Namespace | English Source Summary | Notes for Reviewers |
| :--- | :--- | :--- |
| `navDashboard`, `statOpenElections`, `statPublishedResults`, `howItWorksTitle`, `howStep*` (`te.json`, `hi.json`) | Guest dashboard navigation, aggregate stat labels, and 5-step "How It Works" flow | Verify concise phrasing for small mobile cards. |
| `publicResults*`, `verifyOnChainBtn`, `verifyMatchLabel`, `verifyMismatchLabel` (`te.json`, `hi.json`) | Public Results page headings, tally/tx hash labels, and on-chain `MATCH` / `MISMATCH` verification badges | Verify clarity of `MATCH` / `MISMATCH` labels in Telugu and Hindi. |

## Multilingual RAG Chatbot Knowledge Base (`chatbot/knowledge/te/` & `chatbot/knowledge/hi/`)

All 12 translated FAQ files carry the header `<!-- MACHINE-TRANSLATED, NEEDS NATIVE REVIEW -->` and require native-speaker review:

- `chatbot/knowledge/te/election_schedule.md`, `face_challenge.md`, `otp_help.md`, `privacy_policy.md`, `registration.md`, `troubleshooting.md`
- `chatbot/knowledge/hi/election_schedule.md`, `face_challenge.md`, `otp_help.md`, `privacy_policy.md`, `registration.md`, `troubleshooting.md`
