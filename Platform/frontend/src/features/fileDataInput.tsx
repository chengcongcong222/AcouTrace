import { useEffect, useRef, useState } from "react";
import { apiClient } from "../api/client";
import { ErrorState } from "../components/common";
import type { FileDiagnostic } from "../api/fileTypes";

// A deterministic test chart, not a sea-trial image or generated scientific
// result. Small uncompressed BMP keeps byte comparisons and decoding simple.
export function sampleImageFile(): File {
  const size = 32, bytes = new Uint8Array(54 + size * size * 3), v = new DataView(bytes.buffer);
  bytes[0] = 66; bytes[1] = 77; v.setUint32(2, bytes.length, true); v.setUint32(10, 54, true);
  v.setUint32(14, 40, true); v.setInt32(18, size, true); v.setInt32(22, size, true);
  v.setUint16(26, 1, true); v.setUint16(28, 24, true); v.setUint32(34, size*size*3, true);
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    const p = 54 + (y*size+x)*3, tile = (Math.floor(x/8)+Math.floor(y/8))%2;
    bytes[p] = tile ? 194 : 241; bytes[p+1] = tile ? 120 : 241; bytes[p+2] = tile ? 31 : 241;
  }
  return new File([bytes], "信道测试图.bmp", {type:"image/bmp"});
}

export function safeRasterDimensions(b: Uint8Array): boolean {
  const view = new DataView(b.buffer,b.byteOffset,b.byteLength);
  let width=0,height=0;
  if(b.length>=24 && b[0]===137 && b[1]===80 && b[2]===78 && b[3]===71){width=view.getUint32(16);height=view.getUint32(20);}
  else if(b.length>=26 && b[0]===66 && b[1]===77){width=view.getInt32(18,true);height=Math.abs(view.getInt32(22,true));}
  else if(b[0]===255 && b[1]===216){
    for(let at=2;at+4<b.length;){
      if(b[at]!==255)break;const marker=b[at+1];
      if(marker===218 || marker===217)break;
      const length=view.getUint16(at+2);if(length<2 || at+2+length>b.length)break;
      if([192,193,194].includes(marker) && length>=8){height=view.getUint16(at+5);width=view.getUint16(at+7);break;}
      at+=length+2;
    }
  }
  return width>0 && height>0 && width<=4096 && height<=4096 && width*height<=4000000;
}

function SafePreview({blob, filename, diagnostic}: {blob: Blob; filename: string; diagnostic?: FileDiagnostic}) {
  const [preview, setPreview] = useState<{text?: string; image?: string; error?: string}>({});
  useEffect(() => {
    let active = true, url = "";
    setPreview({});
    void blob.arrayBuffer().then(buffer => {
      if (!active) return;
      const b = new Uint8Array(buffer), ext = filename.split(".").at(-1)?.toLowerCase();
      const mime = b[0] === 137 && b[1] === 80 && b[2] === 78 && b[3] === 71 ? "image/png" :
        b[0] === 255 && b[1] === 216 && b[2] === 255 ? "image/jpeg" : b[0] === 66 && b[1] === 77 ? "image/bmp" : null;
      if (mime) {
        if(!safeRasterDimensions(b)){setPreview({error:"图像头损坏或尺寸超出预览预算，可查看接收字节或下载诊断包。"});return;}
        url = URL.createObjectURL(new Blob([buffer], {type:mime})); setPreview({image:url});
      }
      else if (["txt", "md", "csv", "json", "log"].includes(ext ?? "")) {
        try {
          const gaps = diagnostic?.coverage?.filter(r => r.state === "NoDecision") ?? [];
          if (gaps.length) {
            let text = "", offset = 0;
            for (const g of gaps) {text += new TextDecoder().decode(b.subarray(offset,g.start)); text += `\n〔字节 ${g.start}–${g.end-1}：无接收判决〕\n`; offset=g.end;}
            text += new TextDecoder().decode(b.subarray(offset)); setPreview({text});
          } else setPreview({text:new TextDecoder("utf-8", {fatal:!diagnostic}).decode(buffer)});
        } catch {setPreview({error:"不是有效的 UTF-8 文本，请下载后用对应软件查看。"});}
      } else setPreview({error:"此格式不在页面中打开，请下载后查看。"});
    }).catch(() => {if (active) setPreview({error:"预览读取失败。"});});
    return () => {active = false; if (url) URL.revokeObjectURL(url);};
  }, [blob, filename, diagnostic]);
  return <>{preview.image && <img className="file-safe-preview" src={preview.image} alt={filename} onError={() => setPreview({error:"图像格式无法显示，请下载后查看。"})}/>}
    {preview.text !== undefined && <pre className="file-safe-preview">{preview.text}</pre>}{preview.error && <p>{preview.error}</p>}</>;
}

export function FileComparison({group, member, filename, verified}: {group:string; member:string; filename:string; verified:boolean}) {
  const generation=useRef(0);
  const [loaded,setLoaded] = useState<{source:Blob; received:Blob | null; diagnostic:FileDiagnostic; differing:number; compared:number; hex:string} | null>(null);
  const [busy,setBusy] = useState(false), [error,setError] = useState<unknown>(null);
  useEffect(()=>{generation.current++;setLoaded(null);setError(null);setBusy(false);return()=>{generation.current++;};},[group,member]);
  const load = async () => {
    const current=++generation.current;
    setBusy(true); setError(null);
    try {
      const [source, diagnostic] = await Promise.all([apiClient.fileBytes(group),apiClient.fileDiagnostic(group,member)]);
      const received = verified ? await apiClient.receivedFile(group,member) : diagnostic.available ? await apiClient.fileBytes(group,member) : null;
      let differing=0, compared=0, hex="";
      if (received) {
        const a=new Uint8Array(await source.arrayBuffer()), b=new Uint8Array(await received.arrayBuffer());
        const ranges = verified ? [{start:0,end:b.length,state:"CrcPassed"}] : diagnostic.coverage ?? [];
        for(const r of ranges) if(r.state !== "NoDecision") for(let i=r.start;i<Math.min(r.end,a.length,b.length);i++){compared++;if(a[i]!==b[i])differing++;}
        hex=Array.from(b.subarray(0,512),v=>v.toString(16).padStart(2,"0")).join(" ");
      }
      if(generation.current===current)setLoaded({source,received,diagnostic,differing,compared,hex});
    } catch(e){if(generation.current===current)setError(e);} finally{if(generation.current===current)setBusy(false);}
  };
  const path=`/file-experiments/${encodeURIComponent(group)}/members/${encodeURIComponent(member)}`;
  return <section className="file-comparison"><button disabled={busy} onClick={()=>void load()}>{busy ? "正在读取收发内容…" : "查看发送 / 接收文件对比"}</button>
    {error != null && <ErrorState error={error}/>}
    {loaded && <><p className={verified ? "file-ok" : "file-diagnostic-notice"}>{verified ? "完整校验一致：接收文件与发送文件逐字节相同。" : loaded.diagnostic.available ? "未校验接收内容：可能含误码和缺包，不代表成功交付。� 表示无效 UTF-8；受损图片可能无法打开。" : loaded.diagnostic.message}</p>
      {loaded.received && <p>已判决数据中 {loaded.differing.toLocaleString()} / {loaded.compared.toLocaleString()} 字节不同（不是 BER）。{!verified && "文件位置按仿真发送顺序对齐，未使用原文修复。"}</p>}
      <div className="file-compare-columns"><article><h3>发送文件 · {filename}</h3><SafePreview blob={loaded.source} filename={filename}/></article>
        <article><h3>{verified ? "接收文件 · 已校验" : "接收诊断 · 未校验"}</h3>{loaded.received ? <SafePreview blob={loaded.received} filename={filename} diagnostic={verified ? undefined : loaded.diagnostic}/> : <p>没有可预览的接收字节。</p>}</article></div>
      {!verified && loaded.diagnostic.available && <><div className="file-block-map" aria-label="接收判决覆盖图">{loaded.diagnostic.coverage?.map(r=><span key={r.frame_index} className={r.state === "CrcPassed" ? "received" : r.state === "CrcFailed" ? "corrupt" : "missing"} title={`包 ${r.frame_index}：${r.state === "CrcPassed" ? "CRC 通过" : r.state === "CrcFailed" ? "CRC 失败，有接收字节" : "无判决"}`}>{r.frame_index}</span>)}</div>
        <p>绿：CRC 通过；橙：有字节但 CRC 失败；空心：无判决。诊断下载在空心位置用 00 占位，并附缺包清单。</p>
        <a href={apiClient.url(`${path}/diagnostic?output=bundle`)} download>下载诊断包（接收字节＋缺包清单）</a></>}
      {loaded.received && <details><summary>原始接收字节 · 前 512 字节</summary><pre className="file-safe-preview file-hex">{loaded.hex}</pre></details>}
    </>}
  </section>;
}

export function FileDataInput({busy, select}: {busy: boolean; select: (file: File) => void}) {
  const [kind, setKind] = useState("upload"), [text, setText] = useState("你好，水声信道！\nThis is a channel transmission test.");
  const [local, setLocal] = useState<File | null>(null);
  const choose = (file: File) => {setLocal(file.size <= 65536 ? file : null); select(file);};
  return <><div className="file-input-tabs" aria-label="数据来源">{[["upload","上传文件"],["text","输入文字"],["sample","示例图片"]].map(([id,label]) =>
    <button type="button" key={id} aria-pressed={kind === id} disabled={busy} onClick={() => setKind(id)}>{label}</button>)}</div>
    {kind === "upload" && <label className="file-upload">选择数据文件<input type="file" aria-label="选择数据文件" onChange={e => {const f=e.target.files?.[0]; if (f) choose(f);}}/></label>}
    {kind === "text" && <><label>待发送文字<textarea value={text} maxLength={16000} onChange={e => setText(e.target.value)}/></label><button type="button" disabled={busy || !text.trim()} onClick={() => choose(new File([text],"文字测试.txt",{type:"text/plain;charset=utf-8"}))}>使用这段文字</button><p>按 UTF-8 编码为文件；编辑后请再次点击“使用这段文字”。</p></>}
    {kind === "sample" && <><p>32 × 32 棋盘测试图，3,126 字节。自动分包、调制，无需制作波形。</p><button type="button" disabled={busy} onClick={() => choose(sampleImageFile())}>使用示例图片</button></>}
    {local && <details><summary>查看待发送内容 · {local.name}</summary><SafePreview blob={local} filename={local.name}/></details>}
  </>;
}

export function ReceivedFilePreview({group, member, filename}: {group: string; member: string; filename: string}) {
  const [blob, setBlob] = useState<Blob | null>(null), [busy, setBusy] = useState(false), [error, setError] = useState<unknown>(null);
  return <div><button disabled={busy} onClick={() => {setBusy(true); setError(null); void apiClient.receivedFile(group,member).then(setBlob).catch(setError).finally(() => setBusy(false));}}>{busy ? "正在读取接收文件…" : "预览已校验的接收内容"}</button>
    {blob && <SafePreview blob={blob} filename={filename}/>} {error != null && <ErrorState error={error}/>}</div>;
}
