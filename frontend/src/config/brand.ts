import React from "react";

export const APP_NAME = "VoteVault";
export const APP_TAGLINE = "Face-verified. OTP-protected. Publicly auditable.";
export const THEME_STORAGE_KEY = "votevault_theme";

export const FAVICON_SVG =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="%232F4BDB" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>';
export const FAVICON_DATA_URI = `data:image/svg+xml,${FAVICON_SVG}`;

export function BrandLogo({ size = 24 }: { size?: number }): React.ReactElement {
  return React.createElement(
    "svg",
    {
      width: size,
      height: size,
      viewBox: "0 0 24 24",
      fill: "none",
      stroke: "currentColor",
      strokeWidth: 1.75,
      strokeLinecap: "round",
      strokeLinejoin: "round",
      "aria-hidden": "true",
    },
    React.createElement("path", { d: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" }),
    React.createElement("path", { d: "m9 12 2 2 4-4" })
  );
}
