#!/usr/bin/env node
/**
 * render_carousel.mjs — Render HTML/CSS 4:5 Instagram carousels and 16:9 X cards via Playwright.
 *
 * Usage:
 *   node scripts/render_carousel.mjs <spec.json> --out <outdir> [--mode dark|light]
 *        [--format carousel-4x5|x-card-16x9] [--brand-css <file.css>] [--strict-widows] [--json]
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..");

const FORMATS = {
  "carousel-4x5": { width: 1080, height: 1350, minFontPx: 28, prefix: "slide", tpl: "carousel-4x5.html" },
  "x-card-16x9": { width: 1200, height: 675, minFontPx: 20, prefix: "card", tpl: "x-card-16x9.html" },
  "video-16x9": { width: 1920, height: 1080, minFontPx: 28, prefix: "frame", tpl: "video-16x9.html" },
  "video-9x16": { width: 1080, height: 1920, minFontPx: 32, prefix: "vframe", tpl: "video-9x16.html" },
  "thumbnail-16x9": { width: 1280, height: 720, minFontPx: 44, prefix: "thumb", tpl: "thumbnail-16x9.html", maxBytes: 2 * 1024 * 1024 },
};

function parseArgs(argv) {
  const args = { mode: "dark", format: "carousel-4x5", strictWidows: false, asJson: false, forceAlt: false, canary: 0 };
  const pos = [];
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--out") args.out = argv[++i];
    else if (a === "--mode") args.mode = argv[++i];
    else if (a === "--format") args.format = argv[++i];
    else if (a === "--brand-css") args.brandCss = argv[++i];
    else if (a === "--canary") args.canary = Math.max(0, parseInt(argv[++i] || "0", 10) || 0);
    else if (a === "--strict-widows") args.strictWidows = true;
    else if (a === "--force-alt") args.forceAlt = true;
    else if (a === "--json") args.asJson = true;
    else if (a === "-h" || a === "--help") args.help = true;
    else pos.push(a);
  }
  args.spec = pos[0];
  return args;
}

function slideTextLength(s) {
  const parts = [s.headline || "", s.body || "", s.callout || ""];
  if (Array.isArray(s.bullets)) parts.push(...s.bullets.map(String));
  return parts.join(" ").trim().length;
}

function findChromiumExecutable() {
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

function escHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function formatRichText(raw) {
  const safe = escHtml(raw);
  return safe.replace(/==(.+?)==/g, '<span class="hl">$1</span>');
}

function buildBodyHtml(slide) {
  const chunks = [];
  if (slide.body) chunks.push(`<p class="body-text">${formatRichText(slide.body)}</p>`);
  if (Array.isArray(slide.bullets) && slide.bullets.length) {
    const items = slide.bullets.map((b) => `<li>${formatRichText(b)}</li>`).join("");
    chunks.push(`<ul class="bullet-list">${items}</ul>`);
  }
  if (slide.callout) chunks.push(`<div class="card-box"><p class="body-text">${formatRichText(slide.callout)}</p></div>`);
  return chunks.join("\n");
}

function readPngDims(buf) {
  if (buf.length < 24 || buf.toString("ascii", 1, 4) !== "PNG") return null;
  return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
}

function buildBrandCss(spec, brandCssPath) {
  let css = "";
  if (brandCssPath) css += fs.readFileSync(brandCssPath, "utf8") + "\n";
  if (spec.brand_css_vars && typeof spec.brand_css_vars === "object") {
    const vars = Object.entries(spec.brand_css_vars)
      .filter(([k]) => /^--[a-zA-Z0-9_-]+$/.test(k))
      .map(([k, v]) => `  ${k}: ${String(v).replace(/[;{}]/g, "")};`)
      .join("\n");
    if (vars) css += `:root {\n${vars}\n}\n`;
  }
  return css;
}

async function runDomGuards(page, minFontPx) {
  return page.evaluate((minFont) => {
    const frame = document.getElementById("frame");
    const fRect = frame.getBoundingClientRect();
    const errors = [];
    const warnings = [];

    if (frame.scrollHeight > frame.clientHeight + 2) {
      errors.push(`vertical_overflow: scrollHeight=${frame.scrollHeight} > clientHeight=${frame.clientHeight}`);
    }
    if (frame.scrollWidth > frame.clientWidth + 2) {
      errors.push(`horizontal_overflow: scrollWidth=${frame.scrollWidth} > clientWidth=${frame.clientWidth}`);
    }
    for (const el of frame.querySelectorAll("*")) {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && (r.right > fRect.right + 2 || r.bottom > fRect.bottom + 2 || r.left < fRect.left - 2 || r.top < fRect.top - 2)) {
        errors.push(`clipped_child(${el.tagName}.${el.className}): left=${Math.round(r.left)} top=${Math.round(r.top)} right=${Math.round(r.right)} bottom=${Math.round(r.bottom)}`);
        break;
      }
      const st = getComputedStyle(el);
      if (st.backdropFilter && st.backdropFilter !== "none") errors.push(`slop_css: backdrop-filter=${st.backdropFilter}`);
    }
    for (const el of frame.querySelectorAll(".body-text, .bullet-list li")) {
      const px = parseFloat(getComputedStyle(el).fontSize || "0");
      if (px < minFont) errors.push(`font_too_small: ${px}px < ${minFont}px`);
    }
    for (const el of frame.querySelectorAll(".headline, .body-text")) {
      const blockW = el.getBoundingClientRect().width || 1;
      const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      const lines = new Map();
      let node;
      while ((node = walker.nextNode())) {
        const txt = node.nodeValue || "";
        const re = /\S+/g;
        let m;
        while ((m = re.exec(txt))) {
          const range = document.createRange();
          range.setStart(node, m.index);
          range.setEnd(node, m.index + m[0].length);
          const rect = range.getBoundingClientRect();
          const yKey = Math.round(rect.top / 4) * 4;
          if (!lines.has(yKey)) lines.set(yKey, []);
          lines.get(yKey).push({ word: m[0], width: rect.width });
        }
      }
      const sortedLines = [...lines.entries()].sort((a, b) => a[0] - b[0]);
      if (sortedLines.length >= 2) {
        const lastWords = sortedLines[sortedLines.length - 1][1];
        if (lastWords.length === 1 && lastWords[0].word.length <= 10 && lastWords[0].width < blockW * 0.25) {
          warnings.push(`widow_word: "${lastWords[0].word}"`);
        }
      }
    }
    return { scrollHeight: frame.scrollHeight, clientHeight: frame.clientHeight, errors, warnings };
  }, minFontPx);
}

async function renderContactSheet(page, pngPaths, outPath) {
  const thumbs = pngPaths.map((p, idx) => {
    const b64 = fs.readFileSync(p).toString("base64");
    return `<div class="cell"><img src="data:image/png;base64,${b64}" /><span>#${idx + 1} ${path.basename(p)}</span></div>`;
  }).join("");
  const html = `<!DOCTYPE html><html><head><meta charset="utf-8"/><style>
    body{margin:0;padding:24px;background:#111318;color:#e5e7eb;font-family:Inter,Segoe UI,Arial,sans-serif}
    .grid{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}
    .cell{background:#1b1f27;padding:10px;border-radius:8px;display:flex;flex-direction:column;gap:8px;align-items:center}
    img{width:100%;height:auto;border-radius:4px;display:block}
    span{font-size:14px;color:#9ca3af}
  </style></head><body><div class="grid">${thumbs}</div></body></html>`;
  await page.setViewportSize({ width: 1440, height: Math.max(600, Math.ceil(pngPaths.length / 3) * 620) });
  await page.setContent(html, { waitUntil: "load" });
  await page.screenshot({ path: outPath, fullPage: true });
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help || !args.spec || !args.out) {
    console.log("Usage: node scripts/render_carousel.mjs <spec.json> --out <outdir> [--mode dark|light] [--format carousel-4x5|x-card-16x9|video-16x9|video-9x16|thumbnail-16x9] [--canary N] [--brand-css file.css] [--strict-widows] [--json]");
    process.exit(args.help ? 0 : 2);
  }
  const fmt = FORMATS[args.format];
  if (!fmt) {
    console.error(`Unsupported format: ${args.format}`);
    process.exit(2);
  }
  const exePath = findChromiumExecutable();
  if (!exePath) {
    console.error("No Chromium/Chrome/Edge/Brave executable found. Set PLAYWRIGHT_EXECUTABLE_PATH or run npx playwright install chromium.");
    process.exit(2);
  }

  const spec = JSON.parse(fs.readFileSync(args.spec, "utf8").replace(/^\uFEFF/, ""));
  const slides = Array.isArray(spec.slides) ? spec.slides : Array.isArray(spec.cards) ? spec.cards : [];
  if (!slides.length) {
    console.error("Spec JSON must contain a non-empty `slides` (or `cards`) array.");
    process.exit(2);
  }

  const baseCss = fs.readFileSync(path.join(REPO_ROOT, "templates", "carousel", "base.css"), "utf8");
  const tplHtml = fs.readFileSync(path.join(REPO_ROOT, "templates", "carousel", fmt.tpl), "utf8");
  const brandCss = buildBrandCss(spec, args.brandCss);
  const outDir = path.resolve(args.out);
  fs.mkdirSync(outDir, { recursive: true });

  const browser = await chromium.launch({
    executablePath: exePath,
    headless: true,
    args: ["--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage"],
  });

  const slideReports = [];
  const pngPaths = [];
  let allPassed = true;

  const indexedSlides = slides.map((s, idx) => ({ slide: s, idx, len: slideTextLength(s) }));
  const targetSlides = args.canary > 0 && args.canary < slides.length
    ? [...indexedSlides].sort((a, b) => b.len - a.len).slice(0, args.canary).sort((a, b) => a.idx - b.idx)
    : indexedSlides;

  try {
    const page = await browser.newPage({ viewport: { width: fmt.width, height: fmt.height }, deviceScaleFactor: 1 });
    for (const item of targetSlides) {
      const i = item.idx;
      const s = item.slide;
      const slideMode = s.mode || spec.mode || args.mode || "dark";
      const html = tplHtml
        .replace("{{BASE_CSS}}", () => baseCss)
        .replace("{{BRAND_CSS}}", () => brandCss)
        .replace("{{MODE}}", () => escHtml(slideMode))
        .replace("{{KICKER}}", () => escHtml(s.kicker ?? spec.kicker ?? ""))
        .replace("{{SLIDE_NUM}}", () => String(i + 1).padStart(2, "0"))
        .replace("{{SLIDE_TOTAL}}", () => String(slides.length).padStart(2, "0"))
        .replace("{{BADGE}}", () => escHtml(s.badge ?? spec.badge ?? ""))
        .replace("{{HEADLINE}}", () => formatRichText(s.headline ?? ""))
        .replace("{{BODY_HTML}}", () => buildBodyHtml(s))
        .replace("{{FOOTER}}", () => escHtml(s.footer ?? spec.footer ?? ""))
        .replace("{{TAG}}", () => escHtml(s.tag ?? spec.tag ?? ""));

      await page.setViewportSize({ width: fmt.width, height: fmt.height });
      await page.setContent(html, { waitUntil: "load" });
      await page.evaluate(() => document.fonts && document.fonts.ready);
      const guard = await runDomGuards(page, fmt.minFontPx);
      if (args.strictWidows && guard.warnings.length) guard.errors.push(...guard.warnings);

      const fname = `${fmt.prefix}_${String(i + 1).padStart(2, "0")}.png`;
      const outPath = path.join(outDir, fname);
      await page.screenshot({ path: outPath });
      pngPaths.push(outPath);

      const buf = fs.readFileSync(outPath);
      const dims = readPngDims(buf);
      if (buf.length < 10_000) guard.errors.push(`png_too_small: ${buf.length} bytes`);
      if (fmt.maxBytes && buf.length > fmt.maxBytes) guard.errors.push(`png_too_large: ${buf.length} > ${fmt.maxBytes} bytes`);
      if (!dims || dims.width !== fmt.width || dims.height !== fmt.height) {
        guard.errors.push(`dimension_mismatch: ${dims ? `${dims.width}x${dims.height}` : "invalid"} != ${fmt.width}x${fmt.height}`);
      }
      if (guard.errors.length) allPassed = false;

      slideReports.push({
        index: i + 1,
        file: fname,
        bytes: buf.length,
        dimensions: dims,
        scrollHeight: guard.scrollHeight,
        clientHeight: guard.clientHeight,
        errors: guard.errors,
        warnings: guard.warnings,
      });
    }
    await renderContactSheet(page, pngPaths, path.join(outDir, "contact_sheet.png"));
  } finally {
    await browser.close();
  }

  const report = {
    passed: allPassed,
    format: args.format,
    mode: spec.mode || args.mode,
    browser: path.basename(exePath),
    canary: args.canary > 0,
    rendered_count: targetSlides.length,
    slide_count: slides.length,
    contact_sheet: "contact_sheet.png",
    slides: slideReports,
  };
  fs.writeFileSync(path.join(outDir, "render_report.json"), JSON.stringify(report, null, 2) + "\n", "utf8");

  const altPath = path.join(outDir, "alt_text.json");
  if (args.format === "carousel-4x5" && (!fs.existsSync(altPath) || args.forceAlt)) {
    const altPayload = {
      slides: slides.map((s, idx) => {
        const bullets = Array.isArray(s.bullets) ? s.bullets.join("; ") : "";
        const text = [s.headline || "", s.body || "", bullets, s.callout || ""].filter(Boolean).join(" ").trim();
        return { slide: idx + 1, alt: s.alt || text };
      }),
    };
    fs.writeFileSync(altPath, JSON.stringify(altPayload, null, 2) + "\n", "utf8");
  }

  if (args.asJson) console.log(JSON.stringify(report, null, 2));
  else console.log(`[RENDER ${allPassed ? "PASS" : "FAIL"}] ${slides.length} ${args.format} PNG(s) -> ${outDir}`);
  process.exit(allPassed ? 0 : 1);
}

main().catch((err) => {
  console.error(err?.stack || String(err));
  process.exit(2);
});
