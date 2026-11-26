// Evidence acquisition only. No response mocking, DOM text replacement or app code edits.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
export const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const tabs=await (await fetch('http://127.0.0.1:9230/json/list')).json();
const ws=new WebSocket(tabs.find(t=>t.type==='page').webSocketDebuggerUrl);
await new Promise(r=>ws.addEventListener('open',r,{once:true}));
let id=0; const pending=new Map();
export const errors=[];
ws.addEventListener('message',event=>{const m=JSON.parse(event.data);if(m.method==='Runtime.exceptionThrown')errors.push(m.params);if(pending.has(m.id)){const [ok,no]=pending.get(m.id);pending.delete(m.id);m.error?no(Error(JSON.stringify(m.error))):ok(m.result)}});
export const send=(method,params={})=>new Promise((ok,no)=>{const n=++id;pending.set(n,[ok,no]);ws.send(JSON.stringify({id:n,method,params}))});
export const ev=async expression=>{const r=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw Error(JSON.stringify(r.exceptionDetails));return r.result.value};
export const wait=async(expression,ms=45000)=>{const deadline=Date.now()+ms;while(Date.now()<deadline){if(await ev(expression))return;await new Promise(r=>setTimeout(r,150))}throw Error('Timeout: '+expression)};
export const sleep=ms=>new Promise(r=>setTimeout(r,ms));
await send('Page.enable');await send('Runtime.enable');
await send('Emulation.setDeviceMetricsOverride',{width:1920,height:1080,deviceScaleFactor:1,mobile:false});
await send('Emulation.setPageScaleFactor',{pageScaleFactor:1});
export async function go(route){await send('Page.navigate',{url:'http://127.0.0.1:4182'+route});await wait("document.readyState==='complete'&&!!document.querySelector('#root')&&document.querySelector('#root').innerText.length>100");await sleep(900)}
export const click=text=>ev(`(()=>{const e=[...document.querySelectorAll('button,a,summary')].find(e=>e.textContent.trim()===${JSON.stringify(text)}&&e.getClientRects().length&&!e.disabled);if(!e)throw Error('Missing control: '+${JSON.stringify(text)});e.click()})()`);
export const fill=(selector,value)=>ev(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});if(!e)throw Error('Missing input');Object.getOwnPropertyDescriptor(e.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype,'value').set.call(e,${JSON.stringify(String(value))});e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))})()`);
export const select=(selector,value)=>ev(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});if(!e)throw Error('Missing select');e.value=${JSON.stringify(String(value))};e.dispatchEvent(new Event('change',{bubbles:true}))})()`);
export const info=()=>ev(`({route:location.pathname+location.search,text:document.body.innerText,buttons:[...document.querySelectorAll('button,a,summary')].filter(e=>e.getClientRects().length).map(e=>e.textContent.trim()),inputs:[...document.querySelectorAll('input,select,textarea')].filter(e=>e.getClientRects().length).map(e=>({tag:e.tagName,type:e.type,aria:e.getAttribute('aria-label'),placeholder:e.placeholder,value:e.value,options:e.options?[...e.options].map(o=>({text:o.text,value:o.value})):undefined}))})`);
export async function shot(name,meta={}){
 await ev('document.fonts.ready');await sleep(250);
 const state=await info(); const png=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
 const relative='screenshots/raw/'+name+'.png';fs.writeFileSync(path.join(root,relative),Buffer.from(png.data,'base64'));
 const rec={shot_id:name.slice(0,3),filename:relative,captured_at:new Date().toISOString(),actual_route:state.route,page_title:await ev('document.title'),viewport:'1920x1080',browser_scale:1,source_type:'真实界面截图',...meta};
 fs.appendFileSync(path.join(root,'evidence/capture-log.jsonl'),JSON.stringify(rec)+'\n');
 fs.writeFileSync(path.join(root,'evidence',name+'-page.txt'),state.text+'\n');console.log('CAPTURED '+name);
}
export const api=async(route,body)=>{const r=await fetch('http://127.0.0.1:8012'+route,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!r.ok)throw Error(route+' '+r.status+' '+await r.text());return r.json()};
export function close(){if(errors.length)fs.appendFileSync(path.join(root,'evidence/browser-errors.jsonl'),errors.map(e=>JSON.stringify(e)).join('\n')+'\n');ws.close()}
