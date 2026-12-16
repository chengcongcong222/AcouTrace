// On freshly created practice drafts check v2 availability without saving or submitting.
const {chromium} = require("playwright-core");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const root = process.env.SHOTS+"/demo";
const host = "http://127.0.0.1:18673";
async function inspect(){
  const info = await (await fetch(host+"/system/info")).json();
  assert.equal(info.release_id,"channel-rc-isolated");
  const browser = await chromium.launch({executablePath:process.env.G6_CHROME});
  const report = {};
  try {
    for(const [label,url] of Object.entries(JSON.parse(fs.readFileSync(root+"/links.json")))){
      assert.equal(new URL(url).origin,host);
      const page = await browser.newPage({locale:"zh-CN"});
      page.setDefaultTimeout(8000);
      await page.goto(url);
      await page.getByRole("button",{name:"通信仿真方式",exact:true}).click();
      const panel = page.locator(".ci-binding");
      await panel.waitFor();
      if (!await panel.evaluate(e=>e.open)) await panel.locator("summary").click();
      const select = panel.getByLabel("已发布信道与版本");
      const v2 = select.locator("option:not([disabled])").filter({hasText:/· v2$/});
      const option = await v2.textContent();
      await select.selectOption(await v2.getAttribute("value"));
      await panel.getByLabel("覆盖发送节点").selectOption("11");
      await panel.getByLabel("覆盖接收节点").selectOption("10");
      if(label==="controlled") await panel.getByLabel("使用策略").selectOption("counterfactual_static");
      const reply = page.waitForResponse(r=>r.url().endsWith("/preflight"));
      await panel.getByRole("button",{name:"检查相容性"}).click();
      const result = await (await reply).json();
      assert.ok(result.can_run_after_ack);
      assert.equal(result.can_run_without_ack,label==="native");
      report[label] = {option,issues:result.issues};
      await page.close();
    }
    fs.writeFileSync(root+"/preflight.json",JSON.stringify(report,null,2)+"\n");
    console.log(report);
  } finally {await browser.close();}
}
inspect().catch(e=>{console.error(e);process.exitCode=1;});
