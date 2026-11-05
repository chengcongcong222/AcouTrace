import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { apiClient } from "../api/client";
import { ErrorState, LoadingState } from "../components/common";
import { RecordedWorkspaceNav } from "./channelAnalysis";
import { fileState } from "./fileWorkbench";
import type { FileRecord } from "../api/fileTypes";
import "./fileWorkbench.css";

export function FileHistoryPage() {
  const [params, setParams] = useSearchParams();
  const [confirm, setConfirm] = useState<FileRecord | null>(null);
  const page = Math.max(1, Number(params.get("page")) || 1), deleted = params.get("deleted") === "true";
  const filter = (key:string, value:string) => setParams(p => {p.set(key,value); p.set("page","1"); return p;});
  const q = useQuery({queryKey:["file-history",params.toString()], queryFn:() => apiClient.fileHistory(params), refetchInterval:5000});
  const remove = useMutation({mutationFn:({id,restore}:{id:string;restore:boolean}) => apiClient.trashFile(id,restore),
    onSuccess:() => {setConfirm(null); void q.refetch();}});
  return <div className="file-bench"><RecordedWorkspaceNav/>
    <header className="file-hero"><div><small>实录信道 · 实验档案</small><h1>实验记录</h1><p>按文件、信道和接收结果查找实验，保留原配置重跑。</p></div><Link to="/workspace/channel-test">新建文件实验</Link></header>
    <section className="file-card"><div className="file-history-filters">
      <label>名称 / 文件<input value={params.get("q") ?? ""} placeholder="搜索实验或文件名" onChange={e=>filter("q",e.target.value)}/></label>
      <label>信道<select value={params.get("channel") ?? ""} onChange={e=>filter("channel",e.target.value)}><option value="">全部信道</option>{q.data?.channels.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      <label>结果<select value={params.get("outcome") ?? "all"} onChange={e=>filter("outcome",e.target.value)}><option value="all">全部结果</option><option value="verified">全部完整恢复</option><option value="incomplete">存在接收不完整</option><option value="active">运行 / 排队中</option><option value="failed">执行异常 / 已取消</option></select></label>
      <label>记录位置<select value={deleted ? "true" : "false"} onChange={e=>filter("deleted",e.target.value)}><option value="false">实验列表</option><option value="true">回收站</option></select></label>
    </div>
    {q.isPending && <LoadingState/>}{q.error && <ErrorState error={q.error}/>}
    {q.data && <><div className="file-table file-history-table"><table><thead><tr><th>实验 / 创建时间</th><th>发送文件</th><th>信道</th><th>接收方法</th><th>执行状态</th><th>完整恢复</th><th>各信道 CRC 通过 / 总数</th><th>操作</th></tr></thead><tbody>
      {q.data.items.map(r=><tr key={r.group_id}><td><Link to={`/channel-tests/${r.group_id}`}>{r.request.name}</Link><small>{r.created_at ? new Date(r.created_at).toLocaleString("zh-CN") : "旧记录 · 时间未记录"}</small></td>
        <td>{r.request.filename}<small>{r.plan.file_bytes.toLocaleString()} 字节 · {r.plan.packet_count} 包</small></td>
        <td>{r.members.map(m=><div key={m.member}>{m.channel}</div>)}</td><td>{r.request.modulation}<small>{r.request.modulation === "Osdm" ? `接收版本 ${r.request.receiver_version ?? 1}` : "单载波"}</small></td>
        <td>{fileState(r.state)}</td><td>{r.members.filter(m=>m.report?.status === "Verified").length} / {r.members.length}</td>
        <td>{r.members.map(m=><div key={m.member}>{m.metrics ? `${m.metrics.crc_pass} / ${m.metrics.arrived_frames}` : "未记录"}</div>)}</td>
        <td><Link to={`/channel-tests/${r.group_id}`}>查看对比</Link><button disabled={!r.rerun_available || remove.isPending} onClick={()=>deleted ? remove.mutate({id:r.group_id,restore:true}) : setConfirm(r)}>{deleted ? "恢复" : "删除"}</button></td></tr>)}
    </tbody></table>{!q.data.items.length && <p className="file-empty">{deleted ? "回收站为空。" : "没有符合条件的实验。"}</p>}</div>
      <div className="file-pagination"><span>共 {q.data.total} 条 · 每页 {q.data.page_size} 条</span><button disabled={page<=1} onClick={()=>setParams(p=>{p.set("page",String(page-1));return p;})}>上一页</button><span>第 {page} 页</span><button disabled={page*q.data.page_size>=q.data.total} onClick={()=>setParams(p=>{p.set("page",String(page+1));return p;})}>下一页</button></div></>}
    {remove.error && <ErrorState error={remove.error}/>}
    </section>
    {confirm && <div className="file-confirm-backdrop"><section role="dialog" aria-modal="true" aria-labelledby="trash-title" className="file-card file-confirm" onKeyDown={e=>{
      if(e.key==="Escape" && !remove.isPending)setConfirm(null);
      if(e.key==="Tab") {const buttons=[...e.currentTarget.querySelectorAll<HTMLButtonElement>("button:not(:disabled)")];
        if(!buttons.length){e.preventDefault();return;}
        if(e.shiftKey && document.activeElement===buttons[0]){e.preventDefault();buttons.at(-1)?.focus();}
        if(!e.shiftKey && document.activeElement===buttons.at(-1)){e.preventDefault();buttons[0].focus();}}
    }}><h2 id="trash-title">删除实验记录？</h2><p>“{confirm.request.name}”将移入回收站，可以恢复。原文件、CIR 和其他实验不会被删除。</p><button autoFocus disabled={remove.isPending} onClick={()=>setConfirm(null)}>取消</button><button disabled={remove.isPending} onClick={()=>remove.mutate({id:confirm.group_id,restore:false})}>{remove.isPending ? "正在处理…" : "移入回收站"}</button></section></div>}
  </div>;
}
