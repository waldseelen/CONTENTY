"use client";

import { SunMoon } from "lucide-react";

const YEAR_SECONDS = 60 * 60 * 24 * 365;

export function ThemeToggle(): React.JSX.Element {
  const toggle = (): void => {
    const root = document.documentElement;
    const current = root.dataset["theme"] ?? (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    const next = current === "dark" ? "light" : "dark";
    root.dataset["theme"] = next;
    document.cookie = `theme=${next}; path=/; max-age=${YEAR_SECONDS}; SameSite=Lax`;
  };
  return (
    <button type="button" className="btn btn-icon" onClick={toggle} aria-label="Switch light and dark theme" title="Switch light and dark theme">
      <SunMoon size={16} aria-hidden="true" />
    </button>
  );
}
