const fs=require("node:fs"), assert=require("node:assert/strict"), {chromium}=require("playwright-core");
const copy=process.argv[2]==="copy";
const front=copy?"http://127.0.0.1:18676":"http://127.0.0.1:4182";
const api=copy?"http://127.0.0.1:18675":"http://127.0.0.1:8012";
const target=copy?process.env.BX+"/preview":process.env.E+"/primary";
fs.mkdirSync(target,{recursive:true});
async function check(){
 const info=await (await fetch(api+"/system/info")).json();
 assert.equal(info.build.source_revision, process.env.RC);
 const browser=await chromium.launch({executablePath:process.env.G6_CHROME,headless:true});
 try{
  const viewport={width:1920,height:1080}, pages=[],errors=[];
  const page=await browser.newPage({viewport,locale:"zh-CN"});
  page.setDefaultTimeout(16000);
  await page.route("**/*",async route=>{
    const req=route.request(),url=new URL(req.url());
    if(!["GET","OPTIONS","HEAD"].includes(req.method())){errors.push([req.method(),url.pathname]);return route.abort();}
    if(url.origin===front)return route.continue();
    if(url.origin!=="http://127.0.0.1:8012")return route.abort();
    if(!copy)return route.continue();
    url.port="18675";
    const response=await route.fetch({url:url.href,maxRedirects:0,timeout:60000});
    await route.fulfill({response});
  });
  page.on("pageerror",e=>errors.push(String(e)));
  page.on("response",r=>{if(r.status()>=400)errors.push([r.status(),r.url()])});
  for(const [label,path] of [["home","/"],["environments","/environments"],["cases","/cases"],["history","/runs"],["identify","/workspace/channel-identification"],["version","/system"],["result","/runs/run-00afd996501046dc867bcf4574f68359"]]){
    const r=await page.goto(front+path,{waitUntil:"domcontentloaded"});
    assert.equal(r.status(),200);
    if(label==="identify")await page.getByRole("button",{name:"＋ 导入标准数据包",exact:true}).waitFor();
    if(label==="history") await page.locator(".run-library tbody tr").first().waitFor();
    if(label==="result"){
     await page.getByRole("button",{name:"查看结果",exact:true}).first().click();
     await page.getByRole("tab",{name:"探测融合",exact:true}).waitFor();
    }
    await page.waitForTimeout(1400);
    await page.evaluate(()=>document.fonts.ready);
    const text=await page.locator("body").innerText();
    console.log(label,text.slice(95,184).replaceAll("\n"," "));
    assert(text.length>120 && !/操作未完成|无法加载|发生异常/.test(text),text.slice(0,220));
    const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
    assert(overflow<=1);
    await page.screenshot({path:target+"/"+label+".png",animations:"disabled"});
    pages.push({label,url:page.url(),viewport,overflow});
  }
  await page.unrouteAll({behavior:'wait'});
  fs.writeFileSync(target+"/pages.json",JSON.stringify({browser:browser.version(),revision:info.build.source_revision,pages,errors},null,2)+"\n");
  assert.deepEqual(errors,[]);
 } finally{await browser.close();}
}
check().catch(e=>{console.error(e);process.exitCode=1;});
