import { useEffect } from "react";
import { Globe } from "lucide-react";
import { useTranslation } from "react-i18next";
import { ACTIVE_LANGUAGES, SUPPORTED_LANGUAGES } from "../../i18n/config";

export function LanguageSwitcher() {
  const { t, i18n } = useTranslation();

  useEffect(() => {
    document.documentElement.setAttribute("lang", i18n.language || "en");
  }, [i18n.language]);

  return (
    <label
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: "var(--space-1)",
        minHeight: 44,
        padding: "0 var(--space-2)",
        borderRadius: "var(--radius-control)",
        border: "1px solid var(--border)",
        background: "var(--surface)",
        color: "var(--text)",
        fontSize: "var(--text-sm)",
      }}
    >
      <Globe size={16} strokeWidth={1.75} aria-hidden="true" />
      <select
        aria-label={t("language")}
        value={i18n.language}
        onChange={(e) => i18n.changeLanguage(e.target.value)}
        style={{
          border: "none",
          background: "transparent",
          color: "var(--text)",
          fontSize: "var(--text-sm)",
          minHeight: 40,
        }}
      >
        {ACTIVE_LANGUAGES.map((code: string) => (
          <option key={code} value={code}>
            {SUPPORTED_LANGUAGES[code]}
          </option>
        ))}
      </select>
    </label>
  );
}
