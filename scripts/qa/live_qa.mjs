// Live-site QA and demo recording. Run by .github/workflows/live-qa.yml (manual only).
//   node scripts/qa/live_qa.mjs <base-url> <out-dir>
// Writes out/report.json, out/*.jpg screenshots and out/demo.webm (desktop walkthrough).
import { chromium, devices } from "playwright";
import fs from "node:fs";

const base = (process.argv[2] || "https://trend-radar-indol.vercel.app").replace(/\/$/, "");
const out = process.argv[3] || "qa-out";
fs.mkdirSync(out, { recursive: true });
const report = { base, pages: [], notes: [] };
const pause = (ms) => new Promise((r) => setTimeout(r, ms));

async function audit(page, name, path) {
  const errors = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text().slice(0, 200)));
  page.on("pageerror", (e) => errors.push(String(e).slice(0, 200)));
  const res = await page.goto(base + path, { waitUntil: "networkidle", timeout: 45000 });
  await pause(800);
  const m = await page.evaluate(() => {
    const vw = window.innerWidth;
    const wide = [...document.querySelectorAll("body *")]
      .filter((el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.right > vw + 1 && getComputedStyle(el).position !== "fixed"; })
      .filter((el) => !el.closest("[data-scroll-x], .overflow-x-auto, .snap-x"))
      .slice(0, 5).map((el) => `${el.tagName.toLowerCase()}.${String(el.className).slice(0, 60)}`);
    const small = [...document.querySelectorAll("a, button")]
      .filter((el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && (r.height < 24 || r.width < 24); })
      .length;
    return { vw, scrollW: document.documentElement.scrollWidth, wide, smallTargets: small, h1: document.querySelector("h1")?.textContent?.trim() ?? null,
             text: document.body.innerText.slice(0, 400) };
  });
  await page.screenshot({ path: `${out}/${name}.jpg`, type: "jpeg", quality: 60, fullPage: false });
  report.pages.push({ name, path, status: res?.status(), ...m, errors: [...new Set(errors)] });
}

const browser = await chromium.launch();

// 1. Phone pass (iPhone 13) and desktop pass, first visit (onboarding shows).
for (const [label, ctxOpts] of [["phone", devices["iPhone 13"]], ["desktop", { viewport: { width: 1440, height: 900 } }]]) {
  const ctx = await browser.newContext(ctxOpts);
  const page = await ctx.newPage();
  await audit(page, `${label}-home-first-visit`, "/");
  // Pick two interests and finish the tour if it shows.
  for (const name of ["LLM apps", "Python"]) { const b = page.getByRole("button", { name, exact: true }).first(); if (await b.count()) await b.click().catch(() => {}); }
  const tour = page.getByRole("button", { name: /Show me around|Next: quick tour/i });
  if (await tour.count()) {
    await tour.click();
    for (let i = 0; i < 3; i++) { await pause(400); await page.screenshot({ path: `${out}/${label}-tour-${i + 1}.jpg`, type: "jpeg", quality: 60 });
      const next = page.getByRole("button", { name: /^(Next|Done)$/ }).first(); if (await next.count()) await next.click().catch(() => {}); }
  } else report.notes.push(`${label}: no welcome card`);
  await audit(page, `${label}-home`, "/");
  await audit(page, `${label}-rising`, "/?sort=rising");
  await audit(page, `${label}-brief`, "/brief");
  await audit(page, `${label}-scorecard`, "/scorecard");
  await audit(page, `${label}-concepts`, "/concepts");
  await page.goto(base + "/", { waitUntil: "networkidle" });
  const firstHref = async (sel) => ((await page.locator(sel).count()) ? page.locator(sel).first().getAttribute("href") : null);
  const trend = await firstHref('a[href^="/t/"]');
  const post = await firstHref('a[href^="/b/"]');
  if (!trend) report.notes.push(`${label}: no trend links on the Radar`);
  if (trend) await audit(page, `${label}-trend`, trend);
  if (post) await audit(page, `${label}-breakout`, post);
  const feed = await page.request.get(base + "/feed.xml");
  report.feed = { status: feed.status(), type: feed.headers()["content-type"], items: ((await feed.text()).match(/<item>/g) || []).length };
  await ctx.close();
}

// 2. Desktop walkthrough video for the README GIF (returning visitor: onboarding already done).
const ctx = await browser.newContext({ viewport: { width: 1280, height: 760 }, recordVideo: { dir: out, size: { width: 1280, height: 760 } } });
await ctx.addInitScript(() => { try { localStorage.setItem("tr.onboarded", JSON.stringify("done")); } catch {} });
const page = await ctx.newPage();
await page.goto(base + "/", { waitUntil: "networkidle" });
const skip = page.getByRole("button", { name: /^Skip$/ }); if (await skip.count()) await skip.first().click().catch(() => {});
await pause(1500);
await page.mouse.wheel(0, 350); await pause(1200);
await page.getByRole("button", { name: "Models", exact: true }).first().click({ timeout: 3000 }).catch(() => {}); await pause(1300);
await page.getByRole("button", { name: "All", exact: true }).first().click({ timeout: 3000 }).catch(() => {}); await pause(800);
await page.mouse.wheel(0, -350); await pause(600);
await page.locator('a[href^="/t/"]').first().click({ timeout: 5000 }).catch(() => {}); await pause(2200);
const panel = page.locator('[role="dialog"], aside, main').last();
await panel.hover().catch(() => {});
for (let i = 0; i < 4; i++) { await page.mouse.wheel(0, 380); await pause(900); }
const chip = page.locator("a[href^='#src-'], button:has-text('1')").first(); await chip.click({ timeout: 3000 }).catch(() => {}); await pause(1500);
await page.keyboard.press("Escape").catch(() => {}); await pause(800);
await page.goto(base + "/brief", { waitUntil: "networkidle" }); await pause(1800);
await page.mouse.wheel(0, 500); await pause(1500);
const vpath = await page.video().path();
await ctx.close();
fs.renameSync(vpath, `${out}/demo.webm`);
await browser.close();
fs.writeFileSync(`${out}/report.json`, JSON.stringify(report, null, 1));
console.log(`pages=${report.pages.length} feed=${JSON.stringify(report.feed)}`);
