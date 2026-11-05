import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { NavLink } from "react-router-dom";
import { apiClient } from "../api/client";
import type { AnalysisRequest, ChannelAnalysis } from "../api/channelAnalysisTypes";
import { ErrorState, LoadingState } from "../components/common";
import "./fileWorkbench.css";
import "./channelAnalysis.css";

const fmt = (v: number | null) => v == null ? "未评估" : v.toLocaleString("zh-CN", {maximumFractionDigits: 3});

export function RecordedWorkspaceNav() {
  return <nav className="recorded-workspace-nav" aria-label="实录信道工作区">
    <NavLink to="/workspace/channel-analysis"><b>信道分析</b><span>看多径与时变 · 无需解码</span></NavLink>
    <NavLink to="/workspace/channel-test"><b>文件传输</b><span>文字 / 图片 / 文件 · 实际接收校验</span></NavLink>
    <NavLink to="/workspace/channel-history"><b>实验记录</b><span>筛选 / 对比 / 重跑 / 回收站</span></NavLink>
  </nav>;
}

function Heatmap({data}: {data: ChannelAnalysis}) {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const ctx = ref.current?.getContext("2d"); if (!ctx) return;
    ctx.fillStyle = "#f5f9fc"; ctx.fillRect(0, 0, 800, 300);
    data.power_db.forEach((row, y) => row.forEach((v, x) => {
      // Monotonic lightness: readable in monochrome, no rainbow ambiguity.
      const strength = Math.max(0, Math.min(1, (v + 60) / 60));
      ctx.fillStyle = `hsl(202 68% ${97 - strength * 72}%)`;
      ctx.fillRect(x * 800 / row.length, y * 300 / data.power_db.length,
        Math.ceil(800 / row.length), Math.ceil(300 / data.power_db.length));
    }));
  }, [data]);
  return <div className="channel-heatmap"><div className="channel-y-axis"><b>时间 / s ↓</b><div><span>{fmt(data.time_s[0])}</span><span>{fmt(data.time_s.at(-1)!)}</span></div></div>
    <canvas ref={ref} width={800} height={300} role="img" aria-label="时变冲激响应：横轴时延，纵轴记录时间，深色表示较强响应"/>
    <div className="channel-colorbar"><i/><span>0 dB</span><span>−60 dB</span></div>
    <div className="channel-x-axis"><span>{fmt(data.delay_ms[0])}</span><b>记录参考时延 / ms →</b><span>{fmt(data.delay_ms.at(-1)!)}</span></div>
  </div>;
}

function Lines({series, xLabel, yLabel}: {series: {name: string; color: string; points: [number, number][]}[]; xLabel: string; yLabel: string}) {
  const points = series.flatMap(s => s.points);
  const xmin = Math.min(...points.map(p => p[0])), xmax = Math.max(...points.map(p => p[0]));
  const ymin = Math.min(0, ...points.map(p => p[1])), ymax = Math.max(0, ...points.map(p => p[1]));
  const x = (v: number) => 65 + (v - xmin) / (xmax - xmin || 1) * 610;
  const y = (v: number) => 180 - (v - ymin) / (ymax - ymin || 1) * 140;
  return <><svg viewBox="0 0 720 225" role="img" aria-label={`${yLabel}，${xLabel}`}>
    <text x={10} y={20}>{yLabel}</text>
    {[0, .5, 1].map(f => <g key={f}><path d={`M65 ${40+f*140}H675 M${65+f*610} 40V180`} stroke="#d9e6ee"/>
      <text x={58} y={44+f*140} textAnchor="end">{fmt(ymax-f*(ymax-ymin))}</text>
      <text x={65+f*610} y={197} textAnchor="middle">{fmt(xmin+f*(xmax-xmin))}</text></g>)}
    {series.map(s => <polyline key={s.name} fill="none" stroke={s.color} strokeWidth={2} points={s.points.map(p => `${x(p[0])},${y(p[1])}`).join(" ")}/>)}
    <text x={370} y={220} textAnchor="middle">{xLabel}</text>
  </svg><div className="channel-line-legend">{series.map(s => <span key={s.name}><i style={{background: s.color}}/>{s.name}</span>)}</div></>;
}

function ExportAnalysis({data}: {data: ChannelAnalysis}) {
  const [url, setUrl] = useState("");
  useEffect(() => {const u = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type: "application/json"})); setUrl(u); return () => URL.revokeObjectURL(u);}, [data]);
  return <a href={url} download={`channel-analysis-${data.request.asset_id}.json`}>导出分析数据</a>;
}

export function ChannelAnalysisPage() {
  const resources = useQuery({queryKey: ["recorded-channels"], queryFn: apiClient.recordedChannels});
  const [asset, setAsset] = useState("");
  const [start, setStart] = useState(0), [duration, setDuration] = useState(10);
  const [probe, setProbe] = useState<AnalysisRequest["probe"]>("None");
  const [view, setView] = useState<"response" | "profile" | "probe">("response");
  const selected = resources.data?.find(c => c.manifest.asset_id === asset) ?? (!asset ? resources.data?.[0] : undefined);
  const m = selected?.manifest;
  const body: AnalysisRequest = {asset_id: m?.asset_id ?? "", version: 1, start_time_s: start, duration_s: duration, probe};
  const identity = JSON.stringify(body);
  const analysis = useMutation({mutationFn: (request: AnalysisRequest) => apiClient.analyzeChannel(request).then(data => ({identity: JSON.stringify(request), data}))});
  const data = analysis.data?.identity === identity ? analysis.data.data : undefined;
  return <div className="file-bench channel-bench"><RecordedWorkspaceNav/>
    <header className="file-hero"><div><small>UWA · 实录信道研究</small><h1>先看清信道，再选择通信方案</h1><p>直接分析 CIR，或让内置示例信号经过信道。无需文件、MAC 或接收解码。</p></div></header>
    <div className="channel-layout"><aside className="file-card channel-controls"><h2>分析设置</h2>
      {resources.isPending && <LoadingState/>}{resources.error && <ErrorState error={resources.error}/>}
      <fieldset disabled={analysis.isPending}><label>实录信道<select value={m?.asset_id ?? ""} onChange={e => {setAsset(e.target.value); setStart(0); setDuration(Math.min(10, resources.data?.find(c => c.manifest.asset_id === e.target.value)?.manifest.duration_s ?? 10));}}>
        {!resources.data?.length && <option value="">暂无已安装信道</option>}{resources.data?.map(c => <option key={c.manifest.asset_id} value={c.manifest.asset_id}>{c.manifest.name}</option>)}</select></label>
        {m && <dl className="channel-resource"><div><dt>中心频率</dt><dd>{fmt(m.fc/1000)} kHz</dd></div><div><dt>可用带宽</dt><dd>{fmt(m.usable_bandwidth_hz/1000)} kHz</dd></div><div><dt>记录时长</dt><dd>{fmt(m.duration_s)} s</dd></div><div><dt>{m.axis_kind === "IndependentTrial" ? "独立试次" : "接收阵元"}</dt><dd>{m.element + 1}</dd></div></dl>}
        <div className="file-fields"><label>起点（s）<input type="number" min={0} step={.1} value={start} onChange={e => setStart(Number(e.target.value))}/></label>
          <label>分析时长（s）<input type="number" min={.1} max={120} step={.1} value={duration} onChange={e => setDuration(Number(e.target.value))}/></label></div>
        <label>示例信号<select value={probe} onChange={e => setProbe(e.target.value as AnalysisRequest["probe"])}><option value="None">仅分析信道（不发送信号）</option><option value="Chirp">扫频脉冲 · 观察多径展宽</option><option value="Tone">单频脉冲 · 观察幅度变化</option></select></label>
        <p>示例信号自动匹配载频与带宽，不额外加噪声。</p>
        <button className="primary" disabled={!m || !Number.isFinite(start+duration) || start < 0 || duration <= 0 || duration > 120} onClick={() => analysis.mutate(body)}>{analysis.isPending ? "正在校验与分析…" : "开始分析"}</button>
      </fieldset>{analysis.error && <ErrorState error={analysis.error}/>}
      <details><summary>如何读图</summary><p>时间表示海试记录中的时刻；时延表示多径响应的位置，包含绘图缓冲，不是节点间传播时间。深色区域表示较强响应。</p><p>幅度是归一化参考值，不能推算绝对声压或传输损失。分析成功不代表文件能够解码。</p></details>
    </aside><main className="channel-results" aria-busy={analysis.isPending}>
      {!data ? <section className="file-card channel-empty"><span aria-hidden="true">∿</span><h2>{analysis.isPending ? "正在生成信道图" : "选择信道，即可开始"}</h2><p>在“时变响应”和“功率时延分布”之间切换查看。</p><p>想观察信号变化？在左侧选择“扫频脉冲”，不需要手工制作波形。</p>{analysis.data && <p role="status">设置已改变，请重新分析；旧结果未作为本次结果展示。</p>}</section> : <>
        <section className="file-card"><div className="channel-card-title"><h2>{view === "profile" ? "平均功率时延分布" : view === "probe" && data.probe ? "示例信号回放" : "时变冲激响应"}</h2><ExportAnalysis data={data}/></div>
          <div className="channel-metrics"><div><span>均方根时延扩展</span><b>{fmt(data.rms_delay_spread_ms)} <small>ms</small></b></div><div><span>本次记录区间</span><b>{fmt(data.time_s[0])}–{fmt(data.time_s.at(-1)!)} <small>s</small></b></div><div><span>分析快照</span><b>{data.sampled_snapshots} <small>/ {data.native_snapshots}</small></b></div></div>
          <div className="channel-view-tabs" role="group" aria-label="分析图表"><button aria-pressed={view === "response" || view === "probe" && !data.probe} onClick={() => setView("response")}>时变响应</button><button aria-pressed={view === "profile"} onClick={() => setView("profile")}>功率时延分布</button><button disabled={!data.probe} aria-pressed={view === "probe" && !!data.probe} onClick={() => setView("probe")}>示例信号回放</button></div>
          {(view === "response" || view === "probe" && !data.probe) && <>
          <Heatmap data={data}/><p>色标：相对本次所选快照峰值；低于 −60 dB 合并显示。{!data.has_energy && "所选快照没有有效信道能量。"}</p>
          </>}
          {view === "profile" && <><Lines series={[{name: "所选快照平均功率", color: "#11738a", points: data.power_delay_profile}]} xLabel="记录参考时延 / ms" yLabel="相对功率 / dB"/>
          <p>时延扩展衡量多径在时间上的分散程度，不是传播用时。统计使用所选快照全部时延点；绘图做了分箱。</p></>}
        {view === "probe" && data.probe && <>
          <Lines series={[{name: "发送信号", color: "#116b9a", points: data.probe.input_envelope}, {name: "信道输出", color: "#af641a", points: data.probe.output_envelope}]} xLabel="信号时间 / s" yLabel="短窗均方根幅度 / 相对值"/>
          <p>仅回放 {fmt(data.probe.duration_s)} 秒探测信号；曲线是幅度包络，不是冲激响应，不展示相位，也不能据此判断文件解码性能。</p>
          <p>{fmt(data.probe.sample_rate_hz/1000)} kHz 波形采样率 · {fmt(data.probe.carrier_hz/1000)} kHz 载频 · {data.probe_notice}</p>
          <p>这条曲线比较信号包络，不进行比特解码，因此没有 BER、CRC 或文件恢复结论。</p></>}
        </section>
      </>}
    </main></div>
  </div>;
}
