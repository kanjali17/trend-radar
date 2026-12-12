// Run with Playwright installed. Both URLs must serve the same saved edition.
import { chromium } from "playwright";
import assert from "node:assert/strict";
import { performance } from "node:perf_hooks";
const urls = process.argv.slice(2);
assert.equal(urls.length, 2);
const browser = await chromium.launch();
const results = [];
const failures = [];
let expected;
try {
  for (const width of [390, 1440]) {
    for (let trial = 0; trial < 6; trial++) {
      for (const [side, base] of urls.entries()) {
        const page = await browser.newPage({
          viewport: { width, height: width === 390 ? 844 : 900 },
          reducedMotion: "reduce",
        });
        page.setDefaultTimeout(12000);
        const errors = [];
        page.on("response", (r) => {
          if (r.status() >= 400) errors.push([r.status(), r.url()]);
        });
        page.on("pageerror", (e) => errors.push(e.message));
        page.on("console", (m) => {
          if (m.type() === "error") errors.push(m.text());
        });
        try {
          const start = performance.now();
          const response = await page.goto(base, { waitUntil: "domcontentloaded" });
          assert.equal(response.status(), 200);
          await page.locator(".front .read").waitFor();
          await page.evaluate(async () => {
            await document.fonts.ready;
            await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
          });
          const leadMs = Math.round(performance.now() - start);
          const metrics = await page.evaluate(() => {
            const el = (s) => document.querySelector(s);
            const bottom = (s) => Math.round(el(s).getBoundingClientRect().bottom);
            return {
              title: el(".front h1").innerText,
              second: el(".entry h3").innerText,
              links: [...document.querySelectorAll(".front .byline a")].map((a) => a.href).sort(),
              scroll: Math.max(0, bottom(".entry h3") - innerHeight),
              actionBottom: bottom(".front .read"),
              verdictBottom: bottom(".front [title]"),
              height: innerHeight,
              overflow: document.documentElement.scrollWidth - innerWidth,
            };
          });
          const identity = [metrics.title, metrics.second, metrics.links];
          expected ??= identity;
          assert.deepEqual(identity, expected);
          assert.ok(metrics.links.length && metrics.title && metrics.second);
          assert.equal(metrics.overflow, 0);
          const clicked = performance.now();
          await page.locator(".front .read").click();
          const panel = page.locator('[role="dialog"] article');
          await panel.locator("#sources a").first().waitFor();
          assert.equal(await panel.locator("h1").innerText(), metrics.title);
          const sources = await panel.locator("#sources a").evaluateAll((links) => links.map((a) => a.href));
          assert.ok(metrics.links.every((url) => sources.includes(url)));
          const panelMs = Math.round(performance.now() - clicked);
          assert.deepEqual(errors, []);
          if (trial) results.push({ width, trial, side, leadMs, panelMs, ...metrics });
          else console.error("Unscored warm-up", width, side, metrics);
        } catch (e) {
          failures.push({ width, trial, side, error: String(e), errors });
        } finally {
          await page.close();
        }
      }
    }
  }
} finally {
  await browser.close();
}
console.log(JSON.stringify({ results, failures }, null, 2));
if (failures.length) process.exitCode = 1;
