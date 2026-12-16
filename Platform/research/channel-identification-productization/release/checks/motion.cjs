// Read-only UI check on the restarted isolated service.
const {chromium} = require("playwright-core");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const root = process.env.SHOTS;
const url = "http://127.0.0.1:18673";
const read = (name) => JSON.parse(fs.readFileSync(root+"/"+name+".json", "utf8"));
async function inspect() {
  const info = await (await fetch(url + "/system/info")).json();
  assert.equal(info.release_id, "channel-rc-isolated");
  assert.equal(info.build.source_revision, read("system").build.source_revision);
  const browser = await chromium.launch({executablePath:process.env.G6_CHROME});
  try {
    const viewport = {width:1920,height:1080};
    const page = await browser.newPage({viewport,locale:"zh-CN"});
    const errors = [];
    page.on("pageerror", e => errors.push(String(e)));
    page.setDefaultTimeout(10000);
    await page.goto(url+"/runs/"+read("motion").run);
    await page.getByRole("button",{name:"查看结果",exact:true}).first().click();
    await page.getByRole("tab",{name:"逐轮记录",exact:true}).click();
    const report = page.getByText("最大探测耗时", {exact:false}).first();
    await report.waitFor();
    await report.scrollIntoViewIfNeeded();
    await page.evaluate(() => document.fonts.ready);
    assert.deepEqual(errors,[]);
    const name = "UI16";
    await page.screenshot({path:root+"/"+name+".png",animations:"disabled"});
    const index = root+"/pages.ndjson";
    const views = fs.readFileSync(index,"utf8").trim().split("\n").filter(r => JSON.parse(r).name!==name);
    views.push(JSON.stringify({name,url:page.url(),viewport}));
    fs.writeFileSync(index,views.join("\n")+"\n");
    console.log(page.url(),await report.innerText());
  } finally {await browser.close();}
}
inspect().catch(e => {console.error(e);process.exitCode=1;});
