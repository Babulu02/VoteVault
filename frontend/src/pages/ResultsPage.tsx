import { useEffect, useState } from "react";
import { AlertTriangle, Check, CheckCircle2, Copy, ExternalLink, RefreshCw, ShieldCheck, Trophy, XCircle } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Alert, Badge, Button, Card } from "../components/ui";
import { useConfig } from "../context/ConfigContext";
import { getReadOnlyEVotingContract } from "../services/web3";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
const EXPLORER_TX_BASE = import.meta.env.VITE_BLOCK_EXPLORER_TX_URL || "";

function truncateHash(val: string, head = 10, tail = 8): string {
  if (!val || val.length <= head + tail + 3) return val;
  return `${val.slice(0, head)}...${val.slice(-tail)}`;
}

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
  const { chainId } = useConfig();
  const [results, setResults] = useState<PublicElectionResult[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(false);
  const [verifyingId, setVerifyingId] = useState<number | null>(null);
  const [verifyMap, setVerifyMap] = useState<Record<number, VerifyStatus>>({});
  const [txDetailsOpenId, setTxDetailsOpenId] = useState<number | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const explorerTxBase = EXPLORER_TX_BASE || (chainId === 11155111 ? "https://sepolia.etherscan.io/tx/" : "");

  async function copyHash(key: string, val: string) {
    try {
      await navigator.clipboard.writeText(val);
      setCopiedKey(key);
      window.setTimeout(() => setCopiedKey(null), 1800);
    } catch {
      // ignore
    }
  }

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

                  {el.is_tie || el.state === "TIE" ? (
                    <Alert variant="warning" style={{ marginTop: "var(--space-3)" }}>
                      <div style={{ display: "flex", alignItems: "flex-start", gap: "var(--space-2)" }}>
                        <AlertTriangle size={18} strokeWidth={1.75} aria-hidden="true" style={{ flexShrink: 0, marginTop: 2 }} />
                        <div>
                          <strong>{t("tieBannerTitle")}</strong>
                          <div style={{ fontSize: "var(--text-xs)", marginTop: 2 }}>
                            {el.tie_break_method
                              ? t("tieBreakSummary", { method: el.tie_break_method, reason: el.tie_break_reason || "-" })
                              : t("tieExplanationText")}
                          </div>
                        </div>
                      </div>
                    </Alert>
                  ) : (
                    el.winner_name && (
                      <Alert variant="success" style={{ marginTop: "var(--space-3)" }}>
                        <div style={{ display: "flex", alignItems: "center", gap: "var(--space-2)", fontSize: "var(--text-base)" }}>
                          <Trophy size={18} strokeWidth={1.75} aria-hidden="true" style={{ flexShrink: 0 }} />
                          <span>
                            <strong>{t("winnerPrefix")}:</strong> {el.winner_name}
                          </span>
                        </div>
                      </Alert>
                    )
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

                  <div style={{ marginTop: "var(--space-3)", fontSize: "var(--text-xs)", color: "var(--text-muted)", display: "flex", flexDirection: "column", gap: "0.35rem" }}>
                    <div className="vv-hash-row">
                      <strong>{t("tallyHashLabel")}:</strong>
                      <code className="vv-hash-code" title={el.tally_hash || "-"}>
                        {el.tally_hash ? truncateHash(el.tally_hash) : "-"}
                      </code>
                      {el.tally_hash && (
                        <Button
                          size="sm"
                          variant="ghost"
                          aria-label={`${t("copyLabel")} ${t("tallyHashLabel")}`}
                          onClick={() => void copyHash(`tally-${el.id}`, el.tally_hash!)}
                        >
                          {copiedKey === `tally-${el.id}` ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
                        </Button>
                      )}
                    </div>
                    <div className="vv-hash-row">
                      <strong>{t("txHashLabel")}:</strong>
                      <code className="vv-hash-code" title={el.publish_tx_hash || t("pendingChainPublish")}>
                        {el.publish_tx_hash ? truncateHash(el.publish_tx_hash) : t("pendingChainPublish")}
                      </code>
                      {el.publish_tx_hash && (
                        <>
                          <Button
                            size="sm"
                            variant="ghost"
                            aria-label={`${t("copyLabel")} ${t("txHashLabel")}`}
                            onClick={() => void copyHash(`tx-${el.id}`, el.publish_tx_hash!)}
                          >
                            {copiedKey === `tx-${el.id}` ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
                          </Button>
                          {explorerTxBase ? (
                            <a
                              href={`${explorerTxBase}${el.publish_tx_hash}`}
                              target="_blank"
                              rel="noreferrer"
                              className="vv-tx-link"
                            >
                              <span>{t("viewTxDetails")}</span>
                              <ExternalLink size={14} aria-hidden="true" />
                            </a>
                          ) : (
                            <a
                              href={`#tx-${el.id}`}
                              className="vv-tx-link"
                              onClick={(e) => {
                                e.preventDefault();
                                setTxDetailsOpenId(txDetailsOpenId === el.id ? null : el.id);
                              }}
                            >
                              <span>{t("viewTxDetails")}</span>
                              <ExternalLink size={14} aria-hidden="true" />
                            </a>
                          )}
                        </>
                      )}
                    </div>
                  </div>

                  {txDetailsOpenId === el.id && el.publish_tx_hash && (
                    <Alert variant="info" style={{ marginTop: "var(--space-2)" }}>
                      <div className="vv-hash-code"><strong>{t("txHashLabel")}:</strong> <code>{el.publish_tx_hash}</code></div>
                      <div className="vv-hash-code"><strong>{t("tallyHashLabel")}:</strong> <code>{el.tally_hash || "-"}</code></div>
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
