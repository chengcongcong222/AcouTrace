// Inspect a fixed condition selected by seed, noise and variant, never by outcome.
const fs = require("node:fs");
const pw = require("playwright-core");
const assert = require("node:assert/strict");
const index = fs.readFileSync("results/matrix/index.csv","utf8").trim().split("\n").slice(1);
const viewport = {width:1760,height:1100};
const log = [];
(async()=>{
  const browser = await pw.chromium.launch({executablePath:process.env.G6_CHROME,headless:true});
  try {
    const page=await browser.newPage({viewport,deviceScaleFactor:1,locale:"zh-CN"});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    for(const variant of ["estimate","estimate_loss_26dB"]){
      const run = index.find(s=>s.startsWith("612161,37.61,"+variant+",")).split(",")[3];
      const url="http://127.0.0.1:18673/runs/"+run;
      await page.goto(url);
      await page.getByRole("button",{name:"查看结果",exact:true}).click({timeout:10000});
      const drawer=page.getByRole("dialog");
      for (const [tab,name] of [["波形通信","waveform"],["探测融合","fusion"]]){
        await page.getByRole("tab",{name:tab}).click();
        await drawer.getByText(name==="fusion"?"观测来源节点":"已比较比特",{exact:true}).waitFor();
        await page.evaluate(()=>document.fonts.ready);
        await page.waitForTimeout(300);
        const text=await drawer.innerText();
        assert.match(text,/训练波形反演响应/);
        const image=variant+"-"+name+".png";
        await page.screenshot({path:"results/matrix/"+image});
        log.push({run,variant,url,tab,image,text});
      }
    }
    assert.deepEqual(errors,[]);
    fs.writeFileSync("results/matrix/browser.json",JSON.stringify({viewport,log,errors},null,2)+"\n");
  } finally{await browser.close();}
})();
