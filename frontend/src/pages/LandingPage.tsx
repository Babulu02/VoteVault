import { useEffect, useState } from "react";
import { ArrowRight, CheckCircle2, KeyRound, ScanFace, ShieldCheck, UserPlus, Vote } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { Button, Card } from "../components/ui";
import { APP_NAME, BrandLogo } from "../config/brand";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

interface PublicStats {
  open_elections_count: number;
  registered_voters_count: number;
  published_results_count: number;
}

export default function LandingPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [stats, setStats] = useState<PublicStats | null>(null);

  useEffect(() => {
    fetch(`${API_BASE}/api/election/public-stats`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d) setStats(d);
      })
      .catch(() => {});
  }, []);

  const howItWorksSteps = [
    { key: "register", icon: <UserPlus size={20} strokeWidth={1.75} />, label: t("howStepRegister") },
    { key: "face", icon: <ScanFace size={20} strokeWidth={1.75} />, label: t("howStepFace") },
    { key: "otp", icon: <KeyRound size={20} strokeWidth={1.75} />, label: t("howStepOtp") },
    { key: "vote", icon: <Vote size={20} strokeWidth={1.75} />, label: t("howStepVote") },
    { key: "receipt", icon: <CheckCircle2 size={20} strokeWidth={1.75} />, label: t("howStepReceipt") },
  ];

  return (
    <div style={{ maxWidth: 880, margin: "var(--space-4) auto", display: "flex", flexDirection: "column", gap: "var(--space-5)" }}>
      <Card style={{ textAlign: "center", padding: "var(--space-8) var(--space-6)" }}>
        <div
          style={{
            display: "inline-flex",
            padding: "var(--space-3)",
            borderRadius: "var(--radius-card)",
            background: "var(--primary-soft)",
            color: "var(--primary)",
            marginBottom: "var(--space-4)",
          }}
        >
          <BrandLogo size={36} />
        </div>
        <h1 style={{ fontSize: "var(--text-3xl)", margin: "0 0 var(--space-2)" }}>{APP_NAME}</h1>
        <p style={{ color: "var(--text-muted)", fontSize: "var(--text-base)", margin: "0 auto var(--space-6)", maxWidth: 560 }}>
          {t("tagline")}
        </p>

        <div style={{ display: "flex", justifyContent: "center", gap: "var(--space-3)", flexWrap: "wrap" }}>
          <Button size="lg" onClick={() => navigate("/register")}>
            <span>{t("register.title")}</span>
            <ArrowRight size={18} strokeWidth={1.75} />
          </Button>
          <Button size="lg" variant="secondary" onClick={() => navigate("/voter")}>
            <span>{t("loginBtn")}</span>
          </Button>
          <Button size="lg" variant="ghost" onClick={() => navigate("/admin/login")}>
            <ShieldCheck size={18} strokeWidth={1.75} />
            <span>{t("entryAdmin")}</span>
          </Button>
        </div>
      </Card>

      {/* Public Aggregate Counts Only */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: "var(--space-4)" }}>
        <Card>
          <div style={{ fontSize: "var(--text-sm)", color: "var(--text-muted)" }}>{t("statOpenElections")}</div>
          <div style={{ fontSize: "var(--text-3xl)", fontWeight: 700, color: "var(--primary)" }}>
            {stats ? stats.open_elections_count : "-"}
          </div>
        </Card>
        <Card>
          <div style={{ fontSize: "var(--text-sm)", color: "var(--text-muted)" }}>{t("registeredVoters")}</div>
          <div style={{ fontSize: "var(--text-3xl)", fontWeight: 700 }}>
            {stats ? stats.registered_voters_count : "-"}
          </div>
        </Card>
        <Card>
          <div style={{ fontSize: "var(--text-sm)", color: "var(--text-muted)" }}>{t("statPublishedResults")}</div>
          <div style={{ fontSize: "var(--text-3xl)", fontWeight: 700, color: "var(--success)" }}>
            {stats ? stats.published_results_count : "-"}
          </div>
        </Card>
      </div>

      {/* How It Works */}
      <Card title={t("howItWorksTitle")}>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: "var(--space-3)" }}>
          {howItWorksSteps.map((step, idx) => (
            <div
              key={step.key}
              style={{
                padding: "var(--space-4)",
                borderRadius: "var(--radius-card)",
                border: "1px solid var(--border)",
                background: "var(--surface-2)",
                display: "flex",
                flexDirection: "column",
                gap: "var(--space-2)",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "var(--space-2)", color: "var(--primary)" }}>
                {step.icon}
                <span style={{ fontSize: "var(--text-xs)", fontWeight: 700 }}>{`${idx + 1}.`}</span>
              </div>
              <div style={{ fontSize: "var(--text-sm)", fontWeight: 600 }}>{step.label}</div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
