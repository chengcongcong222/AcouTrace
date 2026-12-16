// Read-only checks against the restarted candidate, using its own captured URLs.
const fs = require("node:fs");
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");
const host = "http://127.0.0.1:18673";
async function check() {
  const info = await (await fetch(host + "/system/info")).json();
  assert.equal(info.release_id, "channel-rc-isolated");
  const rows = fs.readFileSync(process.env.SHOTS + "/pages.ndjson", "utf8")
    .trim().split("\n").map(line => JSON.parse(line));
  const browser = await chromium.launch({ executablePath: process.env.G6_CHROME });
  const results = { source: info.build.source_revision, errors: [], views: [] };
  try {
    const page = await browser.newPage({ locale: "zh-CN" });
    page.setDefaultTimeout(8500);
    page.on("pageerror", e => results.errors.push(String(e)));
    for (const [width, height] of [[1280,800],[1440,900],[1920,1080]]) {
      await page.setViewportSize({width,height});
      for (const key of ["UI02","UI14","replay-result"]) {
        const url = rows.find(r => r.name === key).url;
        assert.equal(new URL(url).origin, host);
        await page.goto(url);
        if (key === "UI02") {
          const button = page.getByRole("button", {name:"＋ 导入标准数据包",exact:true});
          await button.focus();
          await page.keyboard.press("Enter");
          const dialog = page.getByRole("dialog");
          await dialog.waitFor();
          await page.keyboard.press("Tab");
          assert.ok(await dialog.evaluate(d => d.contains(document.activeElement)));
          await page.keyboard.press("Escape");
          await dialog.waitFor({state:"hidden"});
          assert.ok(await button.evaluate(b => b === document.activeElement));
        } else {
          await page.getByRole("button",{name:"查看结果",exact:true}).first().click();
          const card = page.locator(".identified-summary").first();
          await card.waitFor();
          assert.match(await card.innerText(), /N11 → N10/);
        }
        await page.evaluate(() => document.fonts.ready);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
        results.views.push({key,width,height,overflow});
        assert.ok(overflow <= 1);
      }
    }
    assert.deepEqual(results.errors, []);
    console.log(JSON.stringify(results,null,2));
  } finally { await browser.close(); }
}
check().catch(e => { console.error(e);process.exitCode=1; });
