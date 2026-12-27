import type { Theme } from "./api";

const KEY = "careerpilot-theme";
const systemDark = () => window.matchMedia("(prefers-color-scheme: dark)");
let current: Theme = "system";

/** The database holds the setting. The browser copy only avoids a flash of the wrong theme. */
export function applyTheme(theme: Theme) {
  current = theme;
  const dark = theme === "dark" || (theme === "system" && systemDark().matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // Storage can be disabled; the theme still applies to this page.
  }
}

export function startTheme() {
  let saved: string | null = null;
  try {
    saved = localStorage.getItem(KEY);
  } catch {
    // Fall back to the system theme.
  }
  applyTheme(saved === "light" || saved === "dark" ? saved : "system");
  systemDark().addEventListener("change", () => applyTheme(current));
}
