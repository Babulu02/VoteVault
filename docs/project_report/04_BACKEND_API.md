# 04. Backend API Reference

Generated from FastAPI routes in `backend/app/routes/*.py` and cross-checked against `app.openapi()` (**54 total endpoints**).

## 1. System & Chain Config (`backend/app/main.py`, `session.py`)
| Method | Path | Auth / Role | Request / Query | Response |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | — | `{ status, service }` |
| `GET` | `/api/config` | Public | — | `{ contractAddress, chainId, networkName, rpcUrl, abiVersion, deployedBlock, authoritySigner, devMode, voteSubmission, pinEnabled }` |
| `GET` | `/api/session/public-config` | Public | — | `{ dev_mode, vote_submission, pin_enabled, contract_address }` |
| `GET` | `/api/session/me` | Cookie/Bearer | — | `{ authenticated, role, sub, full_name? }` |
| `POST` | `/api/session/logout` | Public | — | Clears `vv_session` cookie |
| `POST` | `/api/session/voter-status` | Public | `{ voter_id }` | `{ voter_id, exists, face_locked, otp_fallback_available }` |
| `POST` | `/api/session/admin/nonce` | Public | `{ address }` | `{ nonce, message }` |
| `POST` | `/api/session/admin/verify-signature` | Public | `{ address, nonce, signature }` | `{ status: "otp_required", admin_email }` |
| `POST` | `/api/session/admin/verify-otp` | Public | `{ address, email_code }` | Sets `vv_session` cookie + JWT |
| `POST` | `/api/session/dev-fund-wallet` | `voter` (`DEV_MODE=true`) | `{ wallet_address }` | `{ funded, tx_hash }` (`403` outside `DEV_MODE`) |
| `POST` | `/api/session/dev-sync-nonce` | Public (Chain `31337` only) | `{ address, nonce }` | `{ synced, address, nonce }` |

## 2. Voter Registration & Forgot Voter ID (`backend/app/routes/voter_reg.py`)
| Method | Path | Auth | Notes / Rate Limits |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/voter/register/otp` | Public | Rate limit: `8/300s` per IP, `5/300s` per contact |
| `POST` | `/api/voter/register/verify-otp` | Public | Rate limit: `15/300s` per IP; returns 30-min `verification_token` |
| `POST` | `/api/voter/register` | Public | Rate limit: `10/300s` per IP; Verhoeff Aadhaar, >=18 DOB check, consent, 3-pose face, PIN -> returns `voter_id` (`ABC123`) |
| `POST` | `/api/voter/forgot-id/request` | Public | Rate limit: `5/300s` per IP, `3/300s` per contact; generic response (no enumeration) |
| `POST` | `/api/voter/forgot-id/verify` | Public | Rate limit: `10/300s` per IP; emails/SMSs Voter ID on match, never returns it in HTTP body |

## 3. Role Auth, Approver & Audit Integrity (`backend/app/routes/auth_roles.py`)
| Method | Path | Auth / Role | Notes / Errors |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/admin/register-otp` | Public | Sends admin email registration OTP |
| `POST` | `/api/auth/admin/register` | Public | Creates `PENDING_APPROVAL` admin; `409` duplicate |
| `POST` | `/api/auth/admin/login` | Public | Username + Password + Email OTP; `403` if not `APPROVED`; `423` lockout 15m after 5 failures |
| `POST` | `/api/auth/approver/login` | Public | Username + Password + Email OTP; returns `must_change_password` flag |
| `POST` | `/api/auth/approver/change-password` | `approver` / `approver_password_change` | Updates password, clears `must_change_password` |
| `GET` | `/api/approver/pending-admins` | `approver` | Lists `PENDING_APPROVAL` admins (`id, username, full_name, email, aadhaar_last4, status, created_at`) |
| `POST` | `/api/approver/admins/{admin_id}/approve` | `approver` | Sets `APPROVED`, emails applicant, audit-logs |
| `POST` | `/api/approver/admins/{admin_id}/reject` | `approver` | Requires `reason`, sets `REJECTED`, emails applicant |
| `GET` | `/api/audit/verify` | `admin` / `approver` | Recomputes SHA-256 hash chain -> `{ valid, checked_rows, broken_row_id, reason }` |

## 4. Biometrics & OTP Auth (`face_auth.py`, `otp_auth.py`)
| Method | Path | Auth | Notes |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/face/pose-preview` | Public | Live yaw & oval position hint for UI |
| `POST` | `/api/face/enroll` | Public | Legacy enrollment endpoint (`pin` optional) |
| `POST` | `/api/face/challenge` | Public | Issues 3-pose randomized challenge (`nonce`, 90s TTL) |
| `POST` | `/api/face/verify` | Public | Verifies burst poses + ArcFace cosine distance; locks face after >3 failures |
| `GET` | `/api/face/audit/{voter_id}` | Public | Lists `AuditLog` entries for `voter_id` (see `KNOWN_ISSUES.md`) |
| `POST` | `/api/auth/otp/request` | Public | Sends Email/SMS OTP (`fallback=true` uses stricter TTL/attempts) |
| `POST` | `/api/auth/otp/verify` | Public | Verifies OTP -> sets `vv_session` cookie (`role="voter"`) |
| `GET` | `/api/auth/admin/fallback-events` | Public | Lists fallback-flagged voters & audit events (see `KNOWN_ISSUES.md`) |

## 5. Voting Authorization, Elections & Public Results (`vote_auth.py`, `election.py`)
| Method | Path | Auth / Role | Notes |
| :--- | :--- | :--- | :--- |
| `POST` | `/vote/authorize` | `voter` | Checks face+OTP (or fallback), rate limit, PIN (3 attempts -> `423` lock), signs EIP-712 voucher -> `{ contractAddress, chainId, voucher, signature, expires_in_seconds }` |
| `GET` | `/api/election/public-key` | Public | Returns Paillier `{ n, g }` |
| `GET` | `/api/election/public-stats` | Public | Aggregate counts only (`open_elections_count`, `registered_voters_count`, `published_results_count`) |
| `GET` | `/api/election/public-results` | Public | Closed/published elections only (zero PII) |
| `GET` | `/api/election/list` | Public | Hides `tally_counts` while `state == "Open"` |
| `GET` | `/api/election/my-voted` | `voter` | Returns positions voted via `nullifier_hash` lookup |
| `POST` | `/api/election/ballot/submit-encrypted` | `voter` | Stores browser-encrypted ciphertext vector & hash |
| `POST` | `/api/election/ballot/prepare` | Public | Legacy server-side prepare endpoint |
| `POST` | `/api/election/ballot/confirm` | Public | Records `tx_hash` & `receipt_code` |
| `POST` | `/api/election/ballot/relay` | Public | Submits `castVote` via backend relayer key |
| `POST` | `/api/election/create` | Public | Creates `ElectionRecord` (see `KNOWN_ISSUES.md` regarding auth) |
| `POST` | `/api/election/{election_id}/positions` | Public | Adds `PositionRecord` |
| `POST` | `/api/election/{election_id}/state` | Public | Updates state (`Created`/`Open`/`Closed`/`Tallied`) |
| `POST` | `/api/election/{election_id}/open` | `admin` | Starts timer (`0 < duration_seconds <= max_election_duration_seconds`) |
| `POST` | `/api/election/{election_id}/close-early` | `admin` | Requires `reason`; audit-logs & tallies |
| `POST` | `/api/election/{election_id}/tie-break` | `admin` | Only allowed when `state == "TIE"`; records `method` & `reason` |
| `POST` | `/api/election/{election_id}/tally/{position_id}` | Public | Computes homomorphic tally |
| `GET` | `/api/election/admin/overview` | Public | Dashboard counts & audit logs (see `KNOWN_ISSUES.md`) |
| `GET` | `/api/election/admin/voters` | `admin` | Paginated search returning `voter_id` & `full_name` only |
| `DELETE` | `/api/election/admin/voters/{voter_id}` | `admin` | Deletes voter + cascade embeddings, audit-logs |

## 6. RAG Chatbot (`backend/app/routes/chatbot.py`)
| Method | Path | Auth | Request -> Response |
| :--- | :--- | :--- | :--- |
| `POST` | `/chat` | Public | `{ message, language }` -> `{ answer, citations, refused, refusal_category, latency_ms }` |
