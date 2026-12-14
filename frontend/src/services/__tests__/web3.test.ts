import { describe, expect, it } from "vitest";
import i18n from "../../i18n/config";
import { decodeContractError } from "../web3";

describe("decodeContractError", () => {
  const t = i18n.t.bind(i18n);

  it("decodes 0xb9c8bee0 as ElectionNotFound", () => {
    const err = { message: 'execution reverted (unknown custom error) (action="estimateGas", data="0xb9c8bee0")' };
    expect(decodeContractError(err, t)).toContain("Election not found on-chain");
  });

  it("decodes AlreadyVoted, InvalidElectionState, ElectionClosed, NotAuthorized, VoucherExpired, InvalidSignature, and OnlyElectoralAuthority", () => {
    expect(decodeContractError({ data: "0x7c9a1cf9" }, t)).toBe("You have already voted.");
    expect(decodeContractError({ data: "0x0107976b00000000000000000000000000000000000000000000000000000000000000010000000000000000000000000000000000000000000000000000000000000002" }, t)).toBe(
      "Election is closed."
    );
    expect(decodeContractError({ data: "0x98a77a9f" }, t)).toBe("Wallet not authorized.");
    expect(decodeContractError({ revert: { name: "ElectionClosed" } }, t)).toBe("Election is closed.");
    expect(decodeContractError({ revert: { name: "NotAuthorized" } }, t)).toContain("Admin/authority wallet cannot vote");
    expect(decodeContractError({ revert: { name: "VoucherExpired" } }, t)).toContain("voucher expired");
    expect(decodeContractError({ revert: { name: "InvalidSignature" } }, t)).toContain("Invalid authority voucher signature");
    expect(decodeContractError({ code: "ACTION_REJECTED" }, t)).toBe("You cancelled the transaction.");
  });

  it("translates MetaMask Nonce too high RPC error without leaking raw text", () => {
    const rawErr = {
      info: {
        error: {
          message:
            "RPC 0x7a69 Custom eth_sendRawTransaction: Nonce too high. Expected nonce to be 0 but got 1. Note that transactions can't be queued when automining.",
        },
      },
    };
    const decoded = decodeContractError(rawErr, t);
    expect(decoded).toContain("Clear activity tab data");
    expect(decoded).not.toContain("eth_sendRawTransaction");
  });
});
