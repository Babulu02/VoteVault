import { useEffect, useRef, useState } from "react";
import {
  BarChart3,
  CheckSquare,
  FileText,
  HelpCircle,
  LayoutDashboard,
  LogIn,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Shield,
  UserPlus,
  Users,
  Vote,
  Wallet,
  X,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import AdminDashboard from "./components/AdminDashboard";
import BallotCast from "./components/BallotCast";
import ChatWidget from "./components/ChatWidget";
import ProtectedRoute from "./components/ProtectedRoute";
import { Alert, Badge, Button, Card, LanguageSwitcher, Spinner, ThemeToggle, UserMenu } from "./components/ui";
import { APP_NAME, BrandLogo } from "./config/brand";
import { useConfig } from "./context/ConfigContext";
import { useSession } from "./context/SessionContext";
import AccessDeniedPage from "./pages/AccessDeniedPage";
import AdminLoginPage from "./pages/AdminLoginPage";
import ApproverLoginPage from "./pages/ApproverLoginPage";
import ApproverPage from "./pages/ApproverPage";
import DesignSystemPage from "./pages/DesignSystemPage";
import HelpPage from "./pages/HelpPage";
import LandingPage from "./pages/LandingPage";
import RegisterPage from "./pages/RegisterPage";
import ResultsPage from "./pages/ResultsPage";
import VoterFlowPage from "./pages/VoterFlowPage";
import { connectMetaMask } from "./services/web3";

import { API_BASE } from "./config/appConfig";
const DEFAULT_CONTRACT = import.meta.env.VITE_CONTRACT_ADDRESS || "";

export default function App() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout } = useSession();
  const {
    contractAddress,
    chainId: configChainId,
    devMode,
    showPrototypeBanner,
    voteSubmission,
    pinEnabled,
  } = useConfig();

  const [health, setHealth] = useState<"checking" | "healthy" | "offline">("checking");
  const [wallet, setWallet] = useState<string>("");
  const [chainId, setChainId] = useState<number | null>(null);
  const [walletError, setWalletError] = useState<string>("");

  const readDesktopCollapsed = () => {
    try {
      return window.localStorage.getItem("vv_sidebar_collapsed") === "true";
    } catch {
      return false;
    }
  };

  const [isDesktop, setIsDesktop] = useState<boolean>(() =>
    typeof window !== "undefined" ? window.innerWidth >= 1024 : true
  );
  const [navOpen, setNavOpen] = useState<boolean>(() => {
    if (typeof window === "undefined") return true;
    return window.innerWidth >= 1024 ? !readDesktopCollapsed() : false;
  });

  const hamburgerRef = useRef<HTMLButtonElement | null>(null);
  const drawerRef = useRef<HTMLElement | null>(null);
  const prevDesktopRef = useRef<boolean>(isDesktop);

  useEffect(() => {
    const onResize = () => {
      const nextDesktop = window.innerWidth >= 1024;
      if (nextDesktop !== prevDesktopRef.current) {
        prevDesktopRef.current = nextDesktop;
        setIsDesktop(nextDesktop);
        setNavOpen(nextDesktop ? !readDesktopCollapsed() : false);
      }
    };
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  useEffect(() => {
    if (!isDesktop) {
      setNavOpen(false);
    }
  }, [location.pathname, location.search, isDesktop]);

  function toggleNav() {
    setNavOpen((prev) => {
      const next = !prev;
      if (isDesktop) {
        try {
          window.localStorage.setItem("vv_sidebar_collapsed", String(!next));
        } catch {
          // ignore
        }
      }
      return next;
    });
  }

  useEffect(() => {
    if (isDesktop || !navOpen) return;
    const prevFocused = document.activeElement as HTMLElement | null;
    const drawer = drawerRef.current;
    const firstFocusable = drawer?.querySelector<HTMLElement>(
      'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'
    );
    firstFocusable?.focus();

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        setNavOpen(false);
        (hamburgerRef.current || prevFocused)?.focus?.();
        return;
      }
      if (e.key === "Tab" && drawer) {
        const focusables = Array.from(
          drawer.querySelectorAll<HTMLElement>(
            'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])'
          )
        ).filter((el) => el.offsetParent !== null);
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [navOpen, isDesktop]);

  useEffect(() => {
    fetch(`${API_BASE}/health`)
      .then((res) => (res.ok ? res.json() : Promise.reject()))
      .then(() => setHealth("healthy"))
      .catch(() => setHealth("offline"));
  }, []);

  async function handleConnect() {
    try {
      setWalletError("");
      const info = await connectMetaMask();
      setWallet(info.address);
      setChainId(info.chainId);
    } catch (err) {
      setWalletError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleLogout() {
    await logout();
    navigate("/");
  }

  const isAdminRoute = location.pathname.startsWith("/admin");
  const isVoter = user?.role === "voter";
  const chainMatches = chainId !== null && chainId === configChainId;
  const userDisplayName = (user?.full_name || user?.sub || "").trim();
  const showSeparateUserId = Boolean(user?.sub && userDisplayName && user.sub.trim() !== userDisplayName);
  const adminSection = new URLSearchParams(location.search).get("section") || "dashboard";
  const sidebarCollapsed = isDesktop && !navOpen;
  const mobileDrawerOpen = !isDesktop && navOpen;

  function closeMobileDrawer() {
    setNavOpen(false);
    hamburgerRef.current?.focus();
  }

  return (
    <div className={`vv-shell ${isVoter ? "vv-has-bottom-tabs" : ""}`}>
      <a href="#main-content" className="vv-skip-link">
        {t("skipToContent")}
      </a>

      <header className="vv-header">
        <div className="vv-header-inner">
          <div className="vv-header-left">
            <Button
              ref={hamburgerRef}
              variant="ghost"
              size="sm"
              className="vv-mobile-menu-btn"
              aria-label={t("toggleSidebarLabel")}
              aria-expanded={navOpen}
              aria-controls="vv-primary-sidebar"
              onClick={toggleNav}
            >
              <Menu size={20} strokeWidth={1.75} aria-hidden="true" />
            </Button>
            <Link to="/" className="vv-brand" title={APP_NAME}>
              <span style={{ color: "var(--primary)", display: "inline-flex", flexShrink: 0 }}>
                <BrandLogo size={28} />
              </span>
              <div className="vv-brand-text">
                <div className="vv-brand-name">{APP_NAME}</div>
                <div className="vv-brand-tagline">{t("tagline")}</div>
              </div>
            </Link>
          </div>

          <nav className="vv-nav" aria-label={t("headerActionsLabel")}>
            {(!user || isVoter) && (
              <Button
                variant="secondary"
                size="sm"
                className="vv-wallet-chip"
                onClick={handleConnect}
                title={wallet || t("connectWallet")}
                aria-label={wallet ? `${t("walletConnectedLabel")}: ${wallet}` : t("connectWallet")}
              >
                {wallet && (
                  <span
                    className={`vv-net-dot ${chainMatches ? "vv-net-dot--ok" : "vv-net-dot--warn"}`}
                    aria-hidden="true"
                  />
                )}
                <Wallet size={16} strokeWidth={1.75} aria-hidden="true" />
                <span className="vv-wallet-chip-text">
                  {wallet ? `${wallet.slice(0, 6)}...${wallet.slice(-4)}` : t("connectWallet")}
                </span>
              </Button>
            )}
            <LanguageSwitcher />
            <ThemeToggle />
            {user && (
              <UserMenu
                fullName={user.full_name || undefined}
                userId={user.sub}
                role={user.role}
                wallet={wallet}
                chainMatches={chainMatches}
                onConnectWallet={isVoter ? handleConnect : undefined}
                onLogout={handleLogout}
              />
            )}
          </nav>
        </div>
      </header>

      <div className="vv-body-layout">
        <div
          className={`vv-sidebar-backdrop ${mobileDrawerOpen ? "vv-sidebar-backdrop--open" : ""}`}
          onClick={closeMobileDrawer}
          aria-hidden="true"
        />
        <aside
          id="vv-primary-sidebar"
          ref={drawerRef}
          className={`vv-sidebar ${sidebarCollapsed ? "vv-sidebar--collapsed" : ""} ${mobileDrawerOpen ? "vv-sidebar--mobile-open" : ""}`}
          aria-label={t("sidebarNavLabel")}
        >
          <div className="vv-drawer-top-bar">
            <span className="vv-drawer-title">{APP_NAME}</span>
            <Button
              variant="ghost"
              size="sm"
              className="vv-drawer-close-btn"
              aria-label={t("closeMenuLabel")}
              onClick={closeMobileDrawer}
            >
              <X size={20} strokeWidth={1.75} aria-hidden="true" />
            </Button>
          </div>

          {user && (
            <div className="vv-drawer-user-block">
              <div className="vv-drawer-user-name">{userDisplayName}</div>
              {showSeparateUserId && (
                <div className="vv-drawer-user-meta">
                  {t("userMenu.idLabel")}: <code>{user.sub}</code>
                </div>
              )}
              <div className="vv-drawer-user-meta" style={{ marginTop: "var(--space-1)" }}>
                <Badge variant="info">{(user.role || "").toUpperCase()}</Badge>
                <span title={wallet || undefined}>
                  {wallet ? `${wallet.slice(0, 6)}...${wallet.slice(-4)}` : t("userMenu.walletDisconnected")}
                </span>
              </div>
              {isVoter && !wallet && (
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => void handleConnect()}
                  style={{ marginTop: "var(--space-2)", width: "100%" }}
                >
                  <Wallet size={14} strokeWidth={1.75} aria-hidden="true" />
                  <span>{t("connectWallet")}</span>
                </Button>
              )}
            </div>
          )}

          <div className="vv-sidebar-links">
            <div className="vv-sidebar-section-label">{t("sidebarMainSection")}</div>
            {!user && (
              <>
                <Link
                  to="/"
                  title={t("navDashboard")}
                  aria-current={location.pathname === "/" ? "page" : undefined}
                  className={`vv-sidebar-link ${location.pathname === "/" ? "vv-sidebar-link--active" : ""}`}
                >
                  <LayoutDashboard size={18} strokeWidth={1.75} aria-hidden="true" />
                  <span className="vv-sidebar-link-text">{t("navDashboard")}</span>
                </Link>
                <Link
                  to="/register"
                  title={t("register.title")}
                  aria-current={location.pathname === "/register" ? "page" : undefined}
                  className={`vv-sidebar-link ${location.pathname === "/register" ? "vv-sidebar-link--active" : ""}`}
                >
                  <UserPlus size={18} strokeWidth={1.75} aria-hidden="true" />
                  <span className="vv-sidebar-link-text">{t("register.title")}</span>
                </Link>
                <Link
                  to="/voter"
                  title={t("voterLoginNav")}
                  aria-current={location.pathname === "/voter" || location.pathname === "/login" ? "page" : undefined}
                  className={`vv-sidebar-link ${location.pathname === "/voter" || location.pathname === "/login" ? "vv-sidebar-link--active" : ""}`}
                >
                  <LogIn size={18} strokeWidth={1.75} aria-hidden="true" />
                  <span className="vv-sidebar-link-text">{t("voterLoginNav")}</span>
                </Link>
                <Link
                  to="/results"
                  title={t("voterArea.navResults")}
                  aria-current={location.pathname === "/results" ? "page" : undefined}
                  className={`vv-sidebar-link ${location.pathname === "/results" ? "vv-sidebar-link--active" : ""}`}
                >
                  <BarChart3 size={18} strokeWidth={1.75} aria-hidden="true" />
                  <span className="vv-sidebar-link-text">{t("voterArea.navResults")}</span>
                </Link>

                <div className="vv-sidebar-section-label">{t("sidebarPortalsSection")}</div>
                <Link
                  to="/admin/login"
                  title={t("adminLoginNav")}
                  aria-current={location.pathname === "/admin/login" ? "page" : undefined}
                  className={`vv-sidebar-link ${location.pathname === "/admin/login" ? "vv-sidebar-link--active" : ""}`}
                >
                  <Shield size={18} strokeWidth={1.75} aria-hidden="true" />
                  <span className="vv-sidebar-link-text">{t("adminLoginNav")}</span>
                </Link>
              </>
            )}

            {isVoter && (
              <div className="vv-drawer-hide-voter-mobile">
                <Link
                  to="/ballot"
                  title={t("voterArea.navElections")}
                  aria-current={location.pathname === "/ballot" ? "page" : undefined}
                  className={`vv-sidebar-link ${location.pathname === "/ballot" ? "vv-sidebar-link--active" : ""}`}
                >
                  <Vote size={18} strokeWidth={1.75} aria-hidden="true" />
                  <span className="vv-sidebar-link-text">{t("voterArea.navElections")}</span>
                </Link>
                <Link
                  to="/results"
                  title={t("voterArea.navResults")}
                  aria-current={location.pathname === "/results" ? "page" : undefined}
                  className={`vv-sidebar-link ${location.pathname === "/results" ? "vv-sidebar-link--active" : ""}`}
                >
                  <BarChart3 size={18} strokeWidth={1.75} aria-hidden="true" />
                  <span className="vv-sidebar-link-text">{t("voterArea.navResults")}</span>
                </Link>
              </div>
            )}

            {user?.role === "admin" && (
              <>
                <Link
                  to="/admin?section=voters"
                  title={t("adminNavVoters")}
                  aria-current={location.pathname === "/admin" && adminSection === "voters" ? "page" : undefined}
                  className={`vv-sidebar-link ${location.pathname === "/admin" && adminSection === "voters" ? "vv-sidebar-link--active" : ""}`}
                >
                  <Users size={18} strokeWidth={1.75} aria-hidden="true" />
                  <span className="vv-sidebar-link-text">{t("adminNavVoters")}</span>
                </Link>
                <Link
                  to="/admin?section=dashboard"
                  title={t("adminNavDashboard")}
                  aria-current={location.pathname === "/admin" && adminSection === "dashboard" ? "page" : undefined}
                  className={`vv-sidebar-link ${location.pathname === "/admin" && adminSection === "dashboard" ? "vv-sidebar-link--active" : ""}`}
                >
                  <Shield size={18} strokeWidth={1.75} aria-hidden="true" />
                  <span className="vv-sidebar-link-text">{t("adminNavDashboard")}</span>
                </Link>
                <Link
                  to="/admin?section=audit"
                  title={t("adminNavAuditLogs")}
                  aria-current={location.pathname === "/admin" && adminSection === "audit" ? "page" : undefined}
                  className={`vv-sidebar-link ${location.pathname === "/admin" && adminSection === "audit" ? "vv-sidebar-link--active" : ""}`}
                >
                  <FileText size={18} strokeWidth={1.75} aria-hidden="true" />
                  <span className="vv-sidebar-link-text">{t("adminNavAuditLogs")}</span>
                </Link>
                <Link
                  to="/results"
                  title={t("voterArea.navResults")}
                  aria-current={location.pathname === "/results" ? "page" : undefined}
                  className={`vv-sidebar-link ${location.pathname === "/results" ? "vv-sidebar-link--active" : ""}`}
                >
                  <BarChart3 size={18} strokeWidth={1.75} aria-hidden="true" />
                  <span className="vv-sidebar-link-text">{t("voterArea.navResults")}</span>
                </Link>
              </>
            )}

            {user?.role === "approver" && (
              <>
                <Link
                  to="/approver"
                  title={t("approverDashboardTitle")}
                  aria-current={location.pathname === "/approver" ? "page" : undefined}
                  className={`vv-sidebar-link ${location.pathname === "/approver" ? "vv-sidebar-link--active" : ""}`}
                >
                  <CheckSquare size={18} strokeWidth={1.75} aria-hidden="true" />
                  <span className="vv-sidebar-link-text">{t("approverDashboardTitle")}</span>
                </Link>
                <Link
                  to="/results"
                  title={t("voterArea.navResults")}
                  aria-current={location.pathname === "/results" ? "page" : undefined}
                  className={`vv-sidebar-link ${location.pathname === "/results" ? "vv-sidebar-link--active" : ""}`}
                >
                  <BarChart3 size={18} strokeWidth={1.75} aria-hidden="true" />
                  <span className="vv-sidebar-link-text">{t("voterArea.navResults")}</span>
                </Link>
              </>
            )}

            <div className={`vv-sidebar-section-label ${isVoter ? "vv-drawer-hide-voter-mobile" : ""}`}>
              {t("sidebarSupportSection")}
            </div>
            <Link
              to="/help"
              title={t("navHelp")}
              aria-current={location.pathname === "/help" ? "page" : undefined}
              className={`vv-sidebar-link ${location.pathname === "/help" ? "vv-sidebar-link--active" : ""} ${isVoter ? "vv-drawer-hide-voter-mobile" : ""}`}
            >
              <HelpCircle size={18} strokeWidth={1.75} aria-hidden="true" />
              <span className="vv-sidebar-link-text">{t("navHelp")}</span>
            </Link>
          </div>

          <div className="vv-sidebar-footer">
            <button
              type="button"
              className="vv-sidebar-collapse-btn"
              onClick={toggleNav}
              aria-expanded={navOpen}
              aria-controls="vv-primary-sidebar"
              aria-label={sidebarCollapsed ? t("expandSidebarLabel") : t("collapseSidebarLabel")}
              title={sidebarCollapsed ? t("expandSidebarLabel") : t("collapseSidebarLabel")}
            >
              {sidebarCollapsed ? (
                <PanelLeftOpen size={18} strokeWidth={1.75} aria-hidden="true" />
              ) : (
                <PanelLeftClose size={18} strokeWidth={1.75} aria-hidden="true" />
              )}
              <span className="vv-sidebar-link-text">
                {sidebarCollapsed ? t("expandSidebarLabel") : t("collapseSidebarLabel")}
              </span>
            </button>

            {user && (
              <button
                type="button"
                className="vv-drawer-logout-btn"
                onClick={() => {
                  setNavOpen(false);
                  void handleLogout();
                }}
              >
                <LogOut size={18} strokeWidth={1.75} aria-hidden="true" />
                <span>{t("logoutBtn")}</span>
              </button>
            )}
          </div>
        </aside>

        <main id="main-content" className={`vv-main ${isAdminRoute ? "vv-main--wide" : ""}`}>
        {showPrototypeBanner && (
          <Alert variant="info" style={{ marginBottom: "var(--space-4)" }}>
            {t("prototypeBannerText")}
          </Alert>
        )}
        {devMode && location.pathname !== "/" && location.pathname !== "/design" && (
          <Card style={{ padding: "var(--space-4)" }}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-3)", alignItems: "center" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: "var(--space-2)", fontSize: "var(--text-sm)" }}>
                <strong>{t("backendStatus")}:</strong>
                {health === "checking" ? (
                  <Spinner label={t("checking")} />
                ) : (
                  <Badge variant={health === "healthy" ? "success" : "danger"}>{t(health)}</Badge>
                )}
              </span>

              <Button variant="secondary" size="sm" onClick={handleConnect}>
                <Wallet size={16} strokeWidth={1.75} />
                <span>{t("connectWallet")}</span>
              </Button>

              {wallet && (
                <Badge variant="info">
                  {wallet.slice(0, 6)}...{wallet.slice(-4)} (Chain {chainId})
                </Badge>
              )}

              <div style={{ marginLeft: "auto", display: "flex", gap: "var(--space-2)", alignItems: "center", flexWrap: "wrap", fontSize: "var(--text-xs)" }}>
                <Badge variant="neutral">
                  {t("contractAddress")}: <code>{contractAddress ? `${contractAddress.slice(0, 8)}...${contractAddress.slice(-6)}` : "-"}</code>
                </Badge>
                <Badge variant="neutral">Chain {configChainId}</Badge>
              </div>
            </div>
            {walletError && (
              <Alert variant="error" style={{ marginTop: "var(--space-3)" }}>
                {walletError}
              </Alert>
            )}
          </Card>
        )}

        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/results" element={<ResultsPage contractAddress={contractAddress} />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/login" element={<VoterFlowPage />} />
          <Route path="/voter" element={<VoterFlowPage />} />
          <Route
            path="/ballot"
            element={
              <ProtectedRoute requiredRole="voter">
                <BallotCast
                  contractAddress={contractAddress}
                  voteSubmission={voteSubmission}
                  pinEnabled={pinEnabled}
                  connectedWallet={wallet}
                />
              </ProtectedRoute>
            }
          />
          <Route path="/admin/login" element={<AdminLoginPage />} />
          <Route
            path="/admin"
            element={
              <ProtectedRoute requiredRole="admin">
                <AdminDashboard contractAddress={contractAddress} />
              </ProtectedRoute>
            }
          />
          <Route path="/approver/login" element={<ApproverLoginPage />} />
          <Route
            path="/approver"
            element={
              <ProtectedRoute requiredRole="approver">
                <ApproverPage />
              </ProtectedRoute>
            }
          />
          <Route path="/help" element={<HelpPage />} />
          <Route path="/access-denied" element={<AccessDeniedPage />} />
          {import.meta.env.DEV && <Route path="/design" element={<DesignSystemPage />} />}
          <Route path="*" element={<LandingPage />} />
        </Routes>
      </main>
      </div>

      <footer className="vv-footer">
        <div className="vv-footer-inner">
          <span>
            {APP_NAME} — {t("tagline")}
          </span>
          <div style={{ display: "flex", gap: "var(--space-4)" }}>
            <Link to="/help" style={{ color: "var(--primary)", fontWeight: 600 }}>
              {t("navHelp")}
            </Link>
            <Link to="/help#privacy" style={{ color: "var(--primary)", fontWeight: 600 }}>
              {t("privacyLink")}
            </Link>
          </div>
        </div>
      </footer>

      {isVoter && (
        <nav className="vv-bottom-tabs" aria-label={t("mobileBottomNavLabel")}>
          <Link
            to="/ballot"
            aria-current={location.pathname === "/ballot" ? "page" : undefined}
            className={`vv-bottom-tab ${location.pathname === "/ballot" ? "vv-bottom-tab--active" : ""}`}
          >
            <Vote size={20} strokeWidth={1.75} aria-hidden="true" />
            <span>{t("voterArea.navElections")}</span>
          </Link>
          <Link
            to="/results"
            aria-current={location.pathname === "/results" ? "page" : undefined}
            className={`vv-bottom-tab ${location.pathname === "/results" ? "vv-bottom-tab--active" : ""}`}
          >
            <BarChart3 size={20} strokeWidth={1.75} aria-hidden="true" />
            <span>{t("voterArea.navResults")}</span>
          </Link>
          <Link
            to="/help"
            aria-current={location.pathname === "/help" ? "page" : undefined}
            className={`vv-bottom-tab ${location.pathname === "/help" ? "vv-bottom-tab--active" : ""}`}
          >
            <HelpCircle size={20} strokeWidth={1.75} aria-hidden="true" />
            <span>{t("navHelp")}</span>
          </Link>
        </nav>
      )}

      <ChatWidget />
    </div>
  );
}
