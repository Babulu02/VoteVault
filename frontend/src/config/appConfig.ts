export const APP_NAME = "VoteVault";
export const APP_TAGLINE_KEY = "subtitle";
export const APP_THEME_STORAGE_KEY = "votevault_theme";

const _envBase = (import.meta.env.VITE_API_BASE_URL ?? "").trim().replace(/\/+$/, "");
export const API_BASE = _envBase || (import.meta.env.DEV ? "http://127.0.0.1:8000" : "");
