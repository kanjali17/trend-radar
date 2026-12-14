// Every story in the Radar's top 50 opens onto a page with content. Run by .github/workflows/live-top50.yml.
//   node scripts/qa/top50.mjs <base-url>
// Prints one line per story (rank, slug, what the page has) and exits 1 if any page is empty or broken.
import { chromium } from "playwright";

const base = (process.argv[2] || "https://trend-radar-indol.vercel.app").replace(/\/$/, "");
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
await page.goto(base + "/", { waitUntil: "networkidle", timeout: 60000 });
const more = page.getByRole("button", { name: /^Show \d+ more$/ });
if (await more.count()) await more.first().click();
await page.waitForTimeout(800);
const slugs = [...new Set(await page.locator('main a[href^="/t/"]').evaluateAll((as) => as.map((a) => a.getAttribute("href"))))]
  .map((h) => h.split("#")[0]).filter((h, i, all) => all.indexOf(h) === i).slice(0, 50);
console.log(`base ${base} · ${slugs.length} stories`);
let bad = 0;
for (const [i, path] of slugs.entries()) {
  const res = await page.goto(base + path, { waitUntil: "domcontentloaded", timeout: 45000 });
  await page.waitForSelector("h1", { timeout: 15000 }).catch(() => {});
  const r = await page.evaluate(() => {
    const art = document.querySelector("article") ?? document.body;
    const text = art.innerText;
    return {
      h1: document.querySelector("h1")?.textContent?.trim() ?? "",
      summary: !/No sourced summary yet|The sourced summary is being written/.test(text),
      links: art.querySelectorAll('a[href^="http"]').length,
    };
  });
  const ok = res?.status() === 200 && r.h1 && (r.summary || r.links > 0);
  if (!ok) bad++;
  console.log(`${ok ? "ok " : "BAD"} #${i + 1} ${path} · status ${res?.status()} · ${r.summary ? "summary" : "links only"} · ${r.links} links · ${r.h1.slice(0, 60)}`);
}
console.log(`${slugs.length - bad} of ${slugs.length} have content`);
await browser.close();
process.exit(bad || slugs.length === 0 ? 1 : 0);
