import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Alert, Badge, Button, Card, Input } from "../components/ui";
import { useSession } from "../context/SessionContext";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

interface PendingAdmin {
  id: number;
  username: string;
  full_name: string;
  email: string;
  aadhaar_last4: string;
  status: string;
  created_at: string;
}

export default function ApproverPage() {
  const { t } = useTranslation();
  const { inMemoryToken } = useSession();

  const [pending, setPending] = useState<PendingAdmin[]>([]);
  const [loading, setLoading] = useState(true);
  const [rejectingId, setRejectingId] = useState<number | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [busyId, setBusyId] = useState<number | null>(null);
  const [status, setStatus] = useState<{ variant: "success" | "error" | "info"; text: string } | null>(null);

  const authHeaders = useCallback((): Record<string, string> => {
    const h: Record<string, string> = { "Content-Type": "application/json" };
    if (inMemoryToken) {
      h.Authorization = `Bearer ${inMemoryToken}`;
    }
    return h;
  }, [inMemoryToken]);

  const loadPending = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/approver/pending-admins`, {
        credentials: "include",
        headers: authHeaders(),
      });
      if (!res.ok) {
        setStatus({ variant: "error", text: t("approverLoadError") });
        setLoading(false);
        return;
      }
      const data = await res.json();
      setPending(Array.isArray(data) ? data : []);
    } catch {
      setStatus({ variant: "error", text: t("approverLoadError") });
    } finally {
      setLoading(false);
    }
  }, [authHeaders, t]);

  useEffect(() => {
    void loadPending();
  }, [loadPending]);

  async function handleApprove(adminId: number) {
    setStatus(null);
    setBusyId(adminId);
    try {
      const res = await fetch(`${API_BASE}/api/approver/admins/${adminId}/approve`, {
        method: "POST",
        credentials: "include",
        headers: authHeaders(),
      });
      if (!res.ok) {
        setStatus({ variant: "error", text: t("approverActionError") });
        return;
      }
      setStatus({ variant: "success", text: t("approverApprovedMsg") });
      await loadPending();
    } catch {
      setStatus({ variant: "error", text: t("approverActionError") });
    } finally {
      setBusyId(null);
    }
  }

  async function handleRejectSubmit(adminId: number) {
    if (rejectReason.trim().length < 3) {
      setStatus({ variant: "error", text: t("approverRejectReasonRequired") });
      return;
    }
    setStatus(null);
    setBusyId(adminId);
    try {
      const res = await fetch(`${API_BASE}/api/approver/admins/${adminId}/reject`, {
        method: "POST",
        credentials: "include",
        headers: authHeaders(),
        body: JSON.stringify({ reason: rejectReason.trim() }),
      });
      if (!res.ok) {
        setStatus({ variant: "error", text: t("approverActionError") });
        return;
      }
      setRejectingId(null);
      setRejectReason("");
      setStatus({ variant: "info", text: t("approverRejectedMsg") });
      await loadPending();
    } catch {
      setStatus({ variant: "error", text: t("approverActionError") });
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-5)" }}>
      <Card
        title={t("approverDashboardTitle")}
        headerRight={
          <Button variant="secondary" size="sm" onClick={() => void loadPending()}>
            {t("refresh")}
          </Button>
        }
      >
        <p style={{ color: "var(--color-text-muted)", fontSize: "var(--text-sm)", marginTop: 0 }}>
          {t("approverDashboardDesc")}
        </p>

        {status && (
          <Alert variant={status.variant} style={{ marginBottom: "var(--space-3)" }}>
            {status.text}
          </Alert>
        )}

        {loading ? (
          <p style={{ color: "var(--color-text-muted)" }}>{t("loadingText")}</p>
        ) : pending.length === 0 ? (
          <p style={{ color: "var(--color-text-muted)" }}>{t("noPendingAdmins")}</p>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table className="vv-table">
              <thead>
                <tr>
                  <th>{t("usernameLabel")}</th>
                  <th>{t("fullNameLabel")}</th>
                  <th>{t("emailLabel")}</th>
                  <th>{t("aadhaarLast4Label")}</th>
                  <th>{t("submittedAtLabel")}</th>
                  <th>{t("statusLabel")}</th>
                  <th>{t("actionsLabel")}</th>
                </tr>
              </thead>
              <tbody>
                {pending.map((adm) => (
                  <tr key={adm.id}>
                    <td>
                      <code>{adm.username}</code>
                    </td>
                    <td>{adm.full_name}</td>
                    <td>{adm.email}</td>
                    <td>{`XXXX XXXX ${adm.aadhaar_last4}`}</td>
                    <td>{adm.created_at ? new Date(adm.created_at).toLocaleString() : "-"}</td>
                    <td>
                      <Badge variant="warning">{t("pendingApprovalBadge")}</Badge>
                    </td>
                    <td>
                      <div style={{ display: "flex", gap: "var(--space-2)", flexWrap: "wrap" }}>
                        <Button
                          size="sm"
                          disabled={busyId === adm.id}
                          onClick={() => void handleApprove(adm.id)}
                        >
                          {t("approveBtn")}
                        </Button>
                        <Button
                          size="sm"
                          variant="danger"
                          disabled={busyId === adm.id}
                          onClick={() => {
                            setRejectingId(adm.id);
                            setRejectReason("");
                          }}
                        >
                          {t("rejectBtn")}
                        </Button>
                      </div>
                      {rejectingId === adm.id && (
                        <div style={{ marginTop: "var(--space-2)", display: "flex", gap: "var(--space-2)", alignItems: "flex-end", flexWrap: "wrap" }}>
                          <Input
                            label={t("rejectReasonLabel")}
                            value={rejectReason}
                            onChange={(e) => setRejectReason(e.target.value)}
                            placeholder={t("rejectReasonPlaceholder")}
                          />
                          <Button
                            size="sm"
                            variant="danger"
                            disabled={busyId === adm.id}
                            onClick={() => void handleRejectSubmit(adm.id)}
                          >
                            {t("confirmRejectBtn")}
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => setRejectingId(null)}
                          >
                            {t("cancelBtn")}
                          </Button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
