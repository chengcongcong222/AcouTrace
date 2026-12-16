import { IdentifiedSummary } from "./identification/Binding";
import { StaticLinkSummary } from "../components/StaticLink";
import { scientificBer } from "../domain/format";
import { useEffect, useId, useMemo, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { apiClient } from "../api/client";
import { queries } from "../api/queries";
import { emptyProjection, RunEventProjection } from "../api/runEvents";
import type { ExperimentDto, ResultDto, RunEventDto, ScenarioDto } from "../api/types";
import { detectionRounds } from "../domain/detectionRounds";
import { ErrorState, LoadingState } from "../components/common";
import { formatNanoseconds } from "../domain/format";
import { matchingRunExperiment, physicalMode, resultEventStatistics, sampleSummary, waveformSummary } from "../domain/resultAnalysis";
import type { RecordedChannelConfig, RecordedProxyResolved } from "../api/types";
import { ProxyResultEvidence, type ProxyReceptionEvidence } from "./ProxyResultEvidence";
import { RecordedSource } from "./recordedExperiment";
import { cumulativeTrends, type TrendPoint } from "../domain/runAnalytics";
import "./resultAnalysis.css";

export interface ResultAnalysisProps {
  result: ResultDto;
  events?: readonly RunEventDto[];
  experiment?: ExperimentDto | null;
  scenario?: ScenarioDto | null;
  physicalLayer?: string | null;
  eventStreamComplete?: boolean;
  modeControl?: ReactNode;
}

export function StudioResultPage() {
  const runId = useParams().runId ?? "";
  const result = useQuery(queries.result(runId));
  const run = useQuery(queries.run(runId));
  const context = useQuery({ queryKey: ["run-definition-context", runId], queryFn: () => apiClient.getRunDefinitionContext(runId) });
  const [projection, update] = useState(emptyProjection);
  const [eventIssue, setEventIssue] = useState(false);
  useEffect(() => {
    update(emptyProjection); setEventIssue(false);
    const source = new RunEventProjection(apiClient.url(`/runs/${encodeURIComponent(runId)}/events`), update, error => setEventIssue(error.kind !== "TransportUnavailable"));
    source.connect(); return () => source.close();
  }, [runId]);
  if (result.error) return <ErrorState error={result.error} />;
  if (!result.data) return <LoadingState />;
  const implementation = context.data?.execution.physical_layer;
  return <div className="analysis-page"><header className="analysis-page-toolbar"><h1>仿真结果分析</h1><Link to={`/runs/${encodeURIComponent(runId)}`}>返回运行与回放</Link></header>
    {context.error && <p className="analysis-page-warning">运行配置暂未载入。</p>}
    {eventIssue && <p className="analysis-page-warning">事件明细暂不可用。</p>}
    <ResultAnalysis result={result.data} events={projection.timeline} experiment={context.data?.experiment} scenario={context.data?.scenario} physicalLayer={typeof implementation === "string" ? implementation : context.data?.experiment.phy.physical_layer} eventStreamComplete={run.data?.event_stream_complete === true} />
  </div>;
}

const number = (value: number, digits = 3) => value === 0 ? "0" : Math.abs(value) < 10 ** -digits ? value.toExponential(3) : value.toLocaleString("zh-CN", { maximumFractionDigits: digits });
const berNumber = scientificBer;
const quantity = (value: number, unit: string) => unit === "BER" || unit === "无量纲" ? berNumber(value) : number(value, unit === "dB" ? 2 : 3);
const percent = (value: number) => `${number(value * 100)}%`;
const seconds = (nanoseconds: string) => `${number(Number(BigInt(nanoseconds)) / 1e9)} s`;

interface DetectionTask {
  task: number;
  status: string;
  started_at_ns: string;
  feature_ready_at_ns: string;
  fusion_started_at_ns: string | null;
  published_at_ns: string | null;
  next_started_at_ns: string | null;
  accepted_reception_ids: string[];
  source_count: number;
  guard_start_ns?: string;
  committed_at_ns?: string;
  active_senders?: number;
  fallback_senders?: number;
}

function IndependentDetectionTaskList({ tasks, events }: { tasks: DetectionTask[]; events: readonly RunEventDto[] }) {
  const [onlyFailed, setOnlyFailed] = useState(false);
  const byReception = useMemo(() => new Map(events.flatMap(event => event.trace.kind === "Reception"
    ? [[event.trace.payload.reception_id, BigInt(event.trace.occurred_at_ns)] as const] : [])), [events]);
  const successful = tasks.filter(row => row.published_at_ns !== null);
  const localScheduling = tasks.some(row => row.guard_start_ns !== undefined);
  const elapsed = (start: string, end: string | null) => end === null ? "—" : seconds((BigInt(end) - BigInt(start)).toString());
  const longest = successful.reduce((max, row) => {
    const duration = BigInt(row.published_at_ns!) - BigInt(row.started_at_ns);
    return duration > max ? duration : max;
  }, 0n);
  return <section className="analysis-section" aria-label="单轮探测记录">
    <div className="analysis-section-heading"><h3>单轮探测记录</h3><label className="analysis-filter"><input
      type="checkbox" checked={onlyFailed} onChange={event => setOnlyFailed(event.target.checked)} />仅看失败轮次</label></div>
    <div className="analysis-round-summary"><span>探测任务 <b>{tasks.length}</b> 轮</span>
      <span>成功 <b>{successful.length}</b> 轮</span><span>失败 <b>{tasks.length - successful.length}</b> 轮</span>
      <span>最大探测耗时 <b>{successful.length ? seconds(longest.toString()) : "—"}</b></span></div>
    <div className="analysis-scroll analysis-round-scroll"><table><thead><tr><th>轮次</th><th>开始</th><th>特征生成</th>
      <th>最后入选接收</th><th>融合开始</th><th>结果输出</th><th>探测耗时</th><th>任务周期</th>
      {localScheduling && <><th>融合计算</th><th>周期末保护</th><th>下一轮启动</th><th>调度节点</th></>}
      <th>有效方位 / 来源</th><th>状态</th></tr></thead><tbody>{tasks.filter(row => !onlyFailed || row.published_at_ns === null).map(row => {
        const arrivals = row.accepted_reception_ids.map(id => byReception.get(id)).filter((time): time is bigint => time !== undefined);
        const lastReception = (localScheduling || row.published_at_ns !== null) && arrivals.length && arrivals.length === row.accepted_reception_ids.length
          ? arrivals.reduce((latest, time) => time > latest ? time : latest).toString() : null;
        const completed = row.published_at_ns !== null;
        const time = (value: string | null) => value === null ? "—" : seconds(value);
        return <tr key={row.task}><td>第 {row.task} 轮</td><td>{time(row.started_at_ns)}</td><td>{time(row.feature_ready_at_ns)}</td>
          <td>{time(lastReception)}</td><td>{time(row.fusion_started_at_ns)}</td><td>{time(row.published_at_ns)}</td>
          <td>{elapsed(row.started_at_ns, row.published_at_ns)}</td><td>{elapsed(row.started_at_ns, row.next_started_at_ns)}</td>
          {localScheduling && <>
            <td>{row.fusion_started_at_ns ? elapsed(row.fusion_started_at_ns, row.published_at_ns) : "—"}</td>
            <td>{row.guard_start_ns ? elapsed(row.guard_start_ns, row.committed_at_ns ?? null) : "—"}</td>
            <td>{time(row.next_started_at_ns)}</td>
            <td>{row.active_senders ?? "—"}{row.fallback_senders ? ` · 回退 ${row.fallback_senders}` : ""}</td>
          </>}
          <td>{row.accepted_reception_ids.length} / {row.source_count}</td>
          <td><span className={completed ? "analysis-status complete" : "analysis-status pending"}>
            {completed ? "已完成" : row.status === "InsufficientSources" ? "有效来源不足" : row.status === "RankDeficient" ? "定位几何不足" : "失败"}
          </span></td></tr>;
      })}</tbody></table>{onlyFailed && tasks.length === successful.length && <p className="analysis-empty">无失败轮次。</p>}</div>
  </section>;
}

function Facts({ rows }: { rows: Array<[string, string | number, string?]> }) {
  return <table className="analysis-facts"><thead><tr><th>统计量</th><th>本次值</th><th>单位 / 统计口径</th></tr></thead><tbody>{rows.map(([label, value, unit]) => <tr key={label}><th scope="row">{label}</th><td>{value}</td><td>{unit ?? "—"}</td></tr>)}</tbody></table>;
}

function ExplainedValues({ rows }: { rows: Array<{ label: string; value: string | number; unit?: string; explanation?: string }> }) {
  return <dl className="analysis-explained-values">{rows.map(row => <div key={row.label}><dt>{row.label}{row.explanation && <small>{row.explanation}</small>}</dt><dd>{row.value}{row.unit && <span> {row.unit}</span>}</dd></div>)}</dl>;
}

function SampleTable({ rows }: { rows: Array<[string, string, readonly number[]]> }) {
  const populated = rows.flatMap(([label, unit, values]) => { const summary = sampleSummary(values); return summary ? [{ label, unit, ...summary }] : []; });
  if (!populated.length) return <p className="analysis-note">暂无样本记录。</p>;
  return <table className="analysis-samples"><thead><tr><th>统计量 / 单位</th><th>样本数 n</th><th>最小值</th><th>均值</th><th>最大值</th></tr></thead><tbody>{populated.map(row => <tr key={row.label}><th scope="row">{row.label}<small>{row.unit}</small></th><td>{row.count}</td><td>{quantity(row.minimum, row.unit)}</td><td>{quantity(row.mean, row.unit)}</td><td>{quantity(row.maximum, row.unit)}</td></tr>)}</tbody></table>;
}

function ObservedChart({ title, unit, points, step = false }: { title: string; unit: string; points: readonly TrendPoint[]; step?: boolean }) {
  if (!points.length) return null;
  const start = points.reduce((first, point) => BigInt(point.timeNs) < first ? BigInt(point.timeNs) : first, BigInt(points[0].timeNs));
  const end = points.reduce((last, point) => BigInt(point.timeNs) > last ? BigInt(point.timeNs) : last, start);
  const summary = sampleSummary(points.map(point => point.value))!;
  const low = step ? 0 : summary.minimum, high = summary.maximum;
  const coords = points.map(point => ({ x: 64 + Number(BigInt(point.timeNs) - start) / Number(end - start || 1n) * 422, y: 161 - (point.value - low) / (high - low || 1) * 132 }));
  const path = coords.map((point, i) => i === 0 ? `M${point.x},${point.y}` : step ? `H${point.x}V${point.y}` : `L${point.x},${point.y}`).join(" ");
  return <figure className="analysis-figure"><figcaption>{title} <span>{unit}</span></figcaption><svg viewBox="0 0 520 210" role="img" aria-label={`${title}趋势`}>
    {[0, 0.5, 1].map(ratio => <g key={ratio}><line x1="64" x2="486" y1={161 - ratio * 132} y2={161 - ratio * 132} className="analysis-grid-line" /><text x="54" y={165 - ratio * 132} textAnchor="end">{quantity(low + (high - low) * ratio, unit)}</text></g>)}
    <path d="M64 20V161H486" className="analysis-axis" />{step && <path d={path} className="analysis-curve" />}
    {coords.map((point, index) => <circle key={index} cx={point.x} cy={point.y} r={step ? 2.3 : 3} className="analysis-point"><title>{`${quantity(points[index].value, unit)} ${unit} · ${formatNanoseconds(points[index].timeNs)}`}</title></circle>)}
    <text x="64" y="184">{number(Number(start) / 1e9)}</text><text x="486" y="184" textAnchor="end">{number(Number(end) / 1e9)}</text><text x="274" y="203" textAnchor="middle">仿真时间 / s</text>
  </svg></figure>;
}

export function ResultAnalysis({ result, events = [], experiment: experimentInput, scenario, physicalLayer, eventStreamComplete = false, modeControl }: ResultAnalysisProps) {
  const reportId = useId();
  const [selectedTab, setTab] = useState("overview");
  const [fusionId, selectFusion] = useState<string | null>(null);
  const [receiveScope, setReceiveScope] = useState<"auto" | "target" | "all">("auto");
  const [failedOnly, setFailedOnly] = useState(false);
  const [incompleteOnly, setIncompleteOnly] = useState(false);
  const stats = useMemo(() => resultEventStatistics(result, events, eventStreamComplete), [result, events, eventStreamComplete]);
  const trends = useMemo(() => cumulativeTrends(stats.events), [stats.events]);
  const experiment = matchingRunExperiment(result, experimentInput);
  const rounds = useMemo(() => detectionRounds(result, stats, experiment, scenario), [result, stats, experiment, scenario]);
  const mode = physicalMode(result, physicalLayer ?? experiment?.phy.physical_layer), p = result.projection;
  const hasWaveform = mode === "B" || mode === "C";
  const independentTasks = result.provenance?.detection_tasks as DetectionTask[] | undefined;
  const communicationOnly = (experiment?.fusion.workload ?? result.provenance?.workload) === "CommunicationOnly";
  const sections = [["overview", "运行概览"], ["acoustic", mode === "C" ? "信道资源" : "水声链路"],
    ...(hasWaveform ? [["waveform", "波形通信"]] : []), ...(!communicationOnly ? [["fusion", "探测融合"]] : []), ...(rounds || independentTasks ? [["rounds", "逐轮记录"]] : [])];
  const tab = sections.some(([id]) => id === selectedTab) ? selectedTab : "overview";
  const panel = (id: string) => ({ id: `${reportId}-${id}`, role: "tabpanel", "aria-labelledby": `${reportId}-tab-${id}`, hidden: tab !== id, tabIndex: 0 });
  const targetScope = receiveScope === "target" || (receiveScope === "auto" && stats.targetAttempts > 0);
  const frames = useMemo(() => (result.visualization?.waveform ?? []).filter(frame => {
    if (!targetScope) return true;
    const tx = stats.transmissions.get(frame.transmission_id);
    return tx?.payload.target.type === "Unicast" && tx.payload.target.node_id === frame.receiver_node_id;
  }), [result.visualization?.waveform, stats.transmissions, targetScope]);
  const waveform = useMemo(() => waveformSummary({ ...result, visualization: result.visualization ? { ...result.visualization, waveform: frames } : undefined }), [result, frames]);
  const visibleFrames = failedOnly ? frames.filter(f => !f.crc_ok) : frames;
  const fusedIndex = Math.max(0, result.fusion_results.findIndex(item => item.fusion_sequence === fusionId));
  const fused = result.fusion_results[fusedIndex];
  const sources = result.visualization?.fusion_sources.filter(item => item.fusion_sequence === fused?.fusion_sequence);
  const distinctSources = sources ? [...new Set(sources.map(item => item.node_id))] : null;
  const observedSnr = hasWaveform ? stats.waveformSnr : mode === "A" ? stats.snr : [];
  const delaySummary = sampleSummary(stats.delay), lossSummary = sampleSummary(stats.loss), snrSummary = sampleSummary(observedSnr);
  const unavailableSnr = hasWaveform && stats.waveformNoNoise > 0 && stats.waveformNoSignal === 0 && stats.waveformPowerMissing === 0
    ? "未加噪声" : hasWaveform && stats.waveformNoSignal > 0 && stats.waveformNoNoise === 0 && stats.waveformPowerMissing === 0 ? "无信号功率" : "未记录";
  const modeled = stats.events.flatMap(event => event.trace.kind === "Reception" && event.trace.payload.quality?.source === "Modeled" ? [{ timeNs: event.trace.occurred_at_ns, value: event.trace.payload.quality.bit_error_rate }] : []);
  const mixedRates = Boolean((result.provenance?.recorded_proxy as RecordedProxyResolved | undefined)?.transmitter_modulations?.length);
  const airtime = result.provenance?.payload_airtime as { payload_bits: string; duration_ns: string } | null | undefined;
  const payloadRate = airtime && Number(airtime.duration_ns) > 0
    ? Number(airtime.payload_bits) * 1e9 / Number(airtime.duration_ns) : null;
  const framedRate = airtime && result.provenance?.transmitted_frame_bits
    ? Number(result.provenance.transmitted_frame_bits) * 1e9 / Number(airtime.duration_ns) : null;
  const goodput = independentTasks && airtime && Number(p.transmission_count) > 0 && Number(p.simulation_duration_ns) > 0
    ? Number(p.local_delivery_count) * Number(airtime.payload_bits) / Number(p.transmission_count) * 1e9 / Number(p.simulation_duration_ns)
    : null;
  const longestFusion = result.fusion_results.reduce<bigint | null>((longest, item) => {
    const duration = BigInt(item.fusion_period_ns);
    return longest === null || duration > longest ? duration : longest;
  }, null);
  return <article className="result-analysis-paper report-v2">
    <header className="analysis-heading"><div><small>实验结果</small><h2>{experiment?.name ?? "本次仿真结果"}</h2></div>{modeControl ?? <div className="analysis-mode">{mode === "A" ? "模式 A · 快速抽象仿真" : mode === "C" ? result.provenance?.recorded_proxy ? "模式 C · 实录样本代理网络" : "模式 C · 实录信道回放" : mode === "B" ? "模式 B · 波形级仿真" : "通信仿真方式未记录"}</div>}</header>
    {experiment?.identified_channel && <IdentifiedSummary v={experiment.identified_channel} />}
    {experiment?.static_channel && <StaticLinkSummary value={experiment.static_channel} />}
    <nav className="analysis-nav" role="tablist" aria-label="结果分区">{sections.map(([id, title], index) => <button type="button" role="tab" id={`${reportId}-tab-${id}`} aria-controls={`${reportId}-${id}`} aria-selected={tab === id} tabIndex={tab === id ? 0 : -1} key={id} onClick={() => setTab(id)} onKeyDown={event => {
      const next = event.key === "ArrowRight" ? (index + 1) % sections.length : event.key === "ArrowLeft" ? (index + sections.length - 1) % sections.length : event.key === "Home" ? 0 : event.key === "End" ? sections.length - 1 : null;
      if (next !== null) { event.preventDefault(); setTab(sections[next][0]); event.currentTarget.parentElement?.querySelectorAll<HTMLButtonElement>("button")[next]?.focus(); }
    }}>{title}</button>)}</nav>
    {!stats.complete && <p className="analysis-load-state" role="status">事件明细尚未完整载入 · 已载入 {stats.events.length} 条</p>}

    <div {...panel("overview")} className="analysis-panel">
      <div className="analysis-summary" aria-label="运行汇总">
        <div><small>仿真时长</small><strong title={formatNanoseconds(p.simulation_duration_ns)}>{seconds(p.simulation_duration_ns)}</strong></div>
        <div><small>参与节点</small><strong>{p.node_count}<em> 个</em></strong></div>
        <div><small>通信周期</small><strong>{p.cycle_count}<em> 轮</em></strong></div>
        <div><small>{communicationOnly ? "业务类型" : "融合结果"}</small><strong>{communicationOnly ? "通信传输" : <>{result.fusion_results.length}<em> 轮</em></>}</strong></div>
      </div>
      <section className="analysis-section"><h3>网络性能</h3><div className="analysis-two-column"><ExplainedValues rows={[
        { label: "通信传输速率（载荷）", value: payloadRate === null ? "未记录" : number(payloadRate), unit: payloadRate === null ? undefined : "bit/s" },
        framedRate !== null ? { label: "整帧发射速率", value: number(framedRate), unit: "bit/s" }
          : { label: "配置速率", value: mixedRates ? "逐节点配置" : experiment?.phy.bit_rate_bits_per_second ?? "未记录", unit: experiment && !mixedRates ? "bit/s" : undefined },
        ...(goodput === null ? [] : [{ label: "有效载荷吞吐率", value: number(goodput), unit: "bit/s" }]),
        { label: "所有节点发送次数", value: p.transmission_count, unit: "次" },
        { label: "目标成功接收次数", value: p.local_delivery_count, unit: "次" },
      ]} /><ObservedChart title="累计发送次数" unit="次" points={trends.transmissions} step /></div>
      <details className="analysis-diagnostic"><summary>网络统计明细</summary><Facts rows={[
        ["接收处理", p.reception_count, "次 · 含旁听"],
        ...(airtime ? [["发射载荷", airtime.payload_bits, "bit"], ["累计发射时长", formatNanoseconds(airtime.duration_ns), ""]] as Array<[string, string, string]> : []),
        ...(stats.events.length ? [["目标交付 / 旁听", `${stats.localDelivery} / ${stats.overheard}`, "次"], ["未解码 / 中继入队", `${stats.notDecoded} / ${stats.relay}`, "次"], ["目标有向链路", stats.links.size, "条"], ["去重目标交付", stats.deliveredPairs, "数据包 × 接收节点"]] as Array<[string, string | number, string]> : []),
        ...(stats.targetDecodeRatio !== null ? [["目标链路解码比例", percent(stats.targetDecodeRatio), `${stats.targetsDecoded} / ${stats.targetAttempts}`]] as Array<[string, string, string]> : []),
      ]} />{stats.receiveDurationSeconds.length > 0 && <SampleTable rows={[["发送至接收处理结束时长", "s", stats.receiveDurationSeconds]]} />}</details></section>
      {result.provenance?.bearing_capture_available === true && <a className="button" download href={apiClient.url(`/runs/${encodeURIComponent(result.run_id)}/bearing-evidence`)}>下载原始通信与方位记录</a>}
    </div>

    <div {...panel("acoustic")} className="analysis-panel">
    {mode === "C" ? <section className="analysis-section"><h3>实录信道资源</h3>
      {result.provenance?.recorded_proxy ? <ProxyResultEvidence source={result.provenance.recorded_proxy as RecordedProxyResolved} receptions={result.provenance.proxy_receptions as ProxyReceptionEvidence[] | undefined} />
        : result.provenance?.recorded_channel ? <RecordedSource source={result.provenance.recorded_channel as RecordedChannelConfig} /> : <p className="analysis-empty">未保存信道资源清单。</p>}
      <span className="analysis-scope">归一化 CIR · 波形回放</span>
      <SampleTable rows={[["样本信号 / 噪声功率比（非标定）", "dB", stats.waveformSnr]]} />
    </section> : <section className="analysis-section"><div className="analysis-section-heading"><h3>水声链路</h3><span className="analysis-scope">全部接收链路 · 含旁听</span></div>
      <div className="analysis-two-column"><ExplainedValues rows={[
        { label: "平均传播时延", value: delaySummary ? number(delaySummary.mean) : "未记录", unit: delaySummary ? "s" : undefined },
        { label: "平均传播损失", value: lossSummary ? number(lossSummary.mean, 2) : "未记录", unit: lossSummary ? "dB" : undefined },
        { label: mode === "A" ? "平均接收信噪比 SNR（模型）" : "平均接收信噪比 SNR", value: snrSummary ? number(snrSummary.mean, 2) : unavailableSnr, unit: snrSummary ? "dB" : undefined },
      ]} /><ObservedChart title="传播时延分布" unit="s" points={trends.delay} /></div>
      <details className="analysis-diagnostic"><summary>链路统计明细</summary><div className="analysis-inline-stats"><span>有传播路径 <b>{p.channel_signal_count}</b></span><span>无传播路径 <b>{p.channel_no_arrival_count}</b></span></div>
        <SampleTable rows={[["首达时延", "s", stats.delay], ["传播损失", "dB", stats.loss], ["多径数量", "条", stats.paths], ["接收信噪比", "dB", observedSnr], ...(mode === "A" ? [["理论误码率（BPSK / AWGN）", "BER", stats.modeledBer] as [string, string, readonly number[]]] : [])]} />
        <div className="analysis-charts"><ObservedChart title="传播损失分布" unit="dB" points={trends.loss} />{mode === "A" && <ObservedChart title="理论误码率" unit="BER" points={modeled} />}</div>
      </details>
      <details className="analysis-diagnostic"><summary>逐链路记录</summary><div className="analysis-scroll"><table><thead><tr><th>时间 / s</th><th>发送序号</th><th>链路</th><th>时延 / s</th><th>传播损失 / dB</th><th>多径数</th></tr></thead><tbody>{stats.events.map(event => {
        if (event.trace.kind !== "ChannelOutcome" || event.trace.payload.outcome.type !== "Signal") return null;
        const item = event.trace.payload, outcome = event.trace.payload.outcome, tx = stats.transmissions.get(item.transmission_id);
        return <tr key={event.sequence}><td>{number(Number(BigInt(event.trace.occurred_at_ns)) / 1e9)}</td><td>{item.transmission_id}</td><td>{tx ? `N${tx.payload.sender_node_id}` : "—"} → N{item.receiver_node_id}</td><td>{number(Number(BigInt(outcome.first_arrival_delay_ns)) / 1e9)}</td><td>{number(outcome.aggregate_transmission_loss_db, 2)}</td><td>{outcome.path_count}</td></tr>;
      })}</tbody></table></div></details>
    </section>}
    </div>

    {hasWaveform && <div {...panel("waveform")} className="analysis-panel"><section className="analysis-section">
      <div className="analysis-section-heading"><h3>波形通信</h3><label className="analysis-select">接收范围<select aria-label="波形接收范围" value={targetScope ? "target" : "all"} onChange={e => setReceiveScope(e.target.value as "target" | "all")}><option value="target">目标链路（单播）</option><option value="all">全部接收（含旁听）</option></select></label></div>
      <span className="analysis-scope">波形解调统计 · {waveform.frames} 帧</span>
      {waveform.frames ? <><div className="analysis-waveform-metrics"><ExplainedValues rows={[
        { label: "解调后错误比特", value: String(waveform.errors), unit: "bit" },
        { label: "已比较比特", value: String(waveform.bits), unit: "bit" },
        { label: "通信误码率 BER", value: waveform.ber === null ? "—" : berNumber(waveform.ber) },
        { label: "CRC 校验", value: `${waveform.crcPassed} 通过 / ${waveform.crcFailed} 失败` },
      ]} /></div>
      <details className="analysis-diagnostic"><summary>逐帧误码与校验记录</summary>
        <div className="analysis-table-toolbar"><label><input type="checkbox" checked={failedOnly} onChange={e => setFailedOnly(e.target.checked)} />仅看 CRC 失败</label><span>{visibleFrames.length} 帧</span></div>
        <div className="analysis-scroll"><table aria-label="逐帧误码与校验"><thead><tr><th>发送序号</th><th>链路</th><th>错误 / 比较比特</th><th>BER</th><th>CRC</th></tr></thead><tbody>{visibleFrames.map((item, index) => {
          const tx = stats.transmissions.get(item.transmission_id);
          return <tr key={`${item.transmission_id}-${item.receiver_node_id}-${index}`}><td>{item.transmission_id}</td><td>{tx ? `N${tx.payload.sender_node_id}` : "—"} → N{item.receiver_node_id}</td><td>{item.bit_error_count} / {item.payload_bit_count}</td><td>{BigInt(item.payload_bit_count) ? berNumber(Number(item.bit_error_count) / Number(item.payload_bit_count)) : "—"}</td><td><span className={item.crc_ok ? "crc-intact" : "crc-damaged"}>{item.crc_ok ? "通过" : "失败"}</span></td></tr>;
        })}</tbody></table>{!visibleFrames.length && <p className="analysis-empty">无符合条件的记录。</p>}</div>
      </details></> : <p className="analysis-empty">{targetScope ? "暂无目标链路波形记录。" : "未保存波形接收帧。"}</p>}
    </section></div>}

    {!communicationOnly && <div {...panel("fusion")} className="analysis-panel"><section className="analysis-section"><div className="analysis-section-heading"><h3>探测与融合</h3><span className="analysis-scope">特征级融合</span></div>
      <div className="analysis-process"><span>特征报告 <b>{result.visualization?.generated_feature_count ?? "—"}</b></span><span>融合结果 <b>{result.fusion_results.length}</b></span><span>最大融合窗口 <b>{longestFusion === null ? "—" : seconds(longestFusion.toString())}</b></span></div>
      {fused ? <><div className="analysis-fusion-controls"><label className="analysis-select">融合轮次<select aria-label="融合轮次" value={fused.fusion_sequence} onChange={e => selectFusion(e.target.value)}>{result.fusion_results.map(f => <option key={f.fusion_sequence} value={f.fusion_sequence}>第 {f.fusion_sequence} 轮 · {seconds(f.completed_at_ns)}</option>)}</select></label>
        <div><button type="button" disabled={fusedIndex === 0} onClick={() => selectFusion(result.fusion_results[fusedIndex - 1].fusion_sequence)}>上一轮</button><button type="button" disabled={fusedIndex === result.fusion_results.length - 1} onClick={() => selectFusion(result.fusion_results[fusedIndex + 1].fusion_sequence)}>下一轮</button></div></div>
        <div className="analysis-fusion-metrics"><ExplainedValues rows={[
          { label: "有效方位维数", value: fused.observation_count, unit: "条" },
          { label: "观测来源节点", value: distinctSources?.length ? distinctSources.map(id => `N${id}`).join("、") : "未记录" },
          { label: "融合窗口时长", value: seconds(fused.fusion_period_ns) },
          { label: "目标位置估计（X，Y）", value: `(${number(fused.estimated_target_x_meters)}, ${number(fused.estimated_target_y_meters)})`, unit: "m" },
        ]} /></div>
        <details className="analysis-diagnostic"><summary>观测来源与时间记录</summary><div className="analysis-inline-stats"><span>窗口开始 <b>{seconds(fused.started_at_ns)}</b></span><span>融合完成 <b>{seconds(fused.completed_at_ns)}</b></span></div>
        {sources?.length ? <div className="analysis-source-chips">{sources.map(s => <span key={`${s.node_id}-${s.observation_sequence}`}>N{s.node_id} / #{s.observation_sequence}</span>)}</div> : <p className="analysis-empty">未记录来源明细。</p>}</details>
      </> : <p className="analysis-empty">尚未形成融合结果。</p>}
    </section></div>}

    {independentTasks && <div {...panel("rounds")} className="analysis-panel"><IndependentDetectionTaskList tasks={independentTasks} events={stats.events} /></div>}
    {!independentTasks && rounds && <div {...panel("rounds")} className="analysis-panel"><section className="analysis-section" aria-label="分布式探测逐轮核对"><div className="analysis-section-heading"><h3>分布式探测 · 逐轮记录</h3><label className="analysis-filter"><input type="checkbox" checked={incompleteOnly} onChange={e => setIncompleteOnly(e.target.checked)} />仅看观测未收齐轮次</label></div>
      <div className="analysis-round-summary"><span>{rounds.expected.map(id => `N${id}`).join("、")} → N{rounds.receiver}</span><span>已完成 <b>{rounds.rows.length}</b> 轮</span><span>观测收齐 <b>{rounds.rows.filter(r => r.complete).length}</b> 轮</span></div>
      <div className="analysis-scroll analysis-round-scroll"><table><thead><tr><th>轮次</th><th>起止 / s</th><th>周期时长</th><th>发送节点</th><th>交付节点</th><th>同周期观测 / 来源节点</th><th>状态</th></tr></thead><tbody>{rounds.rows.filter(r => !incompleteOnly || !r.complete).map(r => {
        const crossCycle = result.fusion_results.some(f => f.completed_at_ns === r.endNs && BigInt(f.started_at_ns) < BigInt(r.startNs));
        return <tr key={r.number}><td>第 {r.number} 轮</td><td>{seconds(r.startNs)} – {seconds(r.endNs)}</td><td>{seconds(r.durationNs)}</td><td>{r.sent} / {rounds.expected.length}</td><td>{r.delivered} / {rounds.expected.length}</td><td>{r.observations} / {r.sources ?? "未记录"}</td><td><span className={r.complete ? "analysis-status complete" : "analysis-status pending"}>{r.complete ? "观测收齐" : !rounds.eventCoverageComplete ? "记录未载全" : crossCycle ? "跨周期融合" : "来源未齐备"}</span></td></tr>;
      })}</tbody></table>{incompleteOnly && rounds.rows.every(r => r.complete) && <p className="analysis-empty">无符合条件的轮次。</p>}</div>
    </section></div>}

    <details className="analysis-methods"><summary>本次实验的资源版本</summary><Facts rows={[["实验", result.experiment_id, `版本 ${result.experiment_version}`], ["场景", result.scenario_id, `版本 ${result.scenario_version}`], ["环境", result.environment_asset_id, `格式版本 ${result.environment_format_version}`], ["最终状态快照", p.final_snapshot_version], ["运行编号", result.run_id], ["仿真时长原始值", p.simulation_duration_ns, "ns"]]} /></details>
  </article>;
}
