# VoteVault UI Design System Guide (`docs/UI_GUIDE.md`)

## 1. Tech Choice
The frontend uses **plain CSS Variables (`src/styles/tokens.css` + `src/styles/global.css`)** rather than Tailwind CSS, paired with local **@fontsource** fonts (`Inter`, `Noto Sans Telugu`, `Noto Sans Devanagari`) and **Lucide React** icons (`strokeWidth={1.75}`). All components reference CSS tokens—never hardcoded hex values.

---

## 2. How to Rename the App or Change the Logo
Edit a single file: **[`frontend/src/config/brand.ts`](../frontend/src/config/brand.ts)**
- `APP_NAME`: Change `"VoteVault"` to your desired name.
- `APP_TAGLINE`: Change the default tagline.
- `BrandLogo`: Single-color inline SVG using `currentColor` (works at 24px and 36px).

---

## 3. How to Change the Primary Color
Edit **[`frontend/src/styles/tokens.css`](../frontend/src/styles/tokens.css)**:
- Light theme (`:root`): update `--primary`, `--primary-hover`, `--primary-soft`.
- Dark theme (`[data-theme="dark"]`): update `--primary`, `--primary-hover`, `--primary-soft`.
- Run `npm run check:contrast` in `frontend/` to verify all text/background pairs still meet **WCAG AA (>= 4.5:1)**.

---

## 4. Theme Switching & No-Flash Setup
- `index.html` runs an inline `<head>` script before first paint to read `localStorage.getItem("votevault_theme")` (`"light" | "dark" | "system"`) or `prefers-color-scheme` and sets `<html data-theme="...">`, `<meta name="color-scheme">`, and `<meta name="theme-color">`.
- `ThemeToggle` cycles `Light -> Dark -> System`.

---

## 5. Component Inventory (`frontend/src/components/ui/`)
View all components and states live on **`/design`** (dev-only route):
- `Button` (`primary`, `secondary`, `ghost`, `danger`; `sm`/`md`/`lg`; `loading`, `aria-busy`, `disabled`)
- `Input` & `Select` (label, helper text, error text, prefix icon, 16px min font)
- `OtpInput` (6 numeric boxes, auto-advance, paste, `autocomplete="one-time-code"`)
- `Card`, `Stepper`, `Alert`, `ToastStack`, `Badge`, `Modal` (focus trap + Esc), `Table` (sticky header, zebra, collapses to cards < 640px), `Skeleton`, `EmptyState`, `CopyField`, `ThemeToggle`, `LanguageSwitcher`.
