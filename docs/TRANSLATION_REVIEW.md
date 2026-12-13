# Translation Review Checklist (`docs/TRANSLATION_REVIEW.md`)

All Telugu (`te`) and Hindi (`hi`) strings in `frontend/src/i18n/locales/` and `backend/app/auth/otp_templates.py` were machine-translated and **should be reviewed by native speakers** prior to user studies or production deployment.

## Flagged Items Requiring Human Review

| Key / Location | English Source | Flagged Concern |
| :--- | :--- | :--- |
| `subtitle` (`te.json`, `hi.json`) | *"Multi-Pose Face Liveness • Dual OTP • Paillier Homomorphic Tally • Local Hardhat Dev Chain"* | Technical terms ("Paillier", "Homomorphic", "Liveness", "Hardhat") are transliterated; confirm whether English technical terms or localized equivalents are preferred for target voters. |
| `votingInstructions` (`te.json`, `hi.json`) | Step-by-step voting instructions | Long instructional paragraph; verify natural phrasing, polite imperative forms, and clarity for first-time voters. |
| `enrolledSuccess`, `receiptVerified` (`te.json`, `hi.json`) | *"Commitment"*, *"RecordHash"* | Cryptographic terms (*కమిట్‌మెంట్*, *రికార్డ్ హ్యాష్* / *कमिटमेंट*, *रिकॉर्ड हैश*) are transliterated; review for voter comprehension. |
| `fallbackNotice` (`te.json`, `hi.json`) | *"Face verification locked after repeated failures. OTP fallback triggered."* | Confirm urgency/clarity of security lockout wording. |
| `backend/app/auth/otp_templates.py` (`te`, `hi`) | Email & SMS OTP templates | Verify SMS character encoding (UCS-2) and concise wording for carrier delivery limits. |
| Design System & Flow Keys (`te.json`, `hi.json`) | `tagline`, `voterRoleDesc`, `adminRoleDesc`, `nextStep*`, `confirmVoteDesc`, `chatScopeNote` | Newly added UI/modal/stepper strings; verify natural phrasing in Telugu and Hindi and check 40% text-expansion fit on 390px screens. |
| Chatbot Launcher Keys (`te.json`, `hi.json`) | `chat.open`, `chat.close`, `chat.unread` | Screen-reader / tooltip labels for icon-only chat launcher (`Open help chat`, `Close help chat`, `New message from help assistant`); flag for native speaker review. |
| Smart Contract Error Keys (`te.json`, `hi.json`) | `contractErrors.*` | User-friendly decoded Solidity revert messages (`AlreadyVoted`, `InvalidElectionState`, `ElectionClosed`, `NotAuthorized`, `VoucherExpired`, `InvalidSignature`, `OnlyElectoralAuthority`, `ElectionNotFound`, etc.); flag for native speaker review. |
| PIN & Vote Progress Keys (`te.json`, `hi.json`) | `pin.*` | 4-digit PIN enrollment labels, validation errors, and 4-step ballot progress (`Verify PIN` -> `Approve in MetaMask` -> `Confirming` -> `Receipt`); flag for native speaker review. |

## Adding More Languages
Drop a new `<lang_code>.json` file into `frontend/src/i18n/locales/` with `_meta.languageName` and matching keys from `en.json`. `frontend/src/i18n/config.ts` auto-discovers all locale JSON files via `import.meta.glob`.
