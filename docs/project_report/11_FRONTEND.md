# 11. Frontend, Accessibility, i18n & RAG Chatbot

## 1. Pages & Routes (`frontend/src/App.tsx`)
- `/` (`LandingPage.tsx`): Public dashboard, aggregate counts, 5-step How It Works.
- `/results` (`ResultsPage.tsx`): Public closed/published results + on-chain `MATCH`/`MISMATCH` verifier.
- `/register` (`RegisterPage.tsx`): Voter 5-step registration + Admin registration toggle.
- `/voter` (`VoterFlowPage.tsx`): Voter login (`FaceChallenge` -> `OtpVerification` + `ForgotVoterId`).
- `/ballot` (`BallotCast.tsx`, `ProtectedRoute requiredRole="voter"`): In-browser Paillier ballot encryption, PIN modal, pre-flight checks, 5-step progress UI, MetaMask/Relayer vote, `CopyField` receipt & verifier.
- `/admin/login` (`AdminLoginPage.tsx`), `/admin` (`AdminDashboard.tsx`, `ProtectedRoute requiredRole="admin"`): Registered Voters (search, paginate, delete), Dashboard (H/M/S timer, Close Early, Tie-Break, Sync Nonce), Audit Logs (`Verify Log Integrity`).
- `/approver/login` (`ApproverLoginPage.tsx`), `/approver` (`ApproverPage.tsx`, `ProtectedRoute requiredRole="approver"`): Pending admin approvals (Approve / Reject with reason).
- `/help` (`HelpPage.tsx`), `/access-denied` (`AccessDeniedPage.tsx`), `/design` (`DesignSystemPage.tsx`, `DEV` only).

## 2. Design System, Theming & Accessibility
- **UI Primitives (`frontend/src/components/ui/`):** `Alert`, `Badge`, `Button`, `Card`, `CopyField`, `EmptyState`, `Input`, `LanguageSwitcher`, `Modal`, `OtpInput`, `Select`, `Skeleton`, `Spinner`, `Stepper`, `Table`, `ThemeToggle`, `ToastStack`.
- **Theming (`src/styles/tokens.css`, `global.css`):** CSS custom properties supporting `light`, `dark`, and `system` (`data-theme` persisted in `localStorage`). Responsive collapsible sidebar (`App.tsx`).
- **Contrast Verification (`frontend/scripts/check-contrast.mjs`):** Executed on 2026-12-13 — **40/40 token pairs pass WCAG AA** across light and dark themes.
- **Axe E2E (`frontend/e2e/a11y-and-screenshots.spec.ts`):** Previously verified **18 passed** (0 WCAG 2.2 AA violations across 8 routes in light & dark themes, 0 horizontal overflow on `1280x800` & `390x844`) prior to the Phase 7 sidebar addition; not re-run after adding the sidebar (`KNOWN_ISSUES.md`).

## 3. Internationalization (i18n)
- **Languages (`frontend/src/i18n/locales/`):** English (`en.json`), Telugu (`te.json`), Hindi (`hi.json`) auto-discovered via `import.meta.glob` (`i18n/config.ts`).
- **Human Review Status:** All machine-translated Telugu (`te.json`) and Hindi (`hi.json`) strings are flagged for native-speaker review in `docs/TRANSLATION_REVIEW.md` and `docs/TRANSLATION_TODO.md`.

## 4. RAG Support Chatbot (`chatbot/`, `ChatWidget.tsx`, `POST /chat`)
- **Knowledge Sources (`chatbot/knowledge/*.md`):** 6 markdown FAQ files (`registration.md`, `face_challenge.md`, `otp_help.md`, `election_schedule.md`, `privacy_policy.md`, `troubleshooting.md`) chunked by `## Q:` (`>= 40` chunks).
- **Retrieval (`chatbot/rag.py`):** ChromaDB + `paraphrase-multilingual-MiniLM-L12-v2` embeddings (`min_similarity = 0.28`), `local` extractive or optional `openai` responder.
- **Guardrails (`chatbot/guardrails.py`):** Regex + policy filters block prompt injection, candidate advice/endorsement, and private data/key/ledger queries in `en`, `te`, and `hi`.
- **Evaluation (`evaluation/results/chatbot_eval.json`):** 108 questions: `90.32%` in-scope accuracy (`62` questions), `91.3%` refusal accuracy (`46` questions), `3.7%` hallucination rate (`4` cases), `108.35 ms` mean latency (`330.24 ms` p95).
