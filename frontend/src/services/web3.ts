import { BrowserProvider, Contract, Interface, JsonRpcProvider } from "ethers";
import type { TFunction } from "i18next";

export const EVOTING_ABI = [
  "function electoralAuthority() view returns (address)",
  "function authoritySigner() view returns (address)",
  "function electionCount() view returns (uint256)",
  "function createElection(string title) returns (uint256)",
  "function addPosition(uint256 electionId, string name) returns (uint256)",
  "function addCandidate(uint256 electionId, uint256 positionId, string name)",
  "function registerVoter(uint256 electionId, bytes32 voterCommitment)",
  "function registerVotersBatch(uint256 electionId, bytes32[] commitments)",
  "function registeredVoters(uint256 electionId, bytes32 voterCommitment) view returns (bool)",
  "function openVoting(uint256 electionId, uint256 durationSeconds)",
  "function closeVoting(uint256 electionId)",
  "function castVote(bytes32 ciphertextHash, string offchainPointer, (bytes32 voterCommitment, uint256 electionId, uint256 positionId, address wallet, bytes32 ciphertextHash, bytes32 nonce, uint256 expiry) voucher, bytes signature) returns (bytes32)",
  "function publishResult(uint256 electionId, bytes32 tallyHash, uint256 winnerId, bool isTie)",
  "function publishTally(uint256 electionId, uint256 positionId, bytes32 tallyHash, uint256[] candidateCounts)",
  "function verifyReceipt(uint256 electionId, bytes32 receiptCode) view returns (bool exists, uint256 positionId, bytes32 ciphertextHash, string offchainPointer, bytes32 recordHash, uint256 timestamp)",
  "function elections(uint256 electionId) view returns (string title, uint8 state, uint256 positionCount, bytes32 lastRecordHash, uint256 totalVotes, uint256 startTime, uint256 endTime, bytes32 tallyHash, uint256 winnerId, bool isTie, bool resultPublished, bool exists)",
  "event VoteCast(uint256 indexed electionId, uint256 indexed positionId, bytes32 indexed nullifierHash, bytes32 ciphertextHash, string offchainPointer, bytes32 recordHash, bytes32 receiptCode)",
  "event ResultPublished(uint256 indexed electionId, bytes32 tallyHash, uint256 winnerId, bool isTie)",
  "error OnlyElectoralAuthority()",
  "error NotAuthorized()",
  "error VoucherExpired()",
  "error AlreadyVoted()",
  "error ElectionClosed()",
  "error InvalidSignature()",
  "error WrongSender()",
  "error ResultAlreadyPublished()",
  "error ElectionNotFound()",
  "error PositionNotFound()",
  "error InvalidElectionState(uint8 expected, uint8 actual)",
  "error VoterNotRegistered()",
  "error VoterAlreadyRegistered()",
  "error AlreadyVoted()",
  "error InvalidCandidateCount()",
  "error EmptyInput()",
];

declare global {
  interface Window {
    ethereum?: {
      request: (args: { method: string; params?: unknown[] }) => Promise<unknown>;
    };
  }
}

export const EXPECTED_CHAIN_ID = Number(import.meta.env.VITE_CHAIN_ID || 31337);
const EXPECTED_CHAIN_HEX = `0x${EXPECTED_CHAIN_ID.toString(16)}`;
const DEFAULT_NETWORK_NAME = EXPECTED_CHAIN_ID === 11155111 ? "Sepolia Testnet" : "Hardhat Local";

export async function ensureHardhatChain(
  expectedChainId: number = EXPECTED_CHAIN_ID,
  rpcUrl: string = import.meta.env.VITE_RPC_URL || "http://127.0.0.1:8545",
  networkName: string = DEFAULT_NETWORK_NAME
): Promise<void> {
  if (!window.ethereum) return;
  const targetHex = `0x${expectedChainId.toString(16)}`;
  try {
    await window.ethereum.request({
      method: "wallet_switchEthereumChain",
      params: [{ chainId: targetHex }],
    });
  } catch (err: unknown) {
    const code = (err as { code?: number })?.code;
    if (code === 4902) {
      await window.ethereum.request({
        method: "wallet_addEthereumChain",
        params: [
          {
            chainId: targetHex,
            chainName: networkName,
            rpcUrls: [rpcUrl],
            nativeCurrency: { name: "Ether", symbol: "ETH", decimals: 18 },
          },
        ],
      });
    } else {
      throw err;
    }
  }
}

export type PreflightResult =
  | {
      ok: true;
      contract: Contract;
      walletAddress: string;
    }
  | {
      ok: false;
      code:
        | "NO_METAMASK"
        | "NOT_CONNECTED"
        | "WRONG_NETWORK"
        | "NO_CONTRACT_CODE"
        | "SIGNER_MISMATCH"
        | "PREFLIGHT_ERROR";
    };

export async function preflightContractCheck(
  contractAddress: string,
  expectedChainId: number = EXPECTED_CHAIN_ID,
  rpcUrl: string = import.meta.env.VITE_RPC_URL || "http://127.0.0.1:8545",
  networkName: string = DEFAULT_NETWORK_NAME,
  expectedAuthoritySigner?: string
): Promise<PreflightResult> {
  if (!window.ethereum) {
    return { ok: false, code: "NO_METAMASK" };
  }
  if (!contractAddress || !/^0x[a-fA-F0-9]{40}$/.test(contractAddress)) {
    return { ok: false, code: "NO_CONTRACT_CODE" };
  }

  const accounts = (await window.ethereum.request({ method: "eth_accounts" })) as string[];
  if (!accounts || !accounts.length) {
    return { ok: false, code: "NOT_CONNECTED" };
  }

  const currentChainHex = (await window.ethereum.request({ method: "eth_chainId" })) as string;
  const currentChain = Number.parseInt(currentChainHex, 16);
  if (currentChain !== expectedChainId) {
    try {
      await ensureHardhatChain(expectedChainId, rpcUrl, networkName);
    } catch {
      return { ok: false, code: "WRONG_NETWORK" };
    }
    const updatedHex = (await window.ethereum.request({ method: "eth_chainId" })) as string;
    if (Number.parseInt(updatedHex, 16) !== expectedChainId) {
      return { ok: false, code: "WRONG_NETWORK" };
    }
  }

  const provider = new BrowserProvider(window.ethereum);
  const code = await provider.getCode(contractAddress);
  if (!code || code === "0x") {
    return { ok: false, code: "NO_CONTRACT_CODE" };
  }

  const signer = await provider.getSigner();
  const contract = new Contract(contractAddress, EVOTING_ABI, signer);
  if (expectedAuthoritySigner && /^0x[a-fA-F0-9]{40}$/.test(expectedAuthoritySigner)) {
    try {
      const onchainSigner = String(await contract.authoritySigner());
      if (onchainSigner.toLowerCase() !== expectedAuthoritySigner.toLowerCase()) {
        return { ok: false, code: "SIGNER_MISMATCH" };
      }
    } catch {
      return { ok: false, code: "NO_CONTRACT_CODE" };
    }
  }

  return { ok: true, contract, walletAddress: accounts[0] };
}

export async function connectMetaMask(): Promise<{ address: string; chainId: number }> {
  if (!window.ethereum) {
    throw new Error("MetaMask is not installed in this browser.");
  }
  await ensureHardhatChain();
  const provider = new BrowserProvider(window.ethereum);
  await provider.send("eth_requestAccounts", []);
  const signer = await provider.getSigner();
  const network = await provider.getNetwork();
  return {
    address: await signer.getAddress(),
    chainId: Number(network.chainId),
  };
}

export async function getEVotingContract(contractAddress: string): Promise<Contract> {
  if (!window.ethereum) {
    throw new Error("MetaMask is not installed.");
  }
  await ensureHardhatChain();
  const provider = new BrowserProvider(window.ethereum);
  const network = await provider.getNetwork();
  if (Number(network.chainId) !== EXPECTED_CHAIN_ID) {
    throw new Error(`Wrong network (Chain ${network.chainId}). Switch MetaMask to ${DEFAULT_NETWORK_NAME} (Chain ${EXPECTED_CHAIN_ID}).`);
  }
  const code = await provider.getCode(contractAddress);
  if (!code || code === "0x") {
    throw new Error(
      `No contract deployed at ${contractAddress} on Hardhat Local. Run: cd contracts && npx hardhat run scripts/deploy.js --network localhost`
    );
  }
  const signer = await provider.getSigner();
  return new Contract(contractAddress, EVOTING_ABI, signer);
}

const EVOTING_IFACE = new Interface(EVOTING_ABI);

const KNOWN_ERROR_NAMES = new Set([
  "AlreadyVoted",
  "InvalidElectionState",
  "ElectionClosed",
  "OnlyElectoralAuthority",
  "NotAuthorized",
  "VoucherExpired",
  "InvalidSignature",
  "WrongSender",
  "ResultAlreadyPublished",
  "ElectionNotFound",
  "PositionNotFound",
  "VoterNotRegistered",
  "VoterAlreadyRegistered",
  "InvalidCandidateCount",
  "EmptyInput",
]);

function extractRevertData(err: unknown): string | null {
  if (!err || typeof err !== "object") return null;
  const e = err as {
    data?: unknown;
    info?: { error?: { data?: unknown } };
    error?: { data?: unknown };
    message?: unknown;
  };
  for (const candidate of [e.data, e.info?.error?.data, e.error?.data]) {
    if (typeof candidate === "string" && candidate.startsWith("0x") && candidate.length >= 10) {
      return candidate;
    }
  }
  if (typeof e.message === "string") {
    const match = e.message.match(/data="(0x[0-9a-fA-F]{8,})"/);
    if (match) return match[1];
  }
  return null;
}

export function decodeContractError(err: unknown, t: TFunction): string {
  const e = err as {
    code?: string;
    revert?: { name?: string };
    shortMessage?: string;
    message?: string;
    info?: { error?: { message?: string } };
    error?: { message?: string };
  };
  if (e?.code === "ACTION_REJECTED") {
    return t("contractErrors.userRejected");
  }
  if (e?.code === "INSUFFICIENT_FUNDS" || /insufficient funds/i.test(String(e?.message || ""))) {
    return t("pin.insufficientFunds");
  }

  let errorName = e?.revert?.name;
  if (!errorName) {
    const data = extractRevertData(err);
    if (data) {
      try {
        errorName = EVOTING_IFACE.parseError(data)?.name;
      } catch {
        // Not a known EVoting custom error
      }
    }
  }

  if (errorName && KNOWN_ERROR_NAMES.has(errorName)) {
    return t(`contractErrors.${errorName}`);
  }

  const rawCombined = [e?.info?.error?.message, e?.error?.message, e?.shortMessage, e?.message]
    .filter(Boolean)
    .join(" ");
  if (/nonce too high|nonce has already been used|incorrect nonce|nonce.*expected/i.test(rawCombined)) {
    return t("contractErrors.nonceTooHigh");
  }

  const innerMsg = e?.info?.error?.message || e?.error?.message;
  if (innerMsg) {
    return innerMsg;
  }

  return e?.shortMessage || (err instanceof Error ? err.message : String(err));
}

export function getReadOnlyEVotingContract(contractAddress: string): Contract {
  const rpcUrl = import.meta.env.VITE_RPC_URL || "http://127.0.0.1:8545";
  const provider = new JsonRpcProvider(rpcUrl);
  return new Contract(contractAddress, EVOTING_ABI, provider);
}
