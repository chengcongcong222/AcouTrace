const fs = require("fs"),
  pw = require("playwright-core"),
  assert = require("node:assert/strict"),
  path = require("path");
const url = "http://127.0.0.1:18673",
  out = process.env.SHOTS,
  errors = [],
  log = [],
  sizes = [];
fs.mkdirSync(out, { recursive: true });
(async () => {
  const browser = await pw.chromium.launch({
    executablePath: process.env.G6_CHROME,
    headless: true,
  });
  const p = await browser.newPage({
    viewport: { width: 1920, height: 1080 },
    deviceScaleFactor: 1,
    locale: "zh-CN",
    acceptDownloads: true,
  });
  p.setDefaultTimeout(8500);
  p.on("pageerror", (e) => errors.push(String(e)));
  p.on("response", (r) => {
    if (r.request().method() !== "GET" || r.status() >= 400)
      log.push([r.url(), r.status()]);
  });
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
  const widths = async (view) => {
    for (const [width, height] of [
      [1280, 800],
      [1440, 900],
      [1920, 1080],
    ]) {
      await p.setViewportSize({ width, height });
      await p.waitForTimeout(80);
      const a = await p.evaluate(() =>
        [
          document.documentElement,
          ...document.querySelectorAll("main,.ci-grid,.ci-grid>*"),
        ].map((e) => e.scrollWidth - e.clientWidth),
      );
      sizes.push({ view, width, a });
      assert.ok(
        a.every((n) => n < 3),
        JSON.stringify(a),
      );
    }
  };
  try {
    await p.goto(url + "/workspace/channel-identification");
    await btn("＋ 导入标准数据包").waitFor();
    await shot("UI01");
    for (const tag of ["bellhop", "green"]) {
      await btn("＋ 导入标准数据包").click();
      if (tag === "bellhop")
        await p
          .getByLabel("标准 ZIP")
          .setInputFiles(
            path.resolve(
              __dirname,
              "../../../backend/src/ns3_factory_backend/identification/demos/bellhop.channel.zip",
            ),
          );
      else await btn("导入 Green 示例").click();
      await p.locator("dialog").waitFor({ state: "hidden" });
      await p.locator(".ci-chart svg").first().waitFor();
      if (tag === "bellhop") {
        await widths("data");
        await shot("UI02");
        await p.getByLabel("数据区间").selectOption("1");
        await shot("UI03");
      }
      await btn("进入信道辨识").click();
      await btn("开始辨识").click();
      await btn("独立下扫频").waitFor();
      await p.locator(".ci-chart svg").first().waitFor();
      if (tag === "bellhop") {
        await widths("solve");
        await p.getByText("辨识已完成", { exact: true }).first().waitFor();
        await btn("独立 BFSK").waitFor();
        const response = p.locator(".ci-chart svg").first();
        assert.match(await response.textContent(), /声压比/);
        assert.match(await response.textContent(), /相对时延/);
        const ticks = (
          await response.locator("text[x='84']").allTextContents()
        ).map(Number);
        assert.equal(ticks.length, 6);
        assert.equal(Math.min(...ticks), 0);
        console.log("CIR magnitude ticks", ticks);
        await shot("UI04");
        await btn("时延功率谱").click();
        await shot("UI05-pdp");
        await btn("频率响应").click();
        await shot("UI05");
        await p.getByLabel("结果分量").selectOption("相位");
        await shot("UI05-phase");
        await p.getByLabel("结果分量").selectOption("幅度");
        await btn("独立下扫频").click();
        await shot("UI06");
        for (const ext of ["CSV", "SVG", "PNG"]) {
          let dl = p.waitForEvent("download");
          await btn(ext).click();
          await (
            await dl
          ).saveAs(path.join(out, "prediction." + ext.toLowerCase()));
        }
        await p.reload();
        await btn("进入一致性评价").waitFor();
      }
      await btn("进入一致性评价").click();
      if (tag === "bellhop") {
        await widths("quality");
        await shot("UI07");
      }
      await btn("校验发布资格").click();
      await btn("发布信道资源").click();
      await btn("查看来源任务").waitFor();
      if (tag === "bellhop") {
        await widths("asset");
        await shot("UI08");
        await p.getByRole("link", { name: "在实验中使用 →" }).waitFor();
      } else {
        await shot("UI15");
        assert.equal(
          await p.getByRole("link", { name: "在实验中使用 →" }).count(),
          0,
        );
      }
    }
    assert.deepEqual(errors, []);
  } catch (e) {
    console.error(
      e,
      await p
        .locator("body")
        .innerText()
        .then((s) => s.slice(-850)),
    );
    await shot("debug");
    process.exitCode = 1;
  } finally {
    fs.writeFileSync(
      path.join(out, "resources.json"),
      JSON.stringify({ errors, log, sizes }, null, 2),
    );
    await browser.close();
  }
})();
