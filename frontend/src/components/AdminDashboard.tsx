import { useCallback, useEffect, useState } from "react";
import { RefreshCw, ShieldCheck, Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useConfig } from "../context/ConfigContext";
import { decodeContractError, getEVotingContract } from "../services/web3";
import { useSession } from "../context/SessionContext";
import { Alert, Badge, Button, Card, Input, Table } from "./ui";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

interface OverviewData {
  registered_voters_count: number;
  votes_cast_count: number;
  voters: Array<{
    voter_id: string;
    voter_commitment: string;
    face_verified: boolean;
    otp_verified: boolean;
    face_locked: boolean;
    otp_fallback_triggered: boolean;
  }>;
  audit_logs: Array<{
    id: number;
    voter_id: string | null;
    action: string;
    result: string;
    reason: string | null;
    timestamp: string;
  }>;
}

interface ElectionSummary {
  id: number;
  onchain_id: number;
  title: string;
  state: string;
  votes_cast?: number;
  end_time?: string | null;
  duration_seconds?: number | null;
  counts?: number[] | null;
  winner_name?: string | null;
  is_majority?: boolean | null;
  is_tie?: boolean;
  tally_hash?: string | null;
  tx_hash?: string | null;
  positions: Array<{
    id: number;
    name: string;
    candidates: string[];
  }>;
}

interface VoterListRow {
  voter_id: string;
  full_name: string;
}

function formatRemaining(endTimeIso: string | null | undefined, nowMs: number): string {
  if (!endTimeIso) return "--:--:--";
  const diff = Math.max(0, Math.floor((new Date(endTimeIso).getTime() - nowMs) / 1000));
  const h = Math.floor(diff / 3600);
  const m = Math.floor((diff % 3600) / 60);
  const s = diff % 60;
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export default function AdminDashboard({ contractAddress }: { contractAddress: string }) {
  const { t } = useTranslation();
  const { inMemoryToken } = useSession();
  const cfg = useConfig();
  const activeContractAddress = contractAddress || cfg.contractAddress;

  const [section, setSection] = useState<"dashboard" | "voters" | "audit">("dashboard");
  const [nonceSyncTarget, setNonceSyncTarget] = useState<number | null>(null);
  const [title, setTitle] = useState("");
  const [posName, setPosName] = useState("");
  const [candidatesCsv, setCandidatesCsv] = useState("");
  const [hours, setHours] = useState("0");
  const [minutes, setMinutes] = useState("5");
  const [seconds, setSeconds] = useState("0");

  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [elections, setElections] = useState<ElectionSummary[]>([]);
  const [filter, setFilter] = useState<"ALL" | "SUCCESS" | "FAILURE" | "FALLBACK">("ALL");
  const [adminMsg, setAdminMsg] = useState<{ variant: "info" | "success" | "error"; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [nowMs, setNowMs] = useState(() => Date.now());

  // Close early state
  const [closingId, setClosingId] = useState<number | null>(null);
  const [closeReason, setCloseReason] = useState("");

  // Tie-break state
  const [tieElectionId, setTieElectionId] = useState<number | null>(null);
  const [tieWinnerIdx, setTieWinnerIdx] = useState("0");
  const [tieMethod, setTieMethod] = useState("draw_lots");
  const [tieReason, setTieReason] = useState("");

  // Registered voters state (Voter ID + Name only)
  const [voterSearch, setVoterSearch] = useState("");
  const [voterPage, setVoterPage] = useState(1);
  const [votersList, setVotersList] = useState<VoterListRow[]>([]);
  const [votersTotal, setVotersTotal] = useState(0);

  // Audit integrity state
  const [integrityResult, setIntegrityResult] = useState<{
    valid: boolean;
    checked_rows: number;
    broken_row_id: number | null;
    reason?: string | null;
  } | null>(null);

  const authHeaders = useCallback((): Record<string, string> => {
    const h: Record<string, string> = { "Content-Type": "application/json" };
    if (inMemoryToken) {
      h.Authorization = `Bearer ${inMemoryToken}`;
    }
    return h;
  }, [inMemoryToken]);

  const loadOverview = useCallback(async () => {
    const [ovRes, elRes] = await Promise.all([
      fetch(`${API_BASE}/api/election/admin/overview`, { credentials: "include", headers: authHeaders() }),
      fetch(`${API_BASE}/api/election/list?include_stale=true`, { credentials: "include" }),
    ]);
    if (ovRes.ok) setOverview(await ovRes.json());
    if (elRes.ok) setElections(await elRes.json());
  }, [authHeaders]);

  const loadVoters = useCallback(async (searchTerm: string, pageNum: number) => {
    const params = new URLSearchParams({
      search: searchTerm,
      page: String(pageNum),
      page_size: "10",
    });
    const res = await fetch(`${API_BASE}/api/election/admin/voters?${params.toString()}`, {
      credentials: "include",
      headers: authHeaders(),
    });
    if (res.ok) {
      const data = await res.json();
      setVotersList(data.voters || []);
      setVotersTotal(data.total || 0);
    }
  }, [authHeaders]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  useEffect(() => {
    if (section === "voters") {
      void loadVoters(voterSearch, voterPage);
    }
  }, [section, voterSearch, voterPage, loadVoters]);

  useEffect(() => {
    const timer = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  async function createAndOpenElection() {
    const totalSeconds =
      (parseInt(hours || "0", 10) || 0) * 3600 +
      (parseInt(minutes || "0", 10) || 0) * 60 +
      (parseInt(seconds || "0", 10) || 0);

    if (!title.trim() || !posName.trim()) {
      setAdminMsg({ variant: "error", text: t("electionFieldsRequired") });
      return;
    }
    const cands = candidatesCsv.split(",").map((s) => s.trim()).filter(Boolean);
    if (cands.length < 2) {
      setAdminMsg({ variant: "error", text: t("electionMinCandidates") });
      return;
    }
    if (totalSeconds <= 0) {
      setAdminMsg({ variant: "error", text: t("electionDurationPositive") });
      return;
    }

    setBusy(true);
    setAdminMsg(null);
    setNonceSyncTarget(null);
    try {
      let onchainId = 1;
      if (activeContractAddress) {
        const contract = await getEVotingContract(activeContractAddress);
        setAdminMsg({ variant: "info", text: t("adminChainStep1") });
        await (await contract.createElection(title.trim())).wait();
        onchainId = Number(await contract.electionCount());
        setAdminMsg({ variant: "info", text: t("adminChainStep2") });
        await (await contract.addPosition(onchainId, posName.trim())).wait();
        for (const c of cands) {
          await (await contract.addCandidate(onchainId, 1, c)).wait();
        }
        if (overview?.voters?.length) {
          setAdminMsg({ variant: "info", text: t("adminChainStep3", { count: overview.voters.length }) });
          await (
            await contract.registerVotersBatch(
              onchainId,
              overview.voters.map((v) => v.voter_commitment)
            )
          ).wait();
        }
        setAdminMsg({ variant: "info", text: t("adminChainStep4") });
        await (await contract.openVoting(onchainId, totalSeconds)).wait();
      }

      const eRes = await fetch(`${API_BASE}/api/election/create`, {
        method: "POST",
        credentials: "include",
        headers: authHeaders(),
        body: JSON.stringify({ title: title.trim(), onchain_id: onchainId }),
      });
      if (!eRes.ok) {
        setAdminMsg({ variant: "error", text: t("adminActionFailed") });
        return;
      }
      const el = await eRes.json();

      const pRes = await fetch(`${API_BASE}/api/election/${el.id}/positions`, {
        method: "POST",
        credentials: "include",
        headers: authHeaders(),
        body: JSON.stringify({
          name: posName.trim(),
          onchain_position_id: 1,
          candidates: cands,
        }),
      });
      if (!pRes.ok) {
        setAdminMsg({ variant: "error", text: t("adminActionFailed") });
        return;
      }

      const openRes = await fetch(`${API_BASE}/api/election/${el.id}/open`, {
        method: "POST",
        credentials: "include",
        headers: authHeaders(),
        body: JSON.stringify({ duration_seconds: totalSeconds }),
      });
      if (!openRes.ok) {
        setAdminMsg({ variant: "error", text: t("adminDurationInvalid") });
        return;
      }

      setAdminMsg({ variant: "success", text: t("electionCreatedMsg", { id: el.id }) });
      setTitle("");
      setPosName("");
      setCandidatesCsv("");
      await loadOverview();
    } catch (err) {
      const msg = decodeContractError(err, t);
      const e = err as { message?: string; shortMessage?: string; info?: { error?: { message?: string } }; error?: { message?: string } };
      const rawErr = [e?.info?.error?.message, e?.error?.message, e?.shortMessage, e?.message].filter(Boolean).join(" ");
      const m = rawErr.match(/Expected nonce to be \d+ but got (\d+)/i);
      if (m) {
        setNonceSyncTarget(Number(m[1]));
      }
      setAdminMsg({
        variant: "error",
        text: msg,
      });
    } finally {
      setBusy(false);
    }
  }

  async function syncHardhatNonce() {
    try {
      if (!window.ethereum) return;
      const accounts = (await window.ethereum.request({ method: "eth_accounts" })) as string[];
      const addr = accounts?.[0];
      if (!addr || nonceSyncTarget === null) return;
      const res = await fetch(`${API_BASE}/api/session/dev-sync-nonce`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ address: addr, nonce: nonceSyncTarget }),
      });
      if (res.ok) {
        setNonceSyncTarget(null);
        setAdminMsg({ variant: "success", text: `Synced local Hardhat nonce to ${nonceSyncTarget}. You can retry now.` });
      } else {
        setAdminMsg({ variant: "error", text: t("adminActionFailed") });
      }
    } catch {
      setAdminMsg({ variant: "error", text: t("adminActionFailed") });
    }
  }

  async function handleDeleteVoter(voterId: string) {
    setAdminMsg(null);
    try {
      const res = await fetch(`${API_BASE}/api/election/admin/voters/${encodeURIComponent(voterId)}`, {
        method: "DELETE",
        credentials: "include",
        headers: authHeaders(),
      });
      if (!res.ok) {
        setAdminMsg({ variant: "error", text: t("adminActionFailed") });
        return;
      }
      await Promise.all([loadVoters(voterSearch, voterPage), loadOverview()]);
    } catch {
      setAdminMsg({ variant: "error", text: t("adminActionFailed") });
    }
  }

  async function handleCloseEarly(electionId: number, onchainId: number) {
    if (closeReason.trim().length < 3) {
      setAdminMsg({ variant: "error", text: t("closeEarlyReasonRequired") });
      return;
    }
    setBusy(true);
    setAdminMsg(null);
    try {
      if (contractAddress) {
        const contract = await getEVotingContract(contractAddress);
        await (await contract.closeVoting(onchainId)).wait();
      }
      const res = await fetch(`${API_BASE}/api/election/${electionId}/close-early`, {
        method: "POST",
        credentials: "include",
        headers: authHeaders(),
        body: JSON.stringify({ reason: closeReason.trim() }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setAdminMsg({ variant: "error", text: t("adminActionFailed") });
        return;
      }
      setClosingId(null);
      setCloseReason("");
      setAdminMsg({
        variant: "success",
        text: data.is_tie
          ? t("electionTieDetected")
          : t("tallyPublishedMsg", { counts: JSON.stringify(data.counts || []), hash: data.tally_hash || "" }),
      });
      await loadOverview();
    } catch (err) {
      setAdminMsg({ variant: "error", text: decodeContractError(err, t) });
    } finally {
      setBusy(false);
    }
  }

  async function handleTieBreak(electionId: number) {
    if (tieReason.trim().length < 3 || tieMethod.trim().length < 2) {
      setAdminMsg({ variant: "error", text: t("tieBreakFieldsRequired") });
      return;
    }
    setBusy(true);
    setAdminMsg(null);
    try {
      const res = await fetch(`${API_BASE}/api/election/${electionId}/tie-break`, {
        method: "POST",
        credentials: "include",
        headers: authHeaders(),
        body: JSON.stringify({
          winner_candidate_index: parseInt(tieWinnerIdx, 10) || 0,
          method: tieMethod.trim(),
          reason: tieReason.trim(),
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setAdminMsg({ variant: "error", text: t("adminActionFailed") });
        return;
      }
      setTieElectionId(null);
      setTieReason("");
      setAdminMsg({
        variant: "success",
        text: t("tieBreakRecordedMsg", { winner: data.winner_name || "" }),
      });
      await loadOverview();
    } catch {
      setAdminMsg({ variant: "error", text: t("adminActionFailed") });
    } finally {
      setBusy(false);
    }
  }

  async function verifyAuditIntegrity() {
    setAdminMsg(null);
    try {
      const res = await fetch(`${API_BASE}/api/audit/verify`, {
        credentials: "include",
        headers: authHeaders(),
      });
      if (!res.ok) {
        setAdminMsg({ variant: "error", text: t("adminActionFailed") });
        return;
      }
      setIntegrityResult(await res.json());
    } catch {
      setAdminMsg({ variant: "error", text: t("adminActionFailed") });
    }
  }

  const openElection = elections.find((e) => e.state === "Open");
  const fallbackCount = overview?.voters.filter((v) => v.otp_fallback_triggered).length ?? 0;
  const filteredLogs = (overview?.audit_logs ?? []).filter((log) => {
    if (filter === "ALL") return true;
    if (filter === "FALLBACK") return log.action.includes("FALLBACK") || log.result === "FALLBACK_TRIGGERED";
    return log.result === filter;
  });

  return (
    <div>
      {/* 3-section Admin Navbar */}
      <div style={{ display: "flex", gap: "var(--space-2)", flexWrap: "wrap", marginBottom: "var(--space-4)" }}>
        <Button variant={section === "voters" ? "primary" : "secondary"} onClick={() => setSection("voters")}>
          {t("adminNavVoters")}
        </Button>
        <Button variant={section === "dashboard" ? "primary" : "secondary"} onClick={() => setSection("dashboard")}>
          {t("adminNavDashboard")}
        </Button>
        <Button variant={section === "audit" ? "primary" : "secondary"} onClick={() => setSection("audit")}>
          {t("adminNavAuditLogs")}
        </Button>
      </div>

      {section === "dashboard" && (
        <>
          {overview && (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: "var(--space-4)", marginBottom: "var(--space-4)" }}>
              <Card>
                <div style={{ fontSize: "var(--text-sm)", color: "var(--text-muted)" }}>{t("registeredVoters")}</div>
                <div style={{ fontSize: "var(--text-3xl)", fontWeight: 700 }}>{overview.registered_voters_count}</div>
              </Card>
              <Card>
                <div style={{ fontSize: "var(--text-sm)", color: "var(--text-muted)" }}>{t("votesCast")}</div>
                <div style={{ fontSize: "var(--text-3xl)", fontWeight: 700, color: "var(--success)" }}>{overview.votes_cast_count}</div>
              </Card>
              <Card>
                <div style={{ fontSize: "var(--text-sm)", color: "var(--text-muted)" }}>{t("fallbackLoginsStat")}</div>
                <div style={{ fontSize: "var(--text-3xl)", fontWeight: 700, color: "var(--warning)" }}>{fallbackCount}</div>
              </Card>
              <Card>
                <div style={{ fontSize: "var(--text-sm)", color: "var(--text-muted)" }}>{t("timeRemainingLabel")}</div>
                <div style={{ fontSize: "var(--text-3xl)", fontWeight: 700 }}>
                  {openElection ? formatRemaining(openElection.end_time, nowMs) : "--:--:--"}
                </div>
              </Card>
            </div>
          )}

          <Card
            title={t("adminTitle")}
            headerRight={
              <Button variant="secondary" size="sm" onClick={() => void loadOverview()}>
                <RefreshCw size={16} strokeWidth={1.75} />
                <span>{t("refresh")}</span>
              </Button>
            }
          >
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "var(--space-3)", marginBottom: "var(--space-3)" }}>
              <Input
                label={t("electionTitleLabel")}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder={t("electionTitlePlaceholder")}
              />
              <Input
                label={t("positionLabel")}
                value={posName}
                onChange={(e) => setPosName(e.target.value)}
                placeholder={t("positionPlaceholder")}
              />
              <Input
                label={t("candidatesLabel")}
                value={candidatesCsv}
                onChange={(e) => setCandidatesCsv(e.target.value)}
                placeholder={t("candidatesPlaceholder")}
              />
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))", gap: "var(--space-3)", marginBottom: "var(--space-4)", maxWidth: 420 }}>
              <Input
                label={t("hoursLabel")}
                type="number"
                min={0}
                value={hours}
                onChange={(e) => setHours(e.target.value)}
                placeholder="0"
              />
              <Input
                label={t("minutesLabel")}
                type="number"
                min={0}
                value={minutes}
                onChange={(e) => setMinutes(e.target.value)}
                placeholder="5"
              />
              <Input
                label={t("secondsLabel")}
                type="number"
                min={0}
                value={seconds}
                onChange={(e) => setSeconds(e.target.value)}
                placeholder="0"
              />
            </div>

            <div style={{ display: "flex", gap: "var(--space-3)", flexWrap: "wrap", marginBottom: "var(--space-4)" }}>
              <Button onClick={() => void createAndOpenElection()} loading={busy}>
                {t("openElectionBtn")}
              </Button>
            </div>

            {adminMsg && (
              <Alert variant={adminMsg.variant} style={{ marginBottom: "var(--space-4)" }}>
                <div>{adminMsg.text}</div>
                {nonceSyncTarget !== null && (
                  <div style={{ marginTop: "var(--space-2)" }}>
                    <Button size="sm" variant="secondary" onClick={() => void syncHardhatNonce()}>
                      Sync Hardhat Nonce ({nonceSyncTarget})
                    </Button>
                  </div>
                )}
              </Alert>
            )}

            <h3 style={{ marginTop: 0, marginBottom: "var(--space-3)" }}>{t("electionsHeading")}</h3>
            {elections.length === 0 ? (
              <Alert variant="info">{t("noElectionsYet")}</Alert>
            ) : (
              <Table
                zebra
                headers={[t("idCol"), t("titleCol"), t("positionsCol"), t("statusCol"), t("votesCast"), t("actionsLabel")]}
                rows={elections.map((e) => [
                  `#${e.id}`,
                  e.title,
                  e.positions.map((p) => `${p.name} (${p.candidates.join(", ")})`).join("; ") || "-",
                  <div key={`st-${e.id}`} style={{ display: "flex", flexDirection: "column", gap: "0.25rem" }}>
                    <Badge
                      variant={
                        e.state === "Open"
                          ? "success"
                          : e.state === "TIE"
                          ? "warning"
                          : e.state === "Tallied"
                          ? "info"
                          : "neutral"
                      }
                    >
                      {e.state}
                    </Badge>
                    {e.state === "Open" && (
                      <span style={{ fontSize: "var(--text-xs)", color: "var(--text-muted)" }}>
                        {formatRemaining(e.end_time, nowMs)}
                      </span>
                    )}
                    {e.state === "Tallied" && e.winner_name && (
                      <span style={{ fontSize: "var(--text-xs)" }}>
                        {t("winnerPrefix")}: <strong>{e.winner_name}</strong>{" "}
                        {e.is_majority ? `(${t("majorityLabel")})` : `(${t("pluralityLabel")})`}
                      </span>
                    )}
                  </div>,
                  String(e.votes_cast ?? 0),
                  <div key={`act-${e.id}`}>
                    {e.state === "Open" && (
                      <>
                        <Button size="sm" variant="danger" onClick={() => setClosingId(e.id)}>
                          {t("closeEarlyBtn")}
                        </Button>
                        {closingId === e.id && (
                          <div style={{ marginTop: "var(--space-2)", display: "flex", gap: "var(--space-2)", flexWrap: "wrap", alignItems: "flex-end" }}>
                            <Input
                              label={t("closeReasonLabel")}
                              value={closeReason}
                              onChange={(ev) => setCloseReason(ev.target.value)}
                              placeholder={t("closeReasonPlaceholder")}
                            />
                            <Button size="sm" variant="danger" loading={busy} onClick={() => void handleCloseEarly(e.id, e.onchain_id)}>
                              {t("confirmCloseBtn")}
                            </Button>
                            <Button size="sm" variant="secondary" onClick={() => setClosingId(null)}>
                              {t("cancelBtn")}
                            </Button>
                          </div>
                        )}
                      </>
                    )}
                    {e.state === "STALE" && (
                      <span style={{ fontSize: "var(--text-xs)", color: "var(--color-danger-600)" }}>
                        {t("staleElectionNote")}
                      </span>
                    )}
                    {e.state === "TIE" && (
                      <>
                        <Button size="sm" variant="primary" onClick={() => setTieElectionId(e.id)}>
                          {t("recordTieBreakBtn")}
                        </Button>
                        {tieElectionId === e.id && e.positions[0] && (
                          <div style={{ marginTop: "var(--space-2)", display: "flex", flexDirection: "column", gap: "var(--space-2)" }}>
                            <label style={{ fontSize: "var(--text-xs)" }}>
                              {t("tieWinnerSelectLabel")}
                              <select
                                value={tieWinnerIdx}
                                onChange={(ev) => setTieWinnerIdx(ev.target.value)}
                                style={{ display: "block", marginTop: 4, padding: "0.4rem" }}
                              >
                                {e.positions[0].candidates.map((cand, idx) => (
                                  <option key={cand} value={String(idx)}>
                                    {cand}
                                  </option>
                                ))}
                              </select>
                            </label>
                            <Input
                              label={t("tieMethodLabel")}
                              value={tieMethod}
                              onChange={(ev) => setTieMethod(ev.target.value)}
                              placeholder={t("tieMethodPlaceholder")}
                            />
                            <Input
                              label={t("tieReasonLabel")}
                              value={tieReason}
                              onChange={(ev) => setTieReason(ev.target.value)}
                              placeholder={t("tieReasonPlaceholder")}
                            />
                            <div style={{ display: "flex", gap: "var(--space-2)" }}>
                              <Button size="sm" loading={busy} onClick={() => void handleTieBreak(e.id)}>
                                {t("submitTieBreakBtn")}
                              </Button>
                              <Button size="sm" variant="secondary" onClick={() => setTieElectionId(null)}>
                                {t("cancelBtn")}
                              </Button>
                            </div>
                          </div>
                        )}
                      </>
                    )}
                  </div>,
                ])}
              />
            )}
          </Card>
        </>
      )}

      {section === "voters" && (
        <Card title={t("adminNavVoters")}>
          <div style={{ display: "flex", gap: "var(--space-3)", alignItems: "flex-end", marginBottom: "var(--space-4)", flexWrap: "wrap" }}>
            <Input
              label={t("searchVotersLabel")}
              value={voterSearch}
              onChange={(e) => {
                setVoterSearch(e.target.value);
                setVoterPage(1);
              }}
              placeholder={t("searchVotersPlaceholder")}
            />
            <Button variant="secondary" size="sm" onClick={() => void loadVoters(voterSearch, voterPage)}>
              {t("refresh")}
            </Button>
          </div>
          <Table
            zebra
            headers={[t("voterIdLabel"), t("fullNameLabel"), t("actionsLabel")]}
            rows={votersList.map((v) => [
              v.voter_id,
              v.full_name,
              <Button
                key={`del-${v.voter_id}`}
                size="sm"
                variant="danger"
                aria-label={`Delete ${v.voter_id}`}
                onClick={() => void handleDeleteVoter(v.voter_id)}
              >
                <Trash2 size={15} strokeWidth={1.75} />
              </Button>,
            ])}
          />
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: "var(--space-3)" }}>
            <span style={{ fontSize: "var(--text-sm)", color: "var(--text-muted)" }}>
              {t("totalVotersCount", { count: votersTotal })}
            </span>
            <div style={{ display: "flex", gap: "var(--space-2)" }}>
              <Button size="sm" variant="secondary" disabled={voterPage <= 1} onClick={() => setVoterPage((p) => Math.max(1, p - 1))}>
                {t("prevPageBtn")}
              </Button>
              <Button size="sm" variant="secondary" disabled={voterPage * 10 >= votersTotal} onClick={() => setVoterPage((p) => p + 1)}>
                {t("nextPageBtn")}
              </Button>
            </div>
          </div>
        </Card>
      )}

      {section === "audit" && (
        <Card
          title={t("auditLogTitle")}
          headerRight={
            <Button size="sm" variant="secondary" onClick={() => void verifyAuditIntegrity()}>
              <ShieldCheck size={16} strokeWidth={1.75} />
              <span>{t("verifyLogIntegrityBtn")}</span>
            </Button>
          }
        >
          {integrityResult && (
            <Alert variant={integrityResult.valid ? "success" : "error"} style={{ marginBottom: "var(--space-3)" }}>
              {integrityResult.valid
                ? t("auditIntegrityValid", { count: integrityResult.checked_rows })
                : t("auditIntegrityBroken", { id: integrityResult.broken_row_id ?? "?" })}
            </Alert>
          )}

          <div style={{ display: "flex", gap: "var(--space-2)", flexWrap: "wrap", marginBottom: "var(--space-3)" }}>
            {(["ALL", "SUCCESS", "FAILURE", "FALLBACK"] as const).map((f) => (
              <Button key={f} size="sm" variant={filter === f ? "primary" : "secondary"} onClick={() => setFilter(f)}>
                {f}
              </Button>
            ))}
          </div>

          <Table
            zebra
            headers={[t("timeCol"), t("voterCol"), t("actionCol"), t("statusCol"), t("detailsCol")]}
            rows={filteredLogs.map((log) => [
              new Date(log.timestamp).toLocaleTimeString(),
              log.voter_id || "-",
              log.action,
              <Badge
                key={log.id}
                variant={log.result === "SUCCESS" ? "success" : log.result === "FAILURE" ? "danger" : "warning"}
              >
                {log.result}
              </Badge>,
              log.reason || "-",
            ])}
          />
        </Card>
      )}
    </div>
  );
}
