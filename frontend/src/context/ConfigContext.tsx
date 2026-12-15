import React, { createContext, useCallback, useContext, useEffect, useState } from "react";

import { API_BASE } from "../config/appConfig";

export interface AppConfig {
  contractAddress: string;
  chainId: number;
  networkName: string;
  rpcUrl: string;
  abiVersion: string;
  authoritySigner: string;
  devMode: boolean;
  showPrototypeBanner: boolean;
  voteSubmission: "metamask" | "relayer";
  pinEnabled: boolean;
  loading: boolean;
  refreshConfig: () => Promise<void>;
}

const DEFAULT_CONFIG: AppConfig = {
  contractAddress: import.meta.env.VITE_CONTRACT_ADDRESS || "",
  chainId: Number(import.meta.env.VITE_CHAIN_ID || 31337),
  networkName: "Hardhat Local",
  rpcUrl: import.meta.env.VITE_RPC_URL || "http://127.0.0.1:8545",
  abiVersion: "2.0.0",
  authoritySigner: "",
  devMode: false,
  showPrototypeBanner: import.meta.env.VITE_SHOW_PROTOTYPE_BANNER === "true",
  voteSubmission: "metamask",
  pinEnabled: true,
  loading: true,
  refreshConfig: async () => {},
};

const ConfigContext = createContext<AppConfig>(DEFAULT_CONFIG);

export function ConfigProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<Omit<AppConfig, "refreshConfig">>({
    ...DEFAULT_CONFIG,
  });

  const refreshConfig = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/config`);
      if (!res.ok) {
        setState((prev) => ({ ...prev, loading: false }));
        return;
      }
      const data = await res.json();
      setState({
        contractAddress: String(data.contractAddress || ""),
        chainId: Number(data.chainId || 31337),
        networkName: String(data.networkName || "Hardhat Local"),
        rpcUrl: String(data.rpcUrl || "http://127.0.0.1:8545"),
        abiVersion: String(data.abiVersion || "2.0.0"),
        authoritySigner: String(data.authoritySigner || ""),
        devMode: Boolean(data.devMode),
        showPrototypeBanner: Boolean(data.showPrototypeBanner) || import.meta.env.VITE_SHOW_PROTOTYPE_BANNER === "true",
        voteSubmission: data.voteSubmission === "relayer" ? "relayer" : "metamask",
        pinEnabled: typeof data.pinEnabled === "boolean" ? data.pinEnabled : true,
        loading: false,
      });
    } catch {
      setState((prev) => ({ ...prev, loading: false }));
    }
  }, []);

  useEffect(() => {
    void refreshConfig();
  }, [refreshConfig]);

  return (
    <ConfigContext.Provider value={{ ...state, refreshConfig }}>
      {children}
    </ConfigContext.Provider>
  );
}

export function useConfig(): AppConfig {
  return useContext(ConfigContext);
}
