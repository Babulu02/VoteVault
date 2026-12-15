import { useEffect, useState } from "react";
import { Laptop, Moon, Sun } from "lucide-react";
import { useTranslation } from "react-i18next";
import { THEME_STORAGE_KEY } from "../../config/brand";
import { Button } from "./Button";

export type ThemeMode = "light" | "dark" | "system";

function applyTheme(mode: ThemeMode) {
  const prefersDark =
    typeof window !== "undefined" &&
    window.matchMedia &&
    window.matchMedia("(prefers-color-scheme: dark)").matches;
  const resolved = mode === "light" || mode === "dark" ? mode : prefersDark ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", resolved);
  const mc = document.querySelector('meta[name="color-scheme"]');
  if (mc) mc.setAttribute("content", resolved);
  const mt = document.querySelector('meta[name="theme-color"]');
  if (mt) mt.setAttribute("content", resolved === "dark" ? "#0B1020" : "#F6F8FB");
}

export function ThemeToggle() {
  const { t } = useTranslation();
  const [mode, setMode] = useState<ThemeMode>(() => {
    try {
      const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
      if (saved === "light" || saved === "dark" || saved === "system") return saved;
    } catch {
      // ignore
    }
    return "system";
  });

  useEffect(() => {
    applyTheme(mode);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, mode);
    } catch {
      // ignore
    }
  }, [mode]);

  function cycleMode() {
    setMode((prev) => (prev === "light" ? "dark" : prev === "dark" ? "system" : "light"));
  }

  const Icon = mode === "light" ? Sun : mode === "dark" ? Moon : Laptop;
  const label = mode === "light" ? t("themeLight") : mode === "dark" ? t("themeDark") : t("themeSystem");

  return (
    <Button
      variant="secondary"
      size="sm"
      className="vv-theme-toggle"
      onClick={cycleMode}
      aria-label={`${t("toggleTheme")}: ${label}`}
      title={label}
    >
      <Icon size={16} strokeWidth={1.75} aria-hidden="true" />
    </Button>
  );
}
