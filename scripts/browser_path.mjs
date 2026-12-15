// browser_path.mjs — the one place that finds a Chromium-family browser for the renderers.
import fs from "node:fs";
import path from "node:path";
import { chromium } from "playwright";

export function findChromiumExecutable() {
  const envPaths = [process.env.PLAYWRIGHT_EXECUTABLE_PATH, process.env.CHROME_BIN].filter(Boolean);
  for (const p of envPaths) if (fs.existsSync(p)) return p;
  try {
    const pwDefault = chromium.executablePath();
    if (pwDefault && fs.existsSync(pwDefault)) return pwDefault;
  } catch { /* fallback to system browsers */ }

  const localApp = process.env.LOCALAPPDATA || "";
  const candidates = process.platform === "win32"
    ? [
        path.join("C:", "Program Files", "Google", "Chrome", "Application", "chrome.exe"),
        path.join("C:", "Program Files (x86)", "Google", "Chrome", "Application", "chrome.exe"),
        path.join(localApp, "Google", "Chrome", "Application", "chrome.exe"),
        path.join("C:", "Program Files (x86)", "Microsoft", "Edge", "Application", "msedge.exe"),
        path.join("C:", "Program Files", "Microsoft", "Edge", "Application", "msedge.exe"),
        path.join(localApp, "BraveSoftware", "Brave-Browser", "Application", "brave.exe"),
        path.join("C:", "Program Files", "BraveSoftware", "Brave-Browser", "Application", "brave.exe"),
      ]
    : process.platform === "darwin"
      ? [
          "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
          "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
          "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ]
      : ["/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome", "/usr/bin/brave-browser"];
  return candidates.find((p) => fs.existsSync(p)) || null;
}
