import { useEffect, useState } from "react";
import {
  BarChart3,
  CheckSquare,
  HelpCircle,
  LayoutDashboard,
  LogIn,
  LogOut,
  Menu,
  Shield,
  UserCheck,
  UserPlus,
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
import { Alert, Badge, Button, Card, LanguageSwitcher, Spinner, ThemeToggle } from "./components/ui";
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

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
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
    voteSubmission,
    pinEnabled,
  } = useConfig();

  const [health, setHealth] = useState<"checking" | "healthy" | "offline">("checking");
  const [wallet, setWallet] = useState<string>("");
  const [chainId, setChainId] = useState<number | null>(null);
  const [walletError, setWalletError] = useState<string>("");
  const [sidebarOpen, setSidebarOpen] = useState(() =>
    typeof window !== "undefined" ? window.innerWidth >= 960 : true
  );

  useEffect(() => {
    if (typeof window !== "undefined" && window.innerWidth < 960) {
      setSidebarOpen(false);
    }
  }, [location.pathname]);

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

  return (
    <div className="vv-shell">
      <a href="#main-content" className="vv-skip-link">
        {t("skipToContent")}
      </a>

      <header className="vv-header">
        <div className="vv-header-inner">
          <div style={{ display: "flex", alignItems: "center", gap: "var(--space-2)" }}>
            <Button
              variant="ghost"
              size="sm"
              className="vv-mobile-menu-btn"
              aria-label={t("toggleSidebarLabel")}
              aria-expanded={sidebarOpen}
              onClick={() => setSidebarOpen((o) => !o)}
            >
              {sidebarOpen ? <X size={18} strokeWidth={1.75} /> : <Menu size={18} strokeWidth={1.75} />}
            </Button>
            <Link to="/" className="vv-brand">
              <span style={{ color: "var(--primary)", display: "inline-flex" }}>
                <BrandLogo size={28} />
              </span>
              <div>
                <div style={{ fontSize: "var(--text-lg)", fontWeight: 700, lineHeight: 1.2 }}>{APP_NAME}</div>
                <div style={{ fontSize: "var(--text-xs)", color: "var(--text-muted)" }}>{t("tagline")}</div>
              </div>
            </Link>
          </div>

          <nav className="vv-nav" aria-label="Header actions">
            {(!user || user.role === "voter") && (
              <Button variant="secondary" size="sm" onClick={handleConnect}>
                <Wallet size={16} strokeWidth={1.75} />
                <span>{wallet ? `${wallet.slice(0, 6)}...${wallet.slice(-4)}` : t("connectWallet")}</span>
              </Button>
            )}
            {user?.role === "voter" && (
              <span style={{ fontSize: "var(--text-sm)", fontWeight: 600 }}>
                {t("voterArea.welcome", { name: user.full_name || user.sub, id: user.sub })}
              </span>
            )}
            <LanguageSwitcher />
            <ThemeToggle />
            {user && (
              <>
                <Badge variant="info">{user.role.toUpperCase()}</Badge>
                <Button variant="ghost" size="sm" onClick={handleLogout} aria-label={t("logoutBtn")}>
                  <LogOut size={16} strokeWidth={1.75} />
                  <span>{t("logoutBtn")}</span>
                </Button>
              </>
            )}
          </nav>
        </div>
      </header>

      <div className="vv-body-layout">
        <div
          className={`vv-sidebar-backdrop ${sidebarOpen ? "vv-sidebar-backdrop--open" : ""}`}
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
        <aside className={`vv-sidebar ${sidebarOpen ? "vv-sidebar--open" : "vv-sidebar--collapsed"}`} aria-label="Sidebar navigation">
          <div className="vv-sidebar-section-label">{t("sidebarMainSection")}</div>
          {!user && (
            <>
              <Link to="/" className={`vv-sidebar-link ${location.pathname === "/" ? "vv-sidebar-link--active" : ""}`}>
                <LayoutDashboard size={16} strokeWidth={1.75} />
                <span>{t("navDashboard")}</span>
              </Link>
              <Link to="/register" className={`vv-sidebar-link ${location.pathname === "/register" ? "vv-sidebar-link--active" : ""}`}>
                <UserPlus size={16} strokeWidth={1.75} />
                <span>{t("register.title")}</span>
              </Link>
              <Link to="/voter" className={`vv-sidebar-link ${location.pathname === "/voter" ? "vv-sidebar-link--active" : ""}`}>
                <LogIn size={16} strokeWidth={1.75} />
                <span>{t("voterLoginNav")}</span>
              </Link>
              <Link to="/results" className={`vv-sidebar-link ${location.pathname === "/results" ? "vv-sidebar-link--active" : ""}`}>
                <BarChart3 size={16} strokeWidth={1.75} />
                <span>{t("voterArea.navResults")}</span>
              </Link>

              <div className="vv-sidebar-section-label">{t("sidebarPortalsSection")}</div>
              <Link to="/admin/login" className={`vv-sidebar-link ${location.pathname === "/admin/login" ? "vv-sidebar-link--active" : ""}`}>
                <Shield size={16} strokeWidth={1.75} />
                <span>{t("adminLoginNav")}</span>
              </Link>
              <Link to="/approver/login" className={`vv-sidebar-link ${location.pathname === "/approver/login" ? "vv-sidebar-link--active" : ""}`}>
                <UserCheck size={16} strokeWidth={1.75} />
                <span>{t("approverLoginNav")}</span>
              </Link>
            </>
          )}

          {user?.role === "voter" && (
            <>
              <Link to="/ballot" className={`vv-sidebar-link ${location.pathname === "/ballot" ? "vv-sidebar-link--active" : ""}`}>
                <Vote size={16} strokeWidth={1.75} />
                <span>{t("voterArea.navElections")}</span>
              </Link>
              <Link to="/results" className={`vv-sidebar-link ${location.pathname === "/results" ? "vv-sidebar-link--active" : ""}`}>
                <BarChart3 size={16} strokeWidth={1.75} />
                <span>{t("voterArea.navResults")}</span>
              </Link>
            </>
          )}

          {user?.role === "admin" && (
            <>
              <Link to="/admin" className={`vv-sidebar-link ${location.pathname === "/admin" ? "vv-sidebar-link--active" : ""}`}>
                <Shield size={16} strokeWidth={1.75} />
                <span>{t("adminNavDashboard")}</span>
              </Link>
              <Link to="/results" className={`vv-sidebar-link ${location.pathname === "/results" ? "vv-sidebar-link--active" : ""}`}>
                <BarChart3 size={16} strokeWidth={1.75} />
                <span>{t("voterArea.navResults")}</span>
              </Link>
            </>
          )}

          {user?.role === "approver" && (
            <>
              <Link to="/approver" className={`vv-sidebar-link ${location.pathname === "/approver" ? "vv-sidebar-link--active" : ""}`}>
                <CheckSquare size={16} strokeWidth={1.75} />
                <span>{t("approverDashboardTitle")}</span>
              </Link>
              <Link to="/results" className={`vv-sidebar-link ${location.pathname === "/results" ? "vv-sidebar-link--active" : ""}`}>
                <BarChart3 size={16} strokeWidth={1.75} />
                <span>{t("voterArea.navResults")}</span>
              </Link>
            </>
          )}

          <Link to="/help" className={`vv-sidebar-link ${location.pathname === "/help" ? "vv-sidebar-link--active" : ""}`}>
            <HelpCircle size={16} strokeWidth={1.75} />
            <span>{t("navHelp")}</span>
          </Link>
        </aside>

        <main id="main-content" className={`vv-main ${isAdminRoute ? "vv-main--wide" : ""}`}>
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

      <ChatWidget />
    </div>
  );
}
