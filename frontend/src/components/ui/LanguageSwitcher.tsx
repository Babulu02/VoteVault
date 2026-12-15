import { useEffect } from "react";
import { Globe } from "lucide-react";
import { useTranslation } from "react-i18next";
import { ACTIVE_LANGUAGES, SUPPORTED_LANGUAGES } from "../../i18n/config";

export function LanguageSwitcher() {
  const { t, i18n } = useTranslation();

  useEffect(() => {
    document.documentElement.setAttribute("lang", i18n.language || "en");
  }, [i18n.language]);

  const currentCode = (i18n.language || "en").split("-")[0].toLowerCase();
  const activeCode = ACTIVE_LANGUAGES.includes(currentCode) ? currentCode : "en";
  const fullLabel = SUPPORTED_LANGUAGES[activeCode] || "English";

  return (
    <label className="vv-lang-switcher" title={fullLabel}>
      <Globe size={16} strokeWidth={1.75} aria-hidden="true" />
      <span className="vv-lang-code-mobile" aria-hidden="true">
        {activeCode.toUpperCase()}
      </span>
      <span className="vv-lang-label-desktop" aria-hidden="true">
        {fullLabel}
      </span>
      <select
        aria-label={t("language")}
        className="vv-lang-select"
        value={activeCode}
        onChange={(e) => i18n.changeLanguage(e.target.value)}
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
