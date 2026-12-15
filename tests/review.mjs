// Exercise a built viewer against an isolated studio. Run from the repository root.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import path from "node:path";
import { once } from "node:events";
import { randomUUID } from "node:crypto";
import { chromium } from "playwright";
import { findChromiumExecutable } from "../scripts/browser_path.mjs";

const restartCheck = process.argv.includes("--check-restart");
const root = process.cwd();
const temp = path.join(root, "temp");
fs.mkdirSync(temp, { recursive: true });
const studio = restartCheck ? process.env.CONTENTY_STUDIO : fs.mkdtempSync(path.join(temp, "review-"));
assert.equal(path.dirname(studio), temp);
assert.ok(path.basename(studio).startsWith("review-"));
const job = path.join(studio, "jobs", "demo");
const review = path.join(job, "06-metadata", "review");
const video = path.join(job, "02-cut", "draft.mp4");
const manifest = path.join(job, "07-publish", "publish-manifest.json");
const state = JSON.stringify({ job_id: "demo", format: "recorded", channel_id: "test", topic: "Sample edit" });
const list = () => fs.readdirSync(review).filter((x) => x.endsWith(".json"))
  .map((x) => JSON.parse(fs.readFileSync(path.join(review, x), "utf8")));
function fixture() {
  for (const d of ["00-source", "01-raw", "02-cut", "03-graphics", "06-metadata", "07-publish"]) {
    fs.mkdirSync(path.join(job, d), { recursive: true });
  }
  fs.writeFileSync(path.join(job, "state.json"), state);
  fs.writeFileSync(manifest, '{"qc_summary":{"director_approved":false}}');
  fs.writeFileSync(path.join(job, "01-raw", "original.mp4"), "original");
  fs.writeFileSync(path.join(job, "00-source", "outline.md"), "The opening.\n\nThe second paragraph.");
  fs.writeFileSync(path.join(job, "00-source", "İçerik notları.md"), "İkinci çeyrek.");
  execFileSync("ffmpeg", ["-v", "error", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=24:duration=4",
    "-c:v", "libx264", "-pix_fmt", "yuv420p", video]);
  for (const [name, color] of [["a","navy"], ["b","teal"]]) {
    execFileSync("ffmpeg", ["-v", "error", "-f", "lavfi", "-i", "color=" + color + ":size=640x360",
      "-frames:v", "1", path.join(job, "03-graphics", name + ".png")]);
  }
  fs.mkdirSync(path.join(studio, "jobs", "empty"));
  fs.writeFileSync(path.join(studio, "jobs", "empty", "state.json"), state.replace("demo", "empty"));
}

process.env.CONTENTY_STUDIO = studio;
process.env.NEXT_TELEMETRY_DISABLED = "1";
process.chdir(path.join(root, "web"));
const next = createRequire(path.resolve("package.json"))("next");
const app = next({ dev: false, hostname: "127.0.0.1" });
const server = createServer(app.getRequestHandler());
let browser;
try {
  if (!restartCheck) fixture();
  await app.prepare();
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const base = "http://127.0.0.1:" + server.address().port;
  if (restartCheck) {
    const res = await fetch(base + "/jobs/empty?tab=review", { signal: AbortSignal.timeout(8000) });
    assert.equal(res.status, 200);
    assert.ok((await res.text()).includes("Preserve on lost response."));
    console.log("PASS feedback survives a restart in a fresh server process");
  } else {
    await checkViewer(base);
  }
} catch (error) {
  console.error(error);
  process.exitCode = 1;
} finally {
  await browser?.close();
  server.closeAllConnections();
  server.close();
  await app.close();
  process.chdir(root);
  if (!restartCheck) {
    try {
      if (!process.exitCode) execFileSync(process.execPath, ["tests/review.mjs", "--check-restart"], {
        cwd: root, stdio: "inherit", timeout: 20000, windowsHide: true,
      });
    } catch (error) {
      console.error(error);
      process.exitCode = 1;
    } finally {
      if (path.dirname(fs.realpathSync(studio)) === fs.realpathSync(temp) && path.basename(studio).startsWith("review-")) {
        fs.rmSync(studio, { recursive: true, force: true, maxRetries: 3 });
      }
    }
  }
}

async function checkViewer(base) {
  browser = await chromium.launch({ executablePath: findChromiumExecutable() });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, colorScheme: "light" });
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(base + "/jobs/demo");
  const tab = page.getByRole("link", { name: "Review", exact: true });
  assert.equal(await tab.count(), 1, "Job must expose the Review tab");
  await tab.click();
  await page.waitForURL(/tab=review/);
  if (process.env.REVIEW_DEBUG) console.log((await page.locator("main").innerText()).slice(-600), errors);
  const file = page.getByRole("combobox", { name: "Review item" });
  await file.selectOption("02-cut/draft.mp4");
  const player = page.locator("video");
  await page.waitForFunction(() => document.querySelector("video")?.readyState >= 1);
  await player.evaluate((v) => { v.currentTime = 1.25; });
  const note = page.getByRole("textbox", { name: "Feedback" });
  const action = page.getByRole("combobox", { name: "Decision" });
  const save = page.getByRole("button", { name: "Save feedback" });
  await note.fill("Keep this pause.");
  const firstRequest = page.waitForRequest((r) => r.method() === "POST");
  await save.click();
  const request = await firstRequest;
  const jump = page.getByRole("button", { name: /00:01.250/ });
  await jump.waitFor();
  assert.equal(list().length, 1);
  assert.equal(list()[0].atMs, 1250);
  const headers = await request.allHeaders();
  const data = request.postDataBuffer();
  async function replay(body = data) {
    const response = await page.request.post(request.url(), { headers, data: body });
    assert.ok(response.ok());
    return response.text();
  }
  assert.match(await replay(), /"status":"saved"/);
  assert.equal(list().length, 1);
  await page.reload();
  await player.evaluate((v) => { v.currentTime = 0; });
  await jump.click();
  await page.waitForFunction(() => Math.abs(document.querySelector("video").currentTime - 1.25) < 0.01);
  console.log("PASS timecode, replay, reload and seek");

  async function decide(type, text, count) {
    await action.selectOption(type);
    await note.fill(text);
    await save.click();
    await page.getByText(text, { exact: true }).first().waitFor();
    assert.equal(list().length, count);
  }
  await decide("reject", "Remove this scene.", 2);
  await decide("accept", "Keep the revision.", 3);
  await page.getByText("Superseded", { exact: true }).waitFor();
  await decide("favorite", "Great timing.", 4);
  await file.selectOption("00-source/outline.md");
  await page.getByText("The second paragraph.", { exact: true }).click();
  await decide("comment", "Shorten the explanation.", 5);
  assert.equal(list().find((r) => r.note.startsWith("Shorten")).paragraph, 2);
  await file.selectOption("03-graphics/a.png");
  await decide("thumbnail", "Try the first cover.", 6);
  await file.selectOption("03-graphics/b.png");
  await decide("thumbnail", "Use this cover instead.", 7);
  await page.getByText("Selected thumbnail", { exact: true }).first().waitFor();
  assert.match(await page.locator(".review-cover").innerText(), /03-graphics\/b.png/);
  console.log("PASS editorial decisions, favorite, paragraph and thumbnail selections");

  for (const [width, colorScheme] of [[1440, "light"], [390, "dark"], [390, "light"], [1440, "dark"]]) {
    await page.setViewportSize({ width, height: 900 });
    await page.emulateMedia({ colorScheme, reducedMotion: "reduce" });
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    assert.equal(await save.evaluate((button) => getComputedStyle(button).transform), "none");
    await file.focus();
    await page.keyboard.press("Tab");
    assert.ok(await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle !== "none"));
    await page.evaluate(() => window.scrollTo(0, 0));
    if (process.env.REVIEW_SHOTS) await page.screenshot({ path: path.join(temp, "review-" + width + "-" + colorScheme + ".png"), fullPage: true });
  }
  assert.equal(fs.readFileSync(path.join(job, "state.json"), "utf8"), state);
  assert.equal(fs.readFileSync(manifest, "utf8"), '{"qc_summary":{"director_approved":false}}');
  assert.equal(fs.readFileSync(path.join(job, "01-raw", "original.mp4"), "utf8"), "original");
  await page.goto(base + "/jobs/empty?tab=review");
  assert.ok(await action.isDisabled());
  assert.equal(await action.inputValue(), "comment");
  await note.fill("Start with an example.");
  await save.click();
  await page.getByText("Start with an example.", { exact: true }).waitFor();
  const emptyDir = path.join(studio, "jobs", "empty", "06-metadata", "review");
  const emptyFiles = fs.readdirSync(emptyDir);
  assert.equal(emptyFiles.length, 1);
  assert.equal(JSON.parse(fs.readFileSync(path.join(emptyDir, emptyFiles[0]), "utf8")).target, "");
  assert.equal(list().length, 7);
  console.log("PASS whole-job comment with disabled decision selector");
  await page.goto(base + "/jobs/demo?tab=review");
  const firstId = list().find((entry) => entry.note === "Keep this pause.").id;
  const nextId = randomUUID();
  const fresh = data.toString().replace(firstId, nextId);
  assert.ok(fresh.includes(nextId));
  const responses = await Promise.all([replay(fresh), replay(fresh)]);
  for (const response of responses) assert.match(response, /"status":"saved"/);
  assert.equal(list().length, 8);
  assert.match(await replay(fresh.replace("Keep this pause.", "Drop this pause.")), /"code":"CONFLICT"/);
  await file.selectOption("02-cut/draft.mp4");
  await note.fill("Yeni sürüm gelince kaybolmasın.");
  fs.appendFileSync(video, "changed");
  await page.getByText(/The file changed/).waitFor();
  assert.equal(await note.inputValue(), "Yeni sürüm gelince kaybolmasın.");
  assert.ok(await save.isDisabled());
  assert.match(await replay(), /"status":"saved"/);
  assert.match(await replay(fresh.replace(nextId, randomUUID())), /"code":"STALE"/);
  assert.equal(list().length, 8);
  console.log("PASS concurrent submissions, conflict, lost response, live refresh and stale revisions");
  await page.reload();
  await file.selectOption("00-source/İçerik notları.md");
  await page.getByText("İkinci çeyrek.", { exact: true }).click();
  await decide("comment", "Örneği değiştir.", 9);
  const seed = list().find((entry) => entry.note === "Örneği değiştir.");
  for (let n = 0; n < 101; n++) {
    const id = randomUUID();
    const createdAt = new Date(Date.parse(seed.createdAt) + 1000 + n).toISOString();
    fs.writeFileSync(path.join(review, id + ".json"), JSON.stringify({ ...seed, id, createdAt, note: "Entry " + n }));
  }
  fs.writeFileSync(path.join(review, "broken.json"), "{");
  await page.reload();
  await page.getByText("Entry 100", { exact: true }).waitFor();
  await page.getByText(/unreadable feedback/).waitFor();
  assert.match(await page.locator(".review-cover").innerText(), /03-graphics\/b.png/);
  await page.getByRole("button", { name: "Show earlier feedback" }).click();
  await page.getByText("Keep this pause.", { exact: true }).first().waitFor();
  assert.equal(await page.locator(".review-entry").count(), 110);
  assert.ok(await page.getByText("Earlier version", { exact: true }).count() >= 4);
  assert.equal(await page.getByRole("button", { name: /00:01.250/ }).count(), 0);
  console.log("PASS Turkish filenames, malformed records and persistent thumbnail across long history");
  const linked = path.join(studio, "jobs", "linked");
  fs.mkdirSync(path.join(linked, "06-metadata"), { recursive: true });
  fs.writeFileSync(path.join(linked, "state.json"), state.replace("demo", "linked"));
  const junction = path.join(linked, "06-metadata", "review");
  fs.symlinkSync(emptyDir, junction, "junction");
  await page.goto(base + "/jobs/linked?tab=review");
  await page.getByRole("alert").filter({ hasText: /unsafe/i }).waitFor();
  assert.ok(await save.isDisabled());
  assert.deepEqual(fs.readdirSync(emptyDir), emptyFiles);
  fs.unlinkSync(junction);
  console.log("PASS unsafe review directory refused");
  fs.writeFileSync(junction, "Not a directory");
  await page.reload();
  await page.getByRole("alert").filter({ hasText: /unsafe/i }).waitFor();
  assert.ok(await save.isDisabled());
  fs.writeFileSync(path.join(linked, "state.json"), state);
  await page.reload();
  await page.getByRole("alert").filter({ hasText: /Review unavailable/ }).waitFor();
  await page.goto(base + "/jobs/empty?tab=review");
  await page.getByText("Start with an example.", { exact: true }).waitFor();
  const reopened = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
  reopened.setDefaultTimeout(5000);
  await reopened.goto(base + "/jobs/empty?tab=review");
  await reopened.getByText("Start with an example.", { exact: true }).waitFor();
  await reopened.getByRole("textbox", { name: "Feedback" }).fill("Mobil görüş.");
  await reopened.getByRole("button", { name: "Save feedback" }).tap();
  await reopened.getByText("Mobil görüş.", { exact: true }).waitFor();
  await reopened.close();
  await page.getByText("Mobil görüş.", { exact: true }).waitFor();
  assert.equal(fs.readdirSync(emptyDir).length, 2);
  console.log("PASS invalid folder, mismatched job identity, reopened browser, mobile save and cross-tab refresh");
  let dropped = false;
  await page.route("**/jobs/empty**", async (route) => {
    if (dropped || route.request().method() !== "POST") return route.continue();
    dropped = true;
    const sent = await route.fetch();
    assert.match(await sent.text(), /"status":"saved"/);
    await route.abort("failed");
  });
  await note.fill("Preserve on lost response.");
  await save.click();
  await page.getByText(/Save unconfirmed/).waitFor();
  assert.equal(fs.readdirSync(emptyDir).length, 3);
  await save.click();
  await page.getByText("Saved", { exact: true }).waitFor();
  assert.equal(fs.readdirSync(emptyDir).length, 3);
  console.log("PASS dropped response and explicit retry");

  const access = fs.accessSync;
  try {
    fs.accessSync = (name, mode) => {
      if (name === emptyDir) throw Object.assign(new Error("Test permission denial"), { code: "EACCES" });
      return access(name, mode);
    };
    await page.reload();
    await page.getByRole("alert").filter({ hasText: /inaccessible/ }).waitFor();
    assert.ok(await save.isDisabled());
  } finally {
    fs.accessSync = access;
  }
  const unlink = fs.unlinkSync;
  let denied = false;
  try {
    fs.unlinkSync = (name) => {
      if (path.dirname(name) === emptyDir && name.endsWith(".tmp")) {
        denied = true;
        throw Object.assign(new Error("Test delayed unlink"), { code: "EBUSY" });
      }
      unlink(name);
    };
    await page.reload();
    await note.fill("Saved despite delayed cleanup.");
    await save.click();
    await page.getByText("Saved", { exact: true }).waitFor();
    assert.ok(denied);
    assert.equal(fs.readdirSync(emptyDir).filter((x) => x.endsWith(".json")).length, 4);
  } finally {
    fs.unlinkSync = unlink;
  }
  console.log("PASS simulated directory denial and temporary unlink failure");
  const full = path.join(studio, "jobs", "full");
  const fullRecords = path.join(full, "06-metadata", "review");
  fs.mkdirSync(fullRecords, { recursive: true });
  fs.writeFileSync(path.join(full, "state.json"), state.replace("demo", "full"));
  await page.goto(base + "/jobs/full?tab=review");
  await note.fill("Last pending submission");
  for (let n = 0; n < 4096; n++) {
    const id = randomUUID();
    const entry = { ...seed, id, target: "", revision: "job", paragraph: null, jobId: "full", note: "Comment " + n };
    fs.writeFileSync(path.join(fullRecords, id + ".json"), JSON.stringify(entry));
  }
  await page.reload();
  await page.getByRole("alert").filter({ hasText: /history is full/ }).waitFor();
  assert.ok(await save.isDisabled());
  assert.equal(await page.locator(".review-entry").count(), 100);
  assert.equal(fs.readdirSync(fullRecords).length, 4096);
  console.log("PASS readable history at capacity");
  await page.close();
  assert.deepEqual(errors, []);
  console.log("PASS layout, focus, job isolation and unchanged source and approval files");
}
