import fs from "node:fs";
import path from "node:path";

const tokensPath = path.resolve("src/styles/tokens.css");
const css = fs.readFileSync(tokensPath, "utf-8");

function parseBlock(blockText) {
  const vars = {};
  for (const line of blockText.split("\n")) {
    const m = line.match(/^\s*(--[a-zA-Z0-9-]+)\s*:\s*(#[0-9A-Fa-f]{6})\s*;/);
    if (m) vars[m[1]] = m[2].toUpperCase();
  }
  return vars;
}

const lightMatch = css.match(/:root\s*\{([\s\S]*?)\}/);
const darkMatch = css.match(/\[data-theme="dark"\]\s*\{([\s\S]*?)\}/);
if (!lightMatch || !darkMatch) {
  console.error("Could not parse :root or [data-theme='dark'] in tokens.css");
  process.exit(1);
}

const themes = {
  light: parseBlock(lightMatch[1]),
  dark: parseBlock(darkMatch[1]),
};

function srgbChannel(hex) {
  const c = parseInt(hex, 16) / 255;
  return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
}

function luminance(hex) {
  const r = srgbChannel(hex.slice(1, 3));
  const g = srgbChannel(hex.slice(3, 5));
  const b = srgbChannel(hex.slice(5, 7));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrastRatio(fg, bg) {
  const l1 = luminance(fg);
  const l2 = luminance(bg);
  const hi = Math.max(l1, l2);
  const lo = Math.min(l1, l2);
  return (hi + 0.05) / (lo + 0.05);
}

const pairs = [
  ["--text", "--bg", 4.5],
  ["--text", "--surface", 4.5],
  ["--text", "--surface-2", 4.5],
  ["--text-muted", "--bg", 4.5],
  ["--text-muted", "--surface", 4.5],
  ["--text-muted", "--surface-2", 4.5],
  ["--text-on-primary", "--primary", 4.5],
  ["--text-on-primary", "--primary-hover", 4.5],
  ["--primary", "--surface", 4.5],
  ["--primary", "--primary-soft", 4.5],
  ["--accent", "--surface", 4.5],
  ["--accent", "--accent-soft", 4.5],
  ["--success", "--surface", 4.5],
  ["--success", "--success-soft", 4.5],
  ["--warning", "--surface", 4.5],
  ["--warning", "--warning-soft", 4.5],
  ["--danger", "--surface", 4.5],
  ["--danger", "--danger-soft", 4.5],
  ["--info", "--surface", 4.5],
  ["--info", "--info-soft", 4.5],
];

let failed = false;
console.log("=== WCAG AA Contrast Verification ===");
for (const [themeName, vars] of Object.entries(themes)) {
  for (const [fgKey, bgKey, minRatio] of pairs) {
    const fg = vars[fgKey];
    const bg = vars[bgKey];
    if (!fg || !bg) {
      console.error(`Missing token in ${themeName}: ${fgKey} or ${bgKey}`);
      failed = true;
      continue;
    }
    const ratio = contrastRatio(fg, bg);
    const ok = ratio >= minRatio;
    if (!ok) {
      failed = true;
      console.error(`FAIL [${themeName}] ${fgKey} (${fg}) on ${bgKey} (${bg}) = ${ratio.toFixed(2)}:1 < ${minRatio}:1`);
    } else {
      console.log(`PASS [${themeName}] ${fgKey} on ${bgKey} = ${ratio.toFixed(2)}:1`);
    }
  }
}

if (failed) {
  process.exit(1);
}
console.log("All token pairs pass WCAG AA!");
