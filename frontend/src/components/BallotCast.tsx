import { useCallback, useEffect, useState } from "react";
import { Check, Clock, Lock, RefreshCw, ShieldCheck, Wallet } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useConfig } from "../context/ConfigContext";
import { useSession } from "../context/SessionContext";
import {
  connectMetaMask,
  decodeContractError,
  ensureHardhatChain,
  getReadOnlyEVotingContract,
  preflightContractCheck,
} from "../services/web3";
import { encryptBallotInBrowser } from "../utils/paillier";
import FaceChallenge from "./FaceChallenge";
import { Alert, Badge, Button, Card, CopyField, EmptyState, Input, Modal, OtpInput, Stepper } from "./ui";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

interface PositionItem {
  id: number;
  onchain_position_id: number;
  name: string;
  candidates: string[];
  tally_counts: number[] | null;
  tally_hash: string | null;
}

interface ElectionItem {
  id: number;
  onchain_id: number;
  title: string;
  state: string;
  start_time?: string | null;
  end_time?: string | null;
  positions: PositionItem[];
}

function formatCountdown(endIso: string | null | undefined, nowMs: number, endedText: string): string | null {
  if (!endIso) return null;
  const endMs = new Date(endIso).getTime();
  const diffSec = Math.floor((endMs - nowMs) / 1000);
  if (diffSec <= 0) return endedText;
  const h = Math.floor(diffSec / 3600);
  const m = Math.floor((diffSec % 3600) / 60);
  const s = diffSec % 60;
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export default function BallotCast({
  contractAddress,
  voteSubmission,
  pinEnabled,
  connectedWallet = "",
}: {
  contractAddress?: string;
  voteSubmission?: "metamask" | "relayer";
  pinEnabled?: boolean;
  connectedWallet?: string;
}) {
  const { t } = useTranslation();
  const { user, inMemoryToken } = useSession();
  const cfg = useConfig();
  const voterId = user?.sub || "";

  const activeContractAddress = contractAddress || cfg.contractAddress;
  const activeVoteSubmission = voteSubmission ?? cfg.voteSubmission;
  const activePinEnabled = pinEnabled ?? cfg.pinEnabled;

  const [elections, setElections] = useState<ElectionItem[]>([]);
  const [votedPositions, setVotedPositions] = useState<Record<number, { tx_hash: string; receipt_code: string }>>({});
  const [selectedCandidate, setSelectedCandidate] = useState<Record<number, number>>({});
  const [confirmTarget, setConfirmTarget] = useState<{ election: ElectionItem; pos: PositionItem } | null>(null);
  const [lastTarget, setLastTarget] = useState<{ election: ElectionItem; pos: PositionItem } | null>(null);
  const [votePin, setVotePin] = useState("");
  const [pinError, setPinError] = useState("");
  const [faceToken, setFaceToken] = useState("");
  const [stepUpPhase, setStepUpPhase] = useState<"face" | "fallback_otp" | "pin">("face");
  const [fallbackEmailCode, setFallbackEmailCode] = useState("");
  const [fallbackSmsCode, setFallbackSmsCode] = useState("");
  const [fallbackOtpSent, setFallbackOtpSent] = useState(false);
  const [fallbackBusy, setFallbackBusy] = useState(false);
  const [fallbackError, setFallbackError] = useState("");
  const [voteStage, setVoteStage] = useState<"idle" | "confirm_choice" | "face_check" | "verify_pin" | "approve_metamask" | "confirming" | "receipt">("idle");
  const [wrongNetwork, setWrongNetwork] = useState(false);
  const [needsConnectWallet, setNeedsConnectWallet] = useState(false);
  const [canRetry, setCanRetry] = useState(false);
  const [nonceSyncTarget, setNonceSyncTarget] = useState<number | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [nowMs, setNowMs] = useState(() => Date.now());

  const [receiptCode, setReceiptCode] = useState("");
  const [txHash, setTxHash] = useState("");
  const [statusMsg, setStatusMsg] = useState<{ variant: "info" | "success" | "error"; text: string } | null>(null);
  const [verifyElectionId, setVerifyElectionId] = useState("");
  const [verifyCode, setVerifyCode] = useState("");
  const [verifyResult, setVerifyResult] = useState<{ variant: "success" | "error"; text: string } | null>(null);

  const loadElections = useCallback(async () => {
    const authHeaders: Record<string, string> = {};
    if (inMemoryToken) {
      authHeaders["Authorization"] = `Bearer ${inMemoryToken}`;
    }
    const [elRes, votedRes] = await Promise.all([
      fetch(`${API_BASE}/api/election/list`),
      fetch(`${API_BASE}/api/election/my-voted`, { credentials: "include", headers: authHeaders }),
    ]);
    if (elRes.ok) setElections(await elRes.json());
    if (votedRes.ok) {
      const vd = await votedRes.json();
      setVotedPositions(vd.voted_positions || {});
    }
  }, [inMemoryToken]);

  useEffect(() => {
    loadElections();
  }, [loadElections]);

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);

  async function submitConfirmedBallot() {
    if (!confirmTarget) return;
    const { election, pos } = confirmTarget;
    const candIdx = selectedCandidate[pos.id];
    if (candIdx === undefined) return;

    if (activePinEnabled && !/^\d{4}$/.test(votePin)) {
      setPinError(t("pin.invalid"));
      return;
    }

    setLastTarget({ election, pos });
    setPinError("");
    setWrongNetwork(false);
    setNeedsConnectWallet(false);
    setCanRetry(false);
    setStatusMsg(null);
    setSubmitting(true);
    setVoteStage("verify_pin");

    try {
      let walletAddr = connectedWallet;
      if (activeVoteSubmission === "metamask") {
        if (!window.ethereum) {
          setPinError(t("voterArea.connectWalletPrompt"));
          setNeedsConnectWallet(true);
          setVoteStage("idle");
          return;
        }
        const accounts = (await window.ethereum.request({ method: "eth_accounts" })) as string[];
        walletAddr = accounts?.[0] || connectedWallet;
        if (!walletAddr) {
          setPinError(t("voterArea.connectWalletPrompt"));
          setNeedsConnectWallet(true);
          setVoteStage("idle");
          return;
        }
        if (cfg.authoritySigner && walletAddr.toLowerCase() === cfg.authoritySigner.toLowerCase()) {
          setPinError(t("contractErrors.NotAuthorized"));
          setVoteStage("idle");
          return;
        }
      }

      // 1. Fetch Paillier public key and encrypt ballot IN THE BROWSER
      const pkRes = await fetch(`${API_BASE}/api/election/public-key`);
      if (!pkRes.ok) {
        throw new Error(t("pin.encryptError"));
      }
      const pk = await pkRes.json();
      const { ciphertexts, ciphertextHash } = encryptBallotInBrowser(
        candIdx,
        pos.candidates.length,
        pk.n
      );

      // 2. Authorize vote (session + face/OTP + PIN) and obtain wallet-bound EIP-712 voucher BEFORE MetaMask opens
      setVoteStage("verify_pin");
      const authHeaders: Record<string, string> = { "Content-Type": "application/json" };
      if (inMemoryToken) {
        authHeaders["Authorization"] = `Bearer ${inMemoryToken}`;
      }
      const authRes = await fetch(`${API_BASE}/vote/authorize`, {
        method: "POST",
        credentials: "include",
        headers: authHeaders,
        body: JSON.stringify({
          election_id: election.id,
          position_id: pos.id,
          wallet_address: walletAddr || undefined,
          ciphertext_hash: ciphertextHash,
          pin: activePinEnabled ? votePin : undefined,
          face_token: faceToken || undefined,
        }),
      });
      const authData = await authRes.json();
      if (!authRes.ok) {
        setPinError(authData.detail || t("pin.authFailed"));
        if (authRes.status === 403 && /face/i.test(String(authData.detail || ""))) {
          setFaceToken("");
          setStepUpPhase("face");
          setVoteStage("face_check");
        } else {
          setVoteStage("verify_pin");
        }
        return;
      }

      const { voucher, signature, contractAddress: voucherContract } = authData;
      const resolvedContract = String(voucherContract || activeContractAddress || "");
      if (!resolvedContract) {
        setStatusMsg({ variant: "error", text: t("contractErrors.noContractDeployed") });
        setCanRetry(true);
        setVoteStage("idle");
        setConfirmTarget(null);
        return;
      }
      if (
        activeContractAddress &&
        voucherContract &&
        String(voucherContract).toLowerCase() !== activeContractAddress.toLowerCase()
      ) {
        setStatusMsg({ variant: "error", text: t("contractErrors.contractMismatch") });
        setCanRetry(true);
        setVoteStage("idle");
        setConfirmTarget(null);
        return;
      }

      // 3. Submit encrypted ciphertext vector to backend (server never sees plaintext choice)
      const prepRes = await fetch(`${API_BASE}/api/election/ballot/submit-encrypted`, {
        method: "POST",
        credentials: "include",
        headers: authHeaders,
        body: JSON.stringify({
          election_id: election.id,
          position_id: pos.id,
          ciphertexts,
          ciphertext_hash: ciphertextHash,
        }),
      });
      const prep = await prepRes.json();
      if (!prepRes.ok) {
        setStatusMsg({ variant: "error", text: t("pin.submitFailed") });
        setCanRetry(true);
        setVoteStage("idle");
        setConfirmTarget(null);
        return;
      }

      // 4. Submit on-chain via MetaMask or backend relayer (only after voucher exists!)
      if (activeVoteSubmission === "relayer") {
        setVoteStage("confirming");
        const relayRes = await fetch(`${API_BASE}/api/election/ballot/relay`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            ballot_uuid: prep.ballot_uuid,
            voter_id: voterId,
            contract_address: resolvedContract,
          }),
        });
        const relayData = await relayRes.json();
        if (!relayRes.ok) {
          setStatusMsg({ variant: "error", text: t("pin.submitFailed") });
          setCanRetry(true);
          setVoteStage("idle");
          setConfirmTarget(null);
          return;
        }
        setTxHash(relayData.tx_hash);
        setReceiptCode(relayData.receipt_code);
        setVerifyElectionId(String(election.onchain_id));
        setVerifyCode(relayData.receipt_code);
        setVoteStage("receipt");
        setStatusMsg({ variant: "success", text: t("voteRecordedBadge") });
        setConfirmTarget(null);
        await loadElections();
        return;
      }

      // 5. Pre-flight checks (MetaMask connected, Chain ID, getCode != 0x, authoritySigner match) before opening MetaMask tx
      const preflight = await preflightContractCheck(
        resolvedContract,
        cfg.chainId,
        cfg.rpcUrl,
        cfg.networkName,
        cfg.authoritySigner
      );
      if (!preflight.ok) {
        if (preflight.code === "NOT_CONNECTED" || preflight.code === "NO_METAMASK") {
          setNeedsConnectWallet(true);
          setStatusMsg({ variant: "error", text: t("voterArea.connectWalletPrompt") });
        } else if (preflight.code === "WRONG_NETWORK") {
          setWrongNetwork(true);
          setStatusMsg({ variant: "error", text: t("pin.wrongNetwork") });
        } else if (preflight.code === "SIGNER_MISMATCH") {
          setStatusMsg({ variant: "error", text: t("contractErrors.contractMismatch") });
        } else {
          setStatusMsg({ variant: "error", text: t("contractErrors.noContractDeployed") });
        }
        setCanRetry(true);
        setVoteStage("idle");
        setConfirmTarget(null);
        return;
      }

      setVoteStage("approve_metamask");
      const contract = preflight.contract;
      const tx = await contract.castVote(
        prep.ciphertext_hash,
        prep.offchain_pointer,
        [
          voucher.voterCommitment,
          voucher.electionId,
          voucher.positionId,
          voucher.wallet,
          voucher.ciphertextHash,
          voucher.nonce,
          voucher.expiry,
        ],
        signature
      );
      setVoteStage("confirming");
      const receipt = await tx.wait();
      const parsed = receipt.logs
        .map((l: { topics: string[]; data: string }) => {
          try {
            return contract.interface.parseLog(l);
          } catch {
            return null;
          }
        })
        .find((e: { name?: string } | null) => e && e.name === "VoteCast");

      const code = parsed ? parsed.args.receiptCode : "";
      await fetch(`${API_BASE}/api/election/ballot/confirm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ballot_uuid: prep.ballot_uuid,
          tx_hash: receipt.hash,
          receipt_code: code,
        }),
      });
      setTxHash(receipt.hash);
      setReceiptCode(code);
      setVerifyElectionId(String(election.onchain_id));
      setVerifyCode(code);
      setVoteStage("receipt");
      setStatusMsg({ variant: "success", text: t("voteRecordedBadge") });
      setConfirmTarget(null);
      await loadElections();
    } catch (err) {
      const msg = decodeContractError(err, t);
      const e = err as { message?: string; shortMessage?: string; info?: { error?: { message?: string } }; error?: { message?: string } };
      const rawErr = [e?.info?.error?.message, e?.error?.message, e?.shortMessage, e?.message].filter(Boolean).join(" ");
      const m = rawErr.match(/Expected nonce to be \d+ but got (\d+)/i);
      if (m) {
        setNonceSyncTarget(Number(m[1]));
      }
      if (/Wrong network|Chain/i.test(msg)) {
        setWrongNetwork(true);
      }
      setCanRetry(true);
      setStatusMsg({ variant: "error", text: msg });
      setVoteStage("idle");
      setConfirmTarget(null);
    } finally {
      setSubmitting(false);
    }
  }

  async function checkReceipt(overrideElectionId?: string, overrideCode?: string) {
    const eid = overrideElectionId ?? verifyElectionId;
    const code = overrideCode ?? verifyCode;
    if (!activeContractAddress || !code) return;
    try {
      const contract = getReadOnlyEVotingContract(activeContractAddress);
      const res = await contract.verifyReceipt(Number(eid), code);
      setVerifyResult(
        res.exists
          ? { variant: "success", text: t("receiptVerified", { position: res.positionId.toString(), hash: res.recordHash }) }
          : { variant: "error", text: t("receiptNotFound") }
      );
    } catch (err) {
      setVerifyResult({ variant: "error", text: decodeContractError(err, t) });
    }
  }

  return (
    <Card
      title={t("ballotTitle")}
      headerRight={
        <Button variant="secondary" size="sm" onClick={loadElections}>
          <RefreshCw size={16} strokeWidth={1.75} />
          <span>{t("refresh")}</span>
        </Button>
      }
    >
      {elections.length === 0 ? (
        <EmptyState title={t("noElectionsTitle")} description={t("noElectionsDesc")} />
      ) : (
        elections.map((el) => {
          const countdown = formatCountdown(el.end_time, nowMs, t("voterArea.ended"));
          return (
            <div key={el.id} style={{ marginBottom: "var(--space-6)" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "var(--space-2)", flexWrap: "wrap", marginBottom: "var(--space-3)" }}>
                <h3 style={{ margin: 0 }}>{el.title}</h3>
                <Badge variant={el.state === "Open" ? "success" : "neutral"}>{el.state}</Badge>
                {countdown && (
                  <Badge variant="info" icon={<Clock size={12} strokeWidth={1.75} />}>
                    {countdown === t("voterArea.ended") ? countdown : t("voterArea.timeLeft", { time: countdown })}
                  </Badge>
                )}
              </div>
              {el.positions.map((pos) => {
                const alreadyVoted = votedPositions[pos.id];
                const chosenIdx = selectedCandidate[pos.id];
                return (
                  <div key={pos.id} style={{ marginTop: "var(--space-3)" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "var(--space-2)", marginBottom: "var(--space-2)" }}>
                      <span style={{ fontWeight: 600 }}>{pos.name}</span>
                      {alreadyVoted && <Badge variant="success">{t("voterArea.votedBadge")}</Badge>}
                    </div>

                    {alreadyVoted ? (
                      <div style={{ display: "grid", gap: "var(--space-2)", marginBottom: "var(--space-3)" }}>
                        <CopyField label="Tx Hash" value={alreadyVoted.tx_hash} />
                        {alreadyVoted.receipt_code && <CopyField label="Receipt Code" value={alreadyVoted.receipt_code} />}
                      </div>
                    ) : (
                      <>
                        <div style={{ display: "grid", gap: "var(--space-3)", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", marginBottom: "var(--space-4)" }}>
                          {pos.candidates.map((cand, idx) => {
                            const selected = chosenIdx === idx;
                            return (
                              <label
                                key={idx}
                                style={{
                                  display: "flex",
                                  alignItems: "center",
                                  justifyContent: "space-between",
                                  gap: "var(--space-3)",
                                  padding: "var(--space-4)",
                                  borderRadius: "var(--radius-card)",
                                  border: `2px solid ${selected ? "var(--primary)" : "var(--border)"}`,
                                  background: selected ? "var(--primary-soft)" : "var(--surface)",
                                  cursor: "pointer",
                                  minHeight: 64,
                                }}
                              >
                                <input
                                  type="radio"
                                  name={`pos-${pos.id}`}
                                  checked={selected}
                                  onChange={() => setSelectedCandidate({ ...selectedCandidate, [pos.id]: idx })}
                                  style={{ position: "absolute", opacity: 0, pointerEvents: "none" }}
                                />
                                <div>
                                  <div style={{ fontWeight: 700 }}>{cand}</div>
                                  <div style={{ fontSize: "var(--text-xs)", color: "var(--text-muted)" }}>
                                    {t("candidateLabel")} #{idx + 1}
                                  </div>
                                </div>
                                {selected && (
                                  <span
                                    style={{
                                      width: 24,
                                      height: 24,
                                      borderRadius: "var(--radius-pill)",
                                      background: "var(--primary)",
                                      color: "var(--text-on-primary)",
                                      display: "inline-flex",
                                      alignItems: "center",
                                      justifyContent: "center",
                                    }}
                                  >
                                    <Check size={14} strokeWidth={2} />
                                  </span>
                                )}
                              </label>
                            );
                          })}
                        </div>
                        <Button
                          onClick={() => {
                            setVotePin("");
                            setPinError("");
                            setFaceToken("");
                            setStepUpPhase("face");
                            setFallbackOtpSent(false);
                            setFallbackEmailCode("");
                            setFallbackSmsCode("");
                            setFallbackError("");
                            setVoteStage("face_check");
                            setConfirmTarget({ election: el, pos });
                          }}
                          disabled={el.state !== "Open" || chosenIdx === undefined}
                        >
                          {t("castVoteBtn")}
                        </Button>
                      </>
                    )}
                  </div>
                );
              })}
            </div>
          );
        })
      )}

      {voteStage !== "idle" && (
        <div style={{ marginTop: "var(--space-4)" }}>
          <Stepper
            steps={[
              { id: "confirm_choice", label: t("pin.stepConfirmChoice") },
              { id: "face_check", label: t("pin.stepFaceCheck") },
              { id: "verify_pin", label: t("pin.stepVerify") },
              { id: "approve_metamask", label: t("pin.stepApprove") },
              { id: "confirming", label: t("pin.stepConfirming") },
              { id: "receipt", label: t("pin.stepReceipt") },
            ]}
            activeIndex={
              voteStage === "confirm_choice"
                ? 0
                : voteStage === "face_check"
                ? 1
                : voteStage === "verify_pin"
                ? 2
                : voteStage === "approve_metamask"
                ? 3
                : voteStage === "confirming"
                ? 4
                : 5
            }
          />
        </div>
      )}

      {statusMsg && (
        <Alert variant={statusMsg.variant} style={{ marginTop: "var(--space-4)" }}>
          {statusMsg.text}
        </Alert>
      )}

          {(needsConnectWallet || wrongNetwork || canRetry || nonceSyncTarget !== null) && (
        <div style={{ marginTop: "var(--space-3)", display: "flex", gap: "var(--space-2)", flexWrap: "wrap" }}>
          {needsConnectWallet && (
            <Button
              variant="secondary"
              size="sm"
              onClick={async () => {
                try {
                  await connectMetaMask();
                  setNeedsConnectWallet(false);
                  setStatusMsg(null);
                } catch (err) {
                  setStatusMsg({ variant: "error", text: decodeContractError(err, t) });
                }
              }}
            >
              <Wallet size={16} strokeWidth={1.75} />
              <span>{t("connectWallet")}</span>
            </Button>
          )}
          {wrongNetwork && (
            <Button
              variant="secondary"
              size="sm"
              onClick={async () => {
                try {
                  await ensureHardhatChain(cfg.chainId, cfg.rpcUrl, cfg.networkName);
                  setWrongNetwork(false);
                  setStatusMsg(null);
                } catch (err) {
                  setStatusMsg({ variant: "error", text: decodeContractError(err, t) });
                }
              }}
            >
              {t("pin.switchNetwork")}
            </Button>
          )}
          {nonceSyncTarget !== null && (
            <Button
              variant="secondary"
              size="sm"
              onClick={async () => {
                try {
                  if (!window.ethereum) return;
                  const accounts = (await window.ethereum.request({ method: "eth_accounts" })) as string[];
                  const addr = accounts?.[0] || connectedWallet;
                  if (!addr) return;
                  const res = await fetch(`${API_BASE}/api/session/dev-sync-nonce`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ address: addr, nonce: nonceSyncTarget }),
                  });
                  if (res.ok) {
                    const syncedTo = nonceSyncTarget;
                    setNonceSyncTarget(null);
                    setStatusMsg({ variant: "success", text: `Synced local Hardhat nonce to ${syncedTo}. Click Retry now.` });
                  }
                } catch {
                  // ignore
                }
              }}
            >
              Sync Hardhat Nonce ({nonceSyncTarget})
            </Button>
          )}
          {canRetry && lastTarget && (
            <Button
              size="sm"
              onClick={() => {
                setCanRetry(false);
                setStatusMsg(null);
                setConfirmTarget(lastTarget);
              }}
            >
              {t("retryBtn")}
            </Button>
          )}
        </div>
      )}

      {(receiptCode || txHash) && (
        <div style={{ display: "grid", gap: "var(--space-2)", marginTop: "var(--space-4)" }}>
          {txHash && <CopyField label="Tx Hash" value={txHash} />}
          {receiptCode && <CopyField label="Receipt Code" value={receiptCode} />}
          {receiptCode && (
            <div>
              <Button size="sm" variant="secondary" onClick={() => void checkReceipt(verifyElectionId, receiptCode)}>
                <ShieldCheck size={16} strokeWidth={1.75} />
                <span>{t("verifyOnChainBtn")}</span>
              </Button>
            </div>
          )}
        </div>
      )}

      <div style={{ marginTop: "var(--space-6)", borderTop: "1px solid var(--border)", paddingTop: "var(--space-4)" }}>
        <h3 style={{ marginTop: 0, fontSize: "var(--text-base)" }}>{t("verifyReceiptTitle")}</h3>
        <div style={{ display: "flex", gap: "var(--space-2)", flexWrap: "wrap", alignItems: "flex-end" }}>
          <div style={{ width: 110 }}>
            <Input aria-label="Election ID" value={verifyElectionId} onChange={(e) => setVerifyElectionId(e.target.value)} placeholder="1" />
          </div>
          <div style={{ flex: 1, minWidth: 220 }}>
            <Input aria-label="Receipt Code" value={verifyCode} onChange={(e) => setVerifyCode(e.target.value)} placeholder="0x..." />
          </div>
          <Button variant="secondary" onClick={() => void checkReceipt()}>
            <ShieldCheck size={16} strokeWidth={1.75} />
            <span>{t("verifyBtn")}</span>
          </Button>
        </div>
        {verifyResult && (
          <Alert variant={verifyResult.variant} style={{ marginTop: "var(--space-3)" }}>
            {verifyResult.text}
          </Alert>
        )}
      </div>

      <Modal
        open={Boolean(confirmTarget)}
        title={t("confirmVoteTitle")}
        onClose={() => {
          if (!submitting) {
            setConfirmTarget(null);
            setPinError("");
            setVoteStage("idle");
          }
        }}
      >
        {confirmTarget && (
          <>
            <p style={{ marginTop: 0 }}>
              {t("confirmVoteDesc", {
                candidate: confirmTarget.pos.candidates[selectedCandidate[confirmTarget.pos.id] ?? 0],
                position: confirmTarget.pos.name,
              })}
            </p>

            {stepUpPhase === "face" && (
              <div style={{ marginBottom: "var(--space-4)" }}>
                <FaceChallenge
                  initialVoterId={voterId}
                  initialMode="verify"
                  electionId={confirmTarget.election.id}
                  lockToVerify
                  onStepUpSuccess={(tok) => {
                    setFaceToken(tok);
                    setStepUpPhase("pin");
                    setVoteStage("verify_pin");
                  }}
                  onUseOtpFallback={() => {
                    setStepUpPhase("fallback_otp");
                  }}
                />
              </div>
            )}

            {stepUpPhase === "fallback_otp" && (
              <div style={{ display: "grid", gap: "var(--space-3)", marginBottom: "var(--space-4)" }}>
                <Alert variant="warning">{t("pin.fallbackDualOtpDesc")}</Alert>
                <div>
                  <Button
                    size="sm"
                    variant="secondary"
                    loading={fallbackBusy}
                    onClick={async () => {
                      setFallbackError("");
                      setFallbackBusy(true);
                      try {
                        const headers: Record<string, string> = { "Content-Type": "application/json" };
                        if (inMemoryToken) headers["Authorization"] = `Bearer ${inMemoryToken}`;
                        const res = await fetch(`${API_BASE}/api/auth/vote-fallback/request`, {
                          method: "POST",
                          credentials: "include",
                          headers,
                          body: JSON.stringify({ election_id: confirmTarget.election.id }),
                        });
                        const data = await res.json();
                        if (!res.ok) {
                          setFallbackError(data.detail || t("otpDeliveryUnavailable"));
                        } else {
                          setFallbackOtpSent(true);
                        }
                      } catch {
                        setFallbackError(t("otpDeliveryUnavailable"));
                      } finally {
                        setFallbackBusy(false);
                      }
                    }}
                  >
                    {t("pin.requestFallbackOtpBtn")}
                  </Button>
                </div>
                {fallbackOtpSent && (
                  <>
                    <OtpInput label={t("emailOtpLabel")} value={fallbackEmailCode} onChange={setFallbackEmailCode} />
                    <OtpInput label={t("smsOtpLabel")} value={fallbackSmsCode} onChange={setFallbackSmsCode} />
                    <div>
                      <Button
                        size="sm"
                        loading={fallbackBusy}
                        disabled={fallbackEmailCode.length !== 6 || fallbackSmsCode.length !== 6}
                        onClick={async () => {
                          setFallbackError("");
                          setFallbackBusy(true);
                          try {
                            const headers: Record<string, string> = { "Content-Type": "application/json" };
                            if (inMemoryToken) headers["Authorization"] = `Bearer ${inMemoryToken}`;
                            const res = await fetch(`${API_BASE}/api/auth/vote-fallback/verify`, {
                              method: "POST",
                              credentials: "include",
                              headers,
                              body: JSON.stringify({
                                election_id: confirmTarget.election.id,
                                email_code: fallbackEmailCode,
                                sms_code: fallbackSmsCode,
                              }),
                            });
                            const data = await res.json();
                            if (res.ok && data.face_token) {
                              setFaceToken(data.face_token);
                              setStepUpPhase("pin");
                              setVoteStage("verify_pin");
                            } else {
                              setFallbackError(data.detail || t("loginOtpInvalid"));
                            }
                          } catch {
                            setFallbackError(t("loginOtpInvalid"));
                          } finally {
                            setFallbackBusy(false);
                          }
                        }}
                      >
                        {t("pin.verifyFallbackOtpBtn")}
                      </Button>
                    </div>
                  </>
                )}
                {fallbackError && <Alert variant="error">{fallbackError}</Alert>}
              </div>
            )}

            {stepUpPhase === "pin" && activePinEnabled && (
              <div style={{ marginBottom: "var(--space-4)" }}>
                <Input
                  label={t("pin.enterPrompt")}
                  type="password"
                  inputMode="numeric"
                  maxLength={4}
                  autoComplete="off"
                  prefixIcon={<Lock size={16} strokeWidth={1.75} />}
                  value={votePin}
                  disabled={submitting}
                  onChange={(e) => {
                    setPinError("");
                    setVotePin(e.target.value.replace(/\D/g, "").slice(0, 4));
                  }}
                  placeholder="••••"
                />
              </div>
            )}
            {pinError && (
              <Alert variant="error" style={{ marginBottom: "var(--space-3)" }}>
                {pinError}
              </Alert>
            )}
            <div style={{ display: "flex", gap: "var(--space-3)", justifyContent: "flex-end" }}>
              <Button
                variant="secondary"
                disabled={submitting}
                onClick={() => {
                  setConfirmTarget(null);
                  setPinError("");
                  setVoteStage("idle");
                }}
              >
                {t("cancelBtn")}
              </Button>
              {stepUpPhase === "pin" && (
                <Button onClick={submitConfirmedBallot} loading={submitting}>
                  {t("confirmEncryptBtn")}
                </Button>
              )}
            </div>
          </>
        )}
      </Modal>
    </Card>
  );
}
