const fs = require("fs"), pw = require("playwright-core"), assert = require("node:assert/strict");
const view = {width: 1760,height: 1100};
const folder = "results/platform/";
const url = "http://127.0.0.1:18673";
const errors = [], log = [];
(async()=>{
 const browser = await pw.chromium.launch({executablePath:process.env.G6_CHROME,headless:true});
 const p = await browser.newPage({viewport:view,deviceScaleFactor:1,locale:"zh-CN"});
 p.setDefaultTimeout(7000);
 p.on("pageerror", e=>errors.push(e.message));
 p.on("response",r=>{if (r.url().includes("static-channels") || r.request().method()!=="GET" || r.status()>=400)
   log.push([r.request().method(),r.url(),r.status()]);});
 const button = name=>p.getByRole("button",{name,exact:true});
 const shot = async name=>{await p.evaluate(()=>document.fonts.ready);await p.waitForTimeout(380);
   await p.screenshot({path:folder+name+".png"});};
 try {
  const draft=fs.readFileSync(".local/draft","utf8");
  const link=p.locator(".static-link");
  async function edit(){
   await p.goto(url+"/workspace/experiment?draft="+draft);
   await button("通信仿真方式").click();
   await link.waitFor();
   if(!await link.evaluate(e=>e.open)) await link.locator("summary").click();
   await link.locator("select").waitFor();
  }
  await edit();
  for(const type of ["reference","estimate"]){
   await link.locator("select").selectOption("ci-5m-60m-"+type);
   if(await button("发布所选版本").isVisible()){
    await button("发布所选版本").click();
    await button("发布所选版本").waitFor({state:"hidden"});
   }
  }
  if(await button("绑定到 N1 → N0").isVisible()) await button("绑定到 N1 → N0").click();
  await link.locator(".static-link-summary").waitFor();
  const saved=p.waitForResponse(r=>r.request().method()==="PUT" && r.url().includes("/drafts/experiment/"));
  await button("保存实验草稿").click();
  assert.equal((await saved).status(),200);
  await p.waitForTimeout(300);
  await edit();
  assert.match(await link.locator(".static-link-summary").innerText(),/训练波形反演响应/);
  await link.evaluate(e=>e.scrollIntoView({block:"center"}));
  await shot("binding");
  const started=p.waitForResponse(r=>r.request().method()==="POST" && r.url().endsWith("/runs"));
  await button("保存并运行").click();
  const res=await started;
  const data=await res.json();
  assert.equal(res.status(),201,JSON.stringify(data));
  const run=data.run_id;
  fs.writeFileSync(".local/browser-id",run);
  await p.waitForURL("**/runs/"+run+"**");
  await button("查看结果").first().click();
  await p.locator(".static-link-summary").first().waitFor();
  await shot("result");
  assert.deepEqual(errors,[]);
  fs.writeFileSync(folder+"browser.json",JSON.stringify({draft,run,view,version:browser.version(),log,errors},null,2)+"\n");
  console.log(run);
 } catch(e) {
  console.error(e,log,errors,(await p.locator("body").innerText()).slice(-850));process.exitCode=1;
 } finally{await browser.close();}
})();
