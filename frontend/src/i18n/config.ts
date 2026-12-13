import i18n from "i18next";
import { initReactI18next } from "react-i18next";

const STORAGE_KEY = "evoting_lang";

// Auto-discover all locale JSON files in ./locales/ so adding a language is just dropping a JSON file.
const localeModules = import.meta.glob<{
  default: Record<string, unknown> & { _meta?: { languageName?: string } };
}>("./locales/*.json", { eager: true });

export const SUPPORTED_LANGUAGES: Record<string, string> = {};
const resources: Record<string, { translation: Record<string, unknown> }> = {};

for (const [path, mod] of Object.entries(localeModules)) {
  const match = path.match(/\/([^/]+)\.json$/);
  if (!match) continue;
  const code = match[1];
  const data = mod.default || mod;
  SUPPORTED_LANGUAGES[code] = data._meta?.languageName || code;
  resources[code] = { translation: data };
}

const configured = (import.meta.env.VITE_SUPPORTED_LANGUAGES || "")
  .split(",")
  .map((s: string) => s.trim())
  .filter((s: string) => s in SUPPORTED_LANGUAGES);

export const ACTIVE_LANGUAGES =
  configured.length > 0 ? configured : Object.keys(SUPPORTED_LANGUAGES);

const saved = typeof window !== "undefined" ? window.localStorage.getItem(STORAGE_KEY) : null;
const initialLang = saved && saved in resources ? saved : ACTIVE_LANGUAGES[0] || "en";

i18n.use(initReactI18next).init({
  resources,
  lng: initialLang,
  fallbackLng: "en",
  interpolation: { escapeValue: false },
});

i18n.on("languageChanged", (lng: string) => {
  if (typeof window !== "undefined") {
    window.localStorage.setItem(STORAGE_KEY, lng);
  }
});

export default i18n;
