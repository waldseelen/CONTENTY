#!/usr/bin/env node
/**
 * render_brand_kit.mjs — Anti-slop YouTube profile (800x800), banner (2560x1440),
 * and thumbnail (1280x720) compositor using HTML/CSS + Playwright.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..");

const ASSETS = {
  profile: { width: 800, height: 800, maxBytes: 4 * 1024 * 1024, tpl: "profile-800.html" },
  banner: { width: 2560, height: 1440, maxBytes: 6 * 1024 * 1024, tpl: "banner-2560.html" },
  thumbnail: { width: 1280, height: 720, maxBytes: 2 * 1024 * 1024, tpl: "thumbnail-pro.html" },
};

function parseArgs(argv) {
  const args = { dryRun: false, asJson: false, title: "", subtitle: "", badge: "", monogram: "" };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--asset") args.asset = argv[++i];
    else if (a === "--out") args.out = argv[++i];
    else if (a === "--channel") args.channel = argv[++i];
    else if (a === "--bg") args.bg = argv[++i];
    else if (a === "--title") args.title = argv[++i] ?? "";
    else if (a === "--subtitle") args.subtitle = argv[++i] ?? "";
    else if (a === "--badge") args.badge = argv[++i] ?? "";
    else if (a === "--monogram") args.monogram = argv[++i] ?? "";
    else if (a === "--dry-run") args.dryRun = true;
    else if (a === "--json") args.asJson = true;
    else if (a === "-h" || a === "--help") args.help = true;
  }
  return args;
}

function escHtml(s) {
  return String(s ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
}

function findChromiumExecutable() {
  const envPaths = [process.env.PLAYWRIGHT_EXECUTABLE_PATH, process.env.CHROME_BIN].filter(Boolean);
  for (const p of envPaths) if (fs.existsSync(p)) return p;
  try {
    const pw = chromium.executablePath();
    if (pw && fs.existsSync(pw)) return pw;
  } catch { /* fallback */ }
  const localApp = process.env.LOCALAPPDATA || "";
  const cands = process.platform === "win32"
    ? [
        path.join("C:", "Program Files", "Google", "Chrome", "Application", "chrome.exe"),
        path.join("C:", "Program Files (x86)", "Google", "Chrome", "Application", "chrome.exe"),
        path.join(localApp, "Google", "Chrome", "Application", "chrome.exe"),
        path.join("C:", "Program Files (x86)", "Microsoft", "Edge", "Application", "msedge.exe"),
        path.join("C:", "Program Files", "Microsoft", "Edge", "Application", "msedge.exe"),
      ]
    : ["/usr/bin/chromium", "/usr/bin/google-chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"];
  return cands.find((p) => fs.existsSync(p)) || null;
}

function buildBrandVars(chData) {
  const vb = (chData && chData.visual_brand) || {};
  const map = {
    "--primary": vb.primary_hex || "#0b1f3a",
    "--accent": vb.accent_hex || "#f5c518",
    "--bg": vb.bg_hex || "#0b111a",
    "--ink": vb.ink_hex || "#f8fafc",
    "--font-display": vb.display_font ? `'${vb.display_font}', 'Inter', Arial, sans-serif` : "'Inter', Arial, sans-serif",
    "--font-body": vb.body_font ? `'${vb.body_font}', 'Inter', Arial, sans-serif` : "'Inter', Arial, sans-serif",
  };
  const css = `:root {\n${Object.entries(map).map(([k, v]) => `  ${k}: ${String(v).replace(/[;{}]/g, "")};`).join("\n")}\n}\n`;
  return { css, vb };
}

function buildBgTag(bgPath) {
  if (!bgPath) return "";
  const resolved = path.resolve(bgPath);
  if (!fs.existsSync(resolved)) throw new Error(`Background image not found: ${resolved}`);
  const ext = path.extname(resolved).toLowerCase();
  const mime = ext === ".jpg" || ext === ".jpeg" ? "image/jpeg" : ext === ".webp" ? "image/webp" : "image/png";
  const b64 = fs.readFileSync(resolved).toString("base64");
  return `<img class="bg-photo" src="data:${mime};base64,${b64}" alt="" />`;
}

async function runGuards(page, assetName) {
  return page.evaluate((kind) => {
    const frame = document.getElementById("frame");
    const fRect = frame.getBoundingClientRect();
    const errors = [];
    if (frame.scrollWidth > frame.clientWidth + 2 || frame.scrollHeight > frame.clientHeight + 2) {
      errors.push(`frame_overflow: ${frame.scrollWidth}x${frame.scrollHeight} > ${frame.clientWidth}x${frame.clientHeight}`);
    }
    const safe = document.getElementById("safe-zone");
    if (safe) {
      const sRect = safe.getBoundingClientRect();
      if (safe.scrollHeight > safe.clientHeight + 2 || safe.scrollWidth > safe.clientWidth + 2) {
        errors.push(`safe_zone_overflow: ${safe.scrollWidth}x${safe.scrollHeight} > ${safe.clientWidth}x${safe.clientHeight}`);
      }
      if (sRect.left < fRect.left - 1 || sRect.right > fRect.right + 1 || sRect.top < fRect.top - 1 || sRect.bottom > fRect.bottom + 1) {
        errors.push("safe_zone_outside_frame");
      }
    }
    if (kind === "thumbnail") {
      const copy = document.getElementById("copy-block");
      const keep = document.getElementById("keepout");
      if (copy && keep) {
        const c = copy.getBoundingClientRect();
        const k = keep.getBoundingClientRect();
        const overlap = !(c.right <= k.left || c.left >= k.right || c.bottom <= k.top || c.top >= k.bottom);
        if (overlap) errors.push("thumbnail_overlaps_duration_keepout_220x90");
      }
    }
    return errors;
  }, assetName);
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help || !args.asset || !args.out) {
    console.log("Usage: node scripts/render_brand_kit.mjs --asset profile|banner|thumbnail --out <png> [--channel ch.json] [--bg img] [--title ...] [--subtitle ...] [--badge ...] [--monogram ...] [--dry-run] [--json]");
    process.exit(args.help ? 0 : 2);
  }
  const spec = ASSETS[args.asset];
  if (!spec) {
    console.error(`Unsupported asset: ${args.asset}`);
    process.exit(2);
  }

  let chData = {};
  if (args.channel) {
    const cpath = path.resolve(args.channel);
    if (!fs.existsSync(cpath)) {
      console.error(`Channel not found: ${cpath}`);
      process.exit(2);
    }
    chData = JSON.parse(fs.readFileSync(cpath, "utf8").replace(/^\uFEFF/, ""));
  }

  const { css: brandVarsCss, vb } = buildBrandVars(chData);
  const title = (args.title || chData.display_name || "CHANNEL").trim();
  const subtitle = (args.subtitle || "").trim();
  const badge = (args.badge || "").trim();
  const monogram = (args.monogram || vb.monogram || title.slice(0, 2).toUpperCase()).trim();

  const warnings = [];
  if (args.asset === "thumbnail") {
    const wc = title.split(/\s+/).filter(Boolean).length;
    if (wc > 6) {
      console.error(`ERROR [THUMBNAIL_TOO_MANY_WORDS]: ${wc} words (max 6, target <= 4).`);
      process.exit(2);
    }
    if (wc > 4) warnings.push(`Thumbnail has ${wc} words; 2-4 words recommended.`);
  }

  const baseCss = fs.readFileSync(path.join(REPO_ROOT, "templates", "brand-kit", "brand.css"), "utf8");
  const tplHtml = fs.readFileSync(path.join(REPO_ROOT, "templates", "brand-kit", spec.tpl), "utf8");
  const bgImg = buildBgTag(args.bg);

  const html = tplHtml
    .replace("{{BASE_CSS}}", () => baseCss)
    .replace("{{BRAND_VARS}}", () => brandVarsCss)
    .replace("{{BG_IMG}}", () => bgImg)
    .replace("{{MONOGRAM}}", () => escHtml(monogram))
    .replace("{{BADGE}}", () => escHtml(badge))
    .replace("{{TITLE}}", () => escHtml(title))
    .replace("{{SUBTITLE}}", () => escHtml(subtitle))
    .replace("{{BADGE_HTML}}", () => (badge ? `<span class="thumb-badge">${escHtml(badge)}</span>` : ""))
    .replace("{{SUBTITLE_HTML}}", () => (subtitle ? `<p class="thumb-sub">${escHtml(subtitle)}</p>` : ""));

  const leftTokens = html.match(/\{\{[A-Z0-9_]+\}\}/g) || [];
  if (leftTokens.length) {
    console.error(`ERROR [UNREPLACED_TEMPLATE_TOKENS]: ${leftTokens.join(", ")}`);
    process.exit(2);
  }

  if (args.dryRun) {
    const rep = {
      passed: true,
      dry_run: true,
      asset: args.asset,
      width: spec.width,
      height: spec.height,
      out: args.out,
      monogram,
      brand_tokens: vb,
      warnings,
      unreplaced_tokens: 0,
    };
    console.log(args.asJson ? JSON.stringify(rep, null, 2) : `[BRAND KIT DRY_RUN PASS] ${args.asset} (${spec.width}x${spec.height})`);
    process.exit(0);
  }

  const exePath = findChromiumExecutable();
  if (!exePath) {
    console.error("ERROR [NO_BROWSER]: Chromium/Chrome/Edge not found for Playwright render.");
    process.exit(2);
  }

  const outPath = path.resolve(args.out);
  fs.mkdirSync(path.dirname(outPath), { recursive: true });
  const browser = await chromium.launch({ executablePath: exePath, headless: true, args: ["--no-sandbox", "--disable-gpu"] });
  let errors = [];
  try {
    const page = await browser.newPage({ viewport: { width: spec.width, height: spec.height }, deviceScaleFactor: 1 });
    await page.setContent(html, { waitUntil: "load" });
    await page.evaluate(() => document.fonts && document.fonts.ready);
    errors = await runGuards(page, args.asset);
    await page.screenshot({ path: outPath });
  } finally {
    await browser.close();
  }

  const bytes = fs.statSync(outPath).size;
  if (bytes > spec.maxBytes) errors.push(`file_too_large: ${bytes} > ${spec.maxBytes}`);
  const passed = errors.length === 0;
  const rep = { passed, asset: args.asset, width: spec.width, height: spec.height, out: outPath, bytes, warnings, errors };
  console.log(args.asJson ? JSON.stringify(rep, null, 2) : `[BRAND KIT ${passed ? "PASS" : "FAIL"}] ${outPath} (${bytes} B)`);
  process.exit(passed ? 0 : 1);
}

main().catch((err) => {
  console.error(err?.stack || String(err));
  process.exit(2);
});
