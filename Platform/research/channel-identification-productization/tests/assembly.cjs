const fs = require("fs"),
  pw = require("playwright-core"),
  assert = require("node:assert/strict"),
  path = require("path");
const url = "http://127.0.0.1:18673",
  out = process.env.SHOTS,
  errors = [],
  log = [],
  runs = {},
  sizes = [];
const drafts = JSON.parse(fs.readFileSync(path.join(out, "drafts.json")));
(async () => {
  const browser = await pw.chromium.launch({
    executablePath: process.env.G6_CHROME,
    headless: true,
  });
  const p = await browser.newPage({
    viewport: { width: 1920, height: 1080 },
    deviceScaleFactor: 1,
    locale: "zh-CN",
  });
  p.setDefaultTimeout(15000);
  p.on("pageerror", (e) => errors.push(String(e)));
  p.on("response", (r) => {
    if (r.request().method() !== "GET" || r.status() >= 400)
      log.push([r.url(), r.status()]);
  });
  p.on("dialog", (d) => d.accept());
  const btn = (name) => p.getByRole("button", { name, exact: true });
  const shot = async (name) => {
    await p.evaluate(() => document.fonts.ready);
    await p.waitForTimeout(300);
    await p.screenshot({ path: path.join(out, name + ".png") });
    fs.appendFileSync(
      path.join(out, "pages.ndjson"),
      JSON.stringify({ name, url: p.url(), viewport: p.viewportSize() }) + "\n",
    );
    console.log(name, p.url());
  };
  const link = p.locator(".ci-binding");
  const check = async () => {
    const res = p.waitForResponse((r) => r.url().endsWith("/preflight"));
    await btn("检查相容性").click();
    const d = await (await res).json();
    await p.locator(".ci-issue").first().waitFor();
    console.log(d.issues.map((i) => [i.code, i.reason]));
    return d;
  };
  async function run(key, repeat = false) {
    const res = p.waitForResponse(
      (r) =>
        r.request().method() === "POST" &&
        r.url().endsWith(repeat ? "/rerun" : "/runs"),
    );
    await btn(repeat ? "按原配置重新运行" : "保存并运行")
      .first()
      .click();
    const r = await res,
      d = await r.json();
    assert.equal(r.status(), 201, JSON.stringify(d));
    runs[key] = d.run_id;
    await p.waitForURL("**/runs/" + d.run_id + "**");
    await btn("查看结果").first().waitFor();
    if (key === "native") await shot("UI12");
    await btn("查看结果").first().click();
    await p.locator(".identified-summary").first().waitFor();
    assert.match(
      await p.locator(".identified-summary").first().innerText(),
      /N11 → N10/,
    );
    if (key === "native") {
      await shot("UI13-overview");
      await p.getByRole("tab", { name: "波形通信", exact: true }).click();
      await p.getByLabel("波形接收范围").selectOption("target");
      await shot("UI13");
      await p.getByRole("tab", { name: "探测融合", exact: true }).click();
      await shot("UI13-fusion");
    } else {
      if (repeat)
        await p.locator(".identified-summary summary").first().click();
      await shot(repeat ? "UI14" : "replay-result");
    }
  }
  try {
    for (const k of ["native", "controlled"]) {
      await p.goto(url + "/workspace/experiment?draft=" + drafts[k]);
      await btn("通信仿真方式").click();
      await link.waitFor();
      if (!(await link.evaluate((e) => e.open)))
        await link.locator("summary").click();
      const sel = link.getByLabel("已发布信道与版本");
      const opt = sel.locator("option:not([disabled])").nth(1);
      await sel.selectOption(await opt.getAttribute("value"));
      await p.getByLabel("覆盖发送节点").selectOption("11");
      await p.getByLabel("覆盖接收节点").selectOption("10");
      await p.locator('g[aria-label="指定链路信道"]').waitFor();
      if (k === "native") {
        const adv = p
          .locator("summary")
          .filter({ hasText: "通信设备参数" })
          .first();
        await adv.click();
        const fc = p.getByLabel("中心频率（Hz）", { exact: true });
        await fc.fill("6000");
        assert.ok(!(await check()).can_run_after_ack);
        await p.locator(".ci-issue.BLOCK").first().scrollIntoViewIfNeeded();
        await shot("UI11");
        await fc.fill("25000");
        await adv.click();
        assert.ok((await check()).can_run_without_ack);
        for (const [width, height] of [
          [1280, 800],
          [1440, 900],
          [1920, 1080],
        ]) {
          await p.setViewportSize({ width, height });
          await p.waitForTimeout(160);
          const a = await p.evaluate(() =>
            [
              document.documentElement,
              ...document.querySelectorAll("main,.ci-binding"),
            ].map((e) => e.scrollWidth - e.clientWidth),
          );
          sizes.push({ width, a });
          assert.ok(
            a.every((n) => n <= 2),
            JSON.stringify(a),
          );
        }
        await link.evaluate((e) => e.scrollIntoView({ block: "center" }));
        await shot("UI09");
      } else {
        assert.ok(!(await check()).can_run_after_ack);
        await link.getByLabel("使用策略").selectOption("counterfactual_static");
        assert.ok((await check()).can_run_after_ack);
        assert.ok(await btn("保存并运行").isDisabled());
        await link
          .locator("textarea")
          .fill("在 80 m 固定链路复用 60 m 响应，观察几何差异");
        await link.locator("input[type=checkbox]").check();
        for (const [width, height] of [
          [1280, 800],
          [1440, 900],
          [1920, 1080],
        ]) {
          await p.setViewportSize({ width, height });
          await link.locator(".ci-confirm").scrollIntoViewIfNeeded();
          const rect = await link.evaluate((e) => {
            const panel = e.closest("section");
            const tabs = e
              .closest(".experiment-inspector")
              .querySelector(".inspector-tabs");
            const box = e
              .querySelector(".ci-confirm input")
              .getBoundingClientRect();
            const label = e
              .querySelector(".ci-confirm")
              .getBoundingClientRect();
            return {
              formTop: panel.getBoundingClientRect().top,
              tabsBottom: tabs.getBoundingClientRect().bottom,
              boxWidth: box.width,
              boxHeight: box.height,
              offset: box.left - label.left,
              visible:
                box.top >= panel.getBoundingClientRect().top - 1 &&
                box.bottom <= panel.getBoundingClientRect().bottom + 1,
            };
          });
          console.log("controlled", width, JSON.stringify(rect));
          assert.ok(rect.formTop >= rect.tabsBottom - 1 && rect.visible);
          assert.ok(
            rect.boxWidth === 16 &&
              rect.boxHeight === 16 &&
              Math.abs(rect.offset) <= 2,
          );
        }
        await shot("UI10");
      }
      await run(k);
      if (k === "native") {
        await p.goto(url + "/runs/" + runs.native);
        await run("repeat", true);
      }
    }
    assert.deepEqual(errors, []);
  } catch (e) {
    console.error(
      e,
      errors,
      log.slice(-6),
      (await p.locator("body").innerText()).slice(-550),
    );
    await shot("debug");
    process.exitCode = 1;
  } finally {
    fs.writeFileSync(
      path.join(out, "assembly.json"),
      JSON.stringify(
        { browser: browser.version(), runs, errors, log, sizes },
        null,
        2,
      ),
    );
    await browser.close();
  }
})();
