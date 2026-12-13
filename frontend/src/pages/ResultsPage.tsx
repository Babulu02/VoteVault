import { useEffect, useState } from "react";
import { CheckCircle2, ExternalLink, RefreshCw, ShieldCheck, XCircle } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Alert, Badge, Button, Card } from "../components/ui";
import { getReadOnlyEVotingContract } from "../services/web3";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
const EXPLORER_TX_BASE = import.meta.env.VITE_BLOCK_EXPLORER_TX_URL || "";

interface PublicPosition {
  id: number;
  onchain_position_id: number;
  name: string;
  candidates: string[];
  tally_counts: number[] | null;
  tally_hash: string | null;
}

interface PublicElectionResult {
  id: number;
  onchain_id: number;
  title: string;
  state: string;
  winner_candidate_index: number | null;
  winner_name: string | null;
  is_majority: boolean | null;
  is_tie: boolean;
  tie_break_method: string | null;
  tie_break_reason: string | null;
  tally_hash: string | null;
  publish_tx_hash: string | null;
  published_at: string | null;
  end_time: string | null;
  positions: PublicPosition[];
}

interface VerifyStatus {
  status: "MATCH" | "MISMATCH" | "ERROR";
  onchainHash?: string;
  onchainWinnerId?: number;
  onchainIsTie?: boolean;
}

export default function ResultsPage({ contractAddress }: { contractAddress: string }) {
  const { t } = useTranslation();
  const [results, setResults] = useState<PublicElectionResult[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [verifyingId, setVerifyingId] = useState<number | null>(null);
  const [verifyMap, setVerifyMap] = useState<Record<number, VerifyStatus>>({});
  const [txDetailsOpenId, setTxDetailsOpenId] = useState<number | null>(null);

  async function loadResults() {
    setLoading(true);
    setLoadError(false);
    try {
      const res = await fetch(`${API_BASE}/api/election/public-results`);
      if (!res.ok) {
        setLoadError(true);
        return;
      }
      const data = await res.json();
      setResults(Array.isArray(data) ? data : []);
    } catch {
      setLoadError(true);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadResults();
  }, []);

  async function verifyOnChain(election: PublicElectionResult) {
    setVerifyingId(election.id);
    try {
      if (!contractAddress) {
        setVerifyMap((prev) => ({ ...prev, [election.id]: { status: "ERROR" } }));
        return;
      }
      const contract = getReadOnlyEVotingContract(contractAddress);
      const chainData = await contract.elections(election.onchain_id);
      const onchainHash = String(chainData.tallyHash ?? chainData[7] ?? "").toLowerCase();
      const onchainWinnerId = Number(chainData.winnerId ?? chainData[8] ?? 0);
      const onchainIsTie = Boolean(chainData.isTie ?? chainData[9] ?? false);
      const resultPublished = Boolean(chainData.resultPublished ?? chainData[10] ?? false);

      const storedHash = (election.tally_hash || "").toLowerCase();
      const hashMatches = Boolean(storedHash) && onchainHash === storedHash;
      const tieMatches = onchainIsTie === Boolean(election.is_tie);
      const winnerMatches =
        onchainIsTie || election.winner_candidate_index === null
          ? true
          : onchainWinnerId === Number(election.winner_candidate_index);

      setVerifyMap((prev) => ({
        ...prev,
        [election.id]: {
          status: resultPublished && hashMatches && tieMatches && winnerMatches ? "MATCH" : "MISMATCH",
          onchainHash,
          onchainWinnerId,
          onchainIsTie,
        },
      }));
    } catch {
      setVerifyMap((prev) => ({ ...prev, [election.id]: { status: "ERROR" } }));
    } finally {
      setVerifyingId(null);
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-4)" }}>
      <Card
        title={t("publicResultsTitle")}
        headerRight={
          <Button variant="secondary" size="sm" onClick={() => void loadResults()}>
            <RefreshCw size={16} strokeWidth={1.75} />
            <span>{t("refresh")}</span>
          </Button>
        }
      >
        <p style={{ color: "var(--text-muted)", fontSize: "var(--text-sm)", marginTop: 0 }}>
          {t("publicResultsDesc")}
        </p>

        {loadError && (
          <Alert variant="error" style={{ marginBottom: "var(--space-3)" }}>
            {t("publicResultsLoadError")}
          </Alert>
        )}

        {loading ? (
          <p style={{ color: "var(--text-muted)" }}>{t("loadingText")}</p>
        ) : results.length === 0 ? (
          <Alert variant="info">{t("noPublishedResults")}</Alert>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-4)" }}>
            {results.map((el) => {
              const verification = verifyMap[el.id];
              const displayTime = el.published_at || el.end_time;
              return (
                <Card key={el.id} style={{ background: "var(--surface-2)" }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "var(--space-3)", flexWrap: "wrap" }}>
                    <div>
                      <h3 style={{ margin: "0 0 var(--space-1)" }}>{el.title}</h3>
                      {displayTime && (
                        <div style={{ fontSize: "var(--text-xs)", color: "var(--text-muted)" }}>
                          {t("publishedTimeLabel")}: {new Date(displayTime).toLocaleString()}
                        </div>
                      )}
                    </div>
                    <div style={{ display: "flex", gap: "var(--space-2)", alignItems: "center", flexWrap: "wrap" }}>
                      <Badge variant={el.state === "TIE" ? "warning" : "success"}>{el.state}</Badge>
                      {el.state === "Tallied" && el.is_majority !== null && (
                        <Badge variant={el.is_majority ? "info" : "neutral"}>
                          {el.is_majority ? t("majorityLabel") : t("pluralityLabel")}
                        </Badge>
                      )}
                    </div>
                  </div>

                  {el.winner_name && (
                    <div style={{ marginTop: "var(--space-3)", fontSize: "var(--text-base)" }}>
                      <strong>{t("winnerPrefix")}:</strong> {el.winner_name}
                    </div>
                  )}

                  {el.tie_break_method && (
                    <div style={{ marginTop: "var(--space-2)", fontSize: "var(--text-xs)", color: "var(--text-muted)" }}>
                      {t("tieBreakSummary", { method: el.tie_break_method, reason: el.tie_break_reason || "-" })}
                    </div>
                  )}

                  {el.positions.map((pos) => (
                    <div key={pos.id} style={{ marginTop: "var(--space-3)" }}>
                      <div style={{ fontWeight: 600, fontSize: "var(--text-sm)", marginBottom: "var(--space-2)" }}>
                        {pos.name}
                      </div>
                      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))", gap: "var(--space-2)" }}>
                        {pos.candidates.map((cand, idx) => (
                          <div
                            key={cand}
                            style={{
                              padding: "var(--space-3)",
                              borderRadius: "var(--radius-control)",
                              border: "1px solid var(--border)",
                              background: "var(--surface)",
                              display: "flex",
                              justifyContent: "space-between",
                              alignItems: "center",
                            }}
                          >
                            <span>{cand}</span>
                            <strong>{pos.tally_counts ? pos.tally_counts[idx] ?? 0 : "-"}</strong>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}

                  <div style={{ marginTop: "var(--space-3)", fontSize: "var(--text-xs)", color: "var(--text-muted)", display: "flex", flexDirection: "column", gap: "0.25rem" }}>
                    <div>
                      <strong>{t("tallyHashLabel")}:</strong> <code>{el.tally_hash || "-"}</code>
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: "var(--space-2)", flexWrap: "wrap" }}>
                      <strong>{t("txHashLabel")}:</strong>{" "}
                      <code>{el.publish_tx_hash || t("pendingChainPublish")}</code>
                      {el.publish_tx_hash && (
                        EXPLORER_TX_BASE ? (
                          <a
                            href={`${EXPLORER_TX_BASE}${el.publish_tx_hash}`}
                            target="_blank"
                            rel="noreferrer"
                            style={{ display: "inline-flex", alignItems: "center", gap: 4, color: "var(--primary)" }}
                          >
                            <span>{t("viewTxDetails")}</span>
                            <ExternalLink size={12} />
                          </a>
                        ) : (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setTxDetailsOpenId(txDetailsOpenId === el.id ? null : el.id)}
                          >
                            {t("viewTxDetails")}
                          </Button>
                        )
                      )}
                    </div>
                  </div>

                  {txDetailsOpenId === el.id && el.publish_tx_hash && (
                    <Alert variant="info" style={{ marginTop: "var(--space-2)" }}>
                      <div><strong>{t("txHashLabel")}:</strong> <code>{el.publish_tx_hash}</code></div>
                      <div><strong>{t("tallyHashLabel")}:</strong> <code>{el.tally_hash || "-"}</code></div>
                    </Alert>
                  )}

                  <div style={{ marginTop: "var(--space-4)", display: "flex", alignItems: "center", gap: "var(--space-3)", flexWrap: "wrap" }}>
                    <Button
                      size="sm"
                      variant="secondary"
                      loading={verifyingId === el.id}
                      onClick={() => void verifyOnChain(el)}
                    >
                      <ShieldCheck size={16} strokeWidth={1.75} />
                      <span>{t("verifyOnChainBtn")}</span>
                    </Button>

                    {verification?.status === "MATCH" && (
                      <Badge variant="success">
                        <CheckCircle2 size={14} style={{ marginRight: 4 }} />
                        {t("verifyMatchLabel")}
                      </Badge>
                    )}
                    {verification?.status === "MISMATCH" && (
                      <Badge variant="danger">
                        <XCircle size={14} style={{ marginRight: 4 }} />
                        {t("verifyMismatchLabel")}
                      </Badge>
                    )}
                    {verification?.status === "ERROR" && (
                      <span style={{ fontSize: "var(--text-xs)", color: "var(--danger)" }}>
                        {t("verifyChainUnavailable")}
                      </span>
                    )}
                  </div>
                </Card>
              );
            })}
          </div>
        )}
      </Card>
    </div>
  );
}
