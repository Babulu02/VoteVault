import { useEffect, useRef, useState } from "react";
import { ChevronDown, LogOut, Wallet } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Badge } from "./Badge";

export interface UserMenuProps {
  fullName?: string;
  userId: string;
  role: string;
  wallet?: string;
  chainMatches?: boolean;
  onConnectWallet?: () => void | Promise<void>;
  onLogout: () => void | Promise<void>;
}

function getInitials(nameOrId: string): string {
  const cleaned = (nameOrId || "U").trim();
  const parts = cleaned.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
  }
  return cleaned.slice(0, 2).toUpperCase();
}

export function UserMenu({ fullName, userId, role, wallet, chainMatches = true, onConnectWallet, onLogout }: UserMenuProps) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const logoutRef = useRef<HTMLButtonElement | null>(null);

  const displayName = (fullName || userId || "").trim();
  const showSeparateId = Boolean(userId && displayName && userId.trim() !== displayName);
  const initials = getInitials(displayName || userId);

  useEffect(() => {
    if (!open) return;
    logoutRef.current?.focus();

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        setOpen(false);
        triggerRef.current?.focus();
      } else if (e.key === "ArrowDown" || e.key === "ArrowUp" || e.key === "Home" || e.key === "End") {
        e.preventDefault();
        logoutRef.current?.focus();
      }
    };

    const onPointerDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };

    window.addEventListener("keydown", onKeyDown);
    document.addEventListener("mousedown", onPointerDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("mousedown", onPointerDown);
    };
  }, [open]);

  return (
    <div ref={containerRef} className="vv-usermenu">
      <button
        ref={triggerRef}
        type="button"
        className="vv-usermenu-trigger"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`${t("userMenu.label")} ${initials}`}
        onClick={() => setOpen((v) => !v)}
      >
        <span className="vv-avatar" aria-hidden="true">
          {initials}
          {wallet && (
            <span
              className={`vv-avatar-dot ${chainMatches ? "vv-net-dot--ok" : "vv-net-dot--warn"}`}
              aria-hidden="true"
            />
          )}
        </span>
        <ChevronDown size={14} strokeWidth={1.75} aria-hidden="true" />
      </button>

      {open && (
        <div role="menu" aria-label={t("userMenu.label")} className="vv-usermenu-dropdown">
          <div className="vv-usermenu-header">
            <div className="vv-usermenu-name">{displayName}</div>
            {showSeparateId && (
              <div className="vv-usermenu-id">
                {t("userMenu.idLabel")}: <code>{userId}</code>
              </div>
            )}
            <div style={{ marginTop: "var(--space-2)", display: "flex", alignItems: "center", gap: "var(--space-2)", flexWrap: "wrap" }}>
              <Badge variant="info">{(role || "").toUpperCase()}</Badge>
            </div>
          </div>

          <div className="vv-usermenu-wallet" title={wallet || undefined}>
            <Wallet size={14} strokeWidth={1.75} aria-hidden="true" />
            <span style={{ flex: 1 }}>
              {wallet ? `${wallet.slice(0, 6)}...${wallet.slice(-4)}` : t("userMenu.walletDisconnected")}
            </span>
            {!wallet && onConnectWallet && (
              <button
                type="button"
                className="vv-usermenu-connect-btn"
                onClick={() => {
                  setOpen(false);
                  void onConnectWallet();
                }}
              >
                {t("connectWallet")}
              </button>
            )}
          </div>

          <button
            ref={logoutRef}
            type="button"
            role="menuitem"
            className="vv-usermenu-item vv-usermenu-item--danger"
            onClick={() => {
              setOpen(false);
              void onLogout();
            }}
          >
            <LogOut size={16} strokeWidth={1.75} aria-hidden="true" />
            <span>{t("logoutBtn")}</span>
          </button>
        </div>
      )}
    </div>
  );
}
