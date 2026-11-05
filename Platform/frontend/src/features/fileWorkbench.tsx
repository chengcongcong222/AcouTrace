import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { apiClient } from "../api/client";
import type { FileInput, FilePlan, FileRequest, FileSelection } from "../api/fileTypes";
import { ErrorState, LoadingState } from "../components/common";
import { RecordedWorkspaceNav } from "./channelAnalysis";
import { FileDataInput, FileComparison } from "./fileDataInput";
import "./fileWorkbench.css";

type FileDraft = {file: FileInput | null; name: string; selections: FileSelection[]; chunk: number;
  modulation: FileRequest["modulation"]; receiverVersion: 1 | 2; rate: number; amplitude: number; delay: number};
function loadFileDraft(): FileDraft | null {
  try {
    const d = JSON.parse(sessionStorage.getItem("recorded-file-draft-v1") ?? "null");
    if (!d || typeof d.name !== "string" || !Array.isArray(d.selections) ||
      !d.selections.every((s: FileSelection) => s && typeof s.asset_id === "string" && s.version === 1 && Number.isFinite(s.start_time_s)) ||
      ![d.chunk,d.rate,d.amplitude,d.delay].every(Number.isFinite) || ![1,2].includes(d.receiverVersion) ||
      !["Osdm","Bpsk","Bfsk"].includes(d.modulation) ||
      (d.file !== null && (!d.file || typeof d.file.sha256 !== "string" || typeof d.file.filename !== "string" || !Number.isFinite(d.file.bytes)))) return null;
    return d;
  } catch { return null; }
}

export const fileState = (s: string) => s.startsWith("Running") ? "正在运行" :
  ({Queued: "排队中", Completed: "执行完成", Failed: "执行失败", PartialFailed: "部分执行失败",
    Interrupted: "已中断", ArchiveFailed: "归档失败", Canceled: "已取消"}[s] ?? s);
const state = fileState;
const number = (n: number) => !Number.isFinite(n) ? "未记录" :
  n !== 0 && Math.abs(n) < .001 ? n.toExponential(2) :
  Number(n.toPrecision(4)).toLocaleString("zh-CN", {maximumFractionDigits: 4});

export function FileWorkbench() {
  const [draft] = useState(loadFileDraft);
  const navigate = useNavigate();
  const resources = useQuery({queryKey: ["file-resources"], queryFn: apiClient.fileResources});
  const [file, setFile] = useState<FileInput | null>(draft?.file ?? null);
  const [name, setName] = useState(draft?.name ?? "文件传输测试");
  const [selections, setSelections] = useState<FileSelection[]>(draft?.selections ?? []);
  const [chunk, setChunk] = useState(draft?.chunk ?? 128);
  const [modulation, setModulation] = useState<FileRequest["modulation"]>(draft?.modulation ?? "Osdm");
  const [receiverVersion, setReceiverVersion] = useState<1 | 2>(draft?.receiverVersion ?? 2);
  const [rate, setRate] = useState(draft?.rate ?? 6000);
  const [amplitude, setAmplitude] = useState(draft?.amplitude ?? 1);
  const [delay, setDelay] = useState(draft?.delay ?? .1);
  useEffect(() => {
    try {sessionStorage.setItem("recorded-file-draft-v1", JSON.stringify({file,name,selections,chunk,modulation,receiverVersion,rate,amplitude,delay}));} catch { /* optional convenience, never an execution authority */ }
  }, [file,name,selections,chunk,modulation,receiverVersion,rate,amplitude,delay]);
  const [error, setError] = useState<unknown>(null);
  const [preview, setPreview] = useState<{identity: string; plan: FilePlan} | null>(null);
  const [suggestion, setSuggestion] = useState<{identity: string; rate: number; chunk: number; plan: FilePlan} | null>(null);
  const request = (): FileRequest => ({name, filename: file?.filename ?? "", file_sha256: file?.sha256 ?? "",
    channels: selections, chunk_bytes: chunk, modulation, bit_rate_bps: rate, relative_amplitude: amplitude,
    deterministic_seed: 23, modeled_delay_s: delay, receiver_version: modulation === "Osdm" ? receiverVersion : 1, request_key: "preview"});
  const identity = JSON.stringify(request());
  const current = preview?.identity === identity ? preview.plan : null;
  const key = useRef<{identity: string; key: string} | null>(null);
  const upload = useMutation({mutationFn: apiClient.uploadFile,
    onSuccess: f => {setFile(f); setError(null); setPreview(null);}, onError: setError});
  const check = useMutation({mutationFn: () => {
    const body = request();
    return apiClient.previewFile(body).then(plan => ({identity: JSON.stringify(body), plan}));
  }, onSuccess: p => {setPreview(p); setError(null);}, onError: setError});
  const run = useMutation({mutationFn: () => {
    if (key.current?.identity !== identity) key.current = {identity, key: crypto.randomUUID()};
    return apiClient.createFile({...request(), request_key: key.current.key});
  }, onSuccess: r => {key.current = null; navigate(`/channel-tests/${r.group_id}`);}, onError: setError});
  const recommend = useMutation({mutationFn: async () => {
    const body = request();
    const selected = resources.data?.channels.filter(c => selections.some(s => s.asset_id === c.manifest.asset_id)) ?? [];
    const band = Math.min(...selected.map(c => c.manifest.usable_bandwidth_hz));
    const cap = Math.floor(band * (modulation === "Osdm" ? 2 : modulation === "Bfsk" ? .5 : 1));
    const rates = [...new Set([rate, 6000, 8000, 10000, 12000, 1000, 2000, 4000])].filter(r => r > 0 && r <= cap && (modulation !== "Osdm" || r % 2 === 0));
    let last: unknown = new Error("没有可用的速率候选，请检查信道带宽。");
    for (const r of rates) for (const bytes of [128, 256, 512, 1024, 2048]) {
      try { const plan = await apiClient.previewFile({...body, bit_rate_bps:r, chunk_bytes:bytes});
        return {identity:JSON.stringify(body), rate:r, chunk:bytes, plan};
      } catch (e) { last = e; }
    }
    throw last;
  }, onSuccess: s => {setSuggestion(s); setError(null);}, onError:setError});
  const busy = upload.isPending || check.isPending || run.isPending || recommend.isPending;
  const update = (id: string, patch: Partial<FileSelection>) => setSelections(s => s.map(c => c.asset_id === id ? {...c, ...patch} : c));
  return <div className="file-bench">
    <RecordedWorkspaceNav/>
    <header className="file-hero"><div><small>模式 C · 实录信道通信测试</small><h1>发送一个文件，检查真实接收结果</h1>
      <p>同一份文件经过不同 CIR 独立测试。逻辑链路不代表海域坐标；不需要 WOA 或 Bellhop。</p></div></header>
    {resources.error && <ErrorState error={resources.error}/>}
    <div className="file-design">
      <section className="file-card"><h2>1 · 待发送数据</h2>
        <fieldset disabled={busy}><label>实验名称<input value={name} maxLength={100} onChange={e => setName(e.target.value)}/></label>
          <FileDataInput busy={busy} select={f => {
            setFile(null); setPreview(null); setError(null);
            if (!f.size || f.size > 65536) {setError(new Error("请选择 1 字节至 64 KiB 的文件。")); return;}
            upload.mutate(f);
          }}/>
          <p role="status">{upload.isPending ? "正在上传并校验…" : file ? `${file.filename} · ${file.bytes} 字节 · 已保存` : "任意文件按原始字节发送，当前服务上限 64 KiB。"}</p>
          <label>波形<select value={modulation} onChange={e => {const m = e.target.value as FileRequest["modulation"]; setModulation(m); setRate(m === "Osdm" ? 6000 : 1000);}}>
            <option value="Osdm">OSDM · 训练序列接收</option><option value="Bpsk">BPSK</option><option value="Bfsk">BFSK</option></select></label>
          {modulation === "Osdm" && <label>接收方法<select value={receiverVersion} onChange={e => setReceiverVersion(Number(e.target.value) as 1 | 2)}>
            <option value={2}>时变跟踪 · v2</option><option value={1}>固定训练估计 · v1（旧版对照）</option>
          </select><small>当前接收机在部分实录信道仍会失败，尚未通过四信道整文件接收验证。</small></label>}
          <details><summary>研究设置</summary><div className="file-fields">
            <label>标称比特率（bit/s）<input type="number" min={1} value={rate} onChange={e => setRate(Number(e.target.value))}/></label>
            <label>每包文件字节数<input type="number" min={16} max={2048} value={chunk} onChange={e => setChunk(Number(e.target.value))}/></label>
            <label>发送相对幅度<input type="number" min={0.001} step={0.1} value={amplitude} onChange={e => setAmplitude(Number(e.target.value))}/></label>
            <label>建模传播参考时延（s）<input type="number" min={.001} max={10} step={.1} value={delay} onChange={e => setDelay(Number(e.target.value))}/></label>
          </div><p>参考时延是调度假设，不是实测距离推算。固定种子 23；包头 56 字节。每包独立解码，不自动重传；OSDM 使用版本化预设，不是在线自适应。</p></details>
        </fieldset>
        <div className="file-link" aria-label="单向文件传输链路"><span>发送端<br/><b>文件分包 → 调制</b></span><strong>→ CIR →</strong><span>接收端<br/><b>解码 → CRC → 重组</b></span></div>
      </section>
      <section className="file-card"><h2>2 · 选择信道与噪声</h2><p>最多 8 个同载频 CIR，按同一发送时序依次运行。</p>
        {resources.isPending && <LoadingState/>}
        {resources.data?.channels.length === 0 && <p>尚未安装实录 CIR。请先由管理员导入官方信道资源。</p>}
        <fieldset disabled={busy} className="file-channels">{resources.data?.channels.map(c => {
          const m = c.manifest, selected = selections.find(s => s.asset_id === m.asset_id);
          const pairing = resources.data.noise_pairing[m.asset_id];
          const noises = resources.data.noise.filter(n => n.manifest.center_frequency_hz === m.fc &&
            n.manifest.elements.length === 1 && n.manifest.elements[0] === m.element);
          return <article className={selected ? "selected" : ""} key={m.asset_id}>
            <label className="file-choice"><input type="checkbox" checked={!!selected} onChange={e => setSelections(s => e.target.checked ?
              [...s, {asset_id: m.asset_id, version: 1, start_time_s: 0, noise_asset_id: null}] : s.filter(x => x.asset_id !== m.asset_id))}/>
              <strong>{m.name}</strong><span>{number(m.fc / 1000)} kHz · {number(m.duration_s)} s · {m.axis_kind === "IndependentTrial" ? "试次" : "阵元"} {m.element + 1}</span></label>
            {selected && <div className="file-fields"><label>录音起点（s）<input type="number" min={0} step={0.1} value={selected.start_time_s}
              onChange={e => update(m.asset_id, {start_time_s: Number(e.target.value)})}/></label>
              <label>接收端噪声<select value={selected.noise_asset_id ?? ""} onChange={e => update(m.asset_id, {noise_asset_id: e.target.value || null})}>
                <option value="">不额外加噪声（基线）</option>
                <option value="@recommended">自动选择官方配套模型{pairing?.asset_ids.length ? "" : "（资源待安装）"}</option>
                {noises.map(n => <option key={n.manifest.asset_id} value={n.manifest.asset_id}>
                  {pairing?.asset_ids.includes(n.manifest.asset_id) ? "配套 · " : "手动 · "}{n.manifest.name} · 相对幅度 {n.manifest.amplitude_scale}</option>)}</select>
                <small>{pairing?.source ? `对应模型：${pairing.source}。` : ""}{pairing?.message}</small></label>
            </div>}
            <details><summary>信道参数与来源</summary>
              <p>可用带宽 {number(m.usable_bandwidth_hz)} Hz；延迟采样率 {number(m.fs_delay)} Hz；信道快照率 {number(m.fs_time)} Hz。后二者不是发射波形采样率。</p>
              <p>跟踪方式：{String(m.tracking ?? "未记录")}；{m.axis_kind === "IndependentTrial" ? "独立试次，不能当作同步接收阵列" : "接收阵元，不代表额外发射节点"}。</p>
              <p>数据许可：{m.license ?? "未记录"}</p>
            </details></article>;
        })}</fieldset>
        <small>{resources.data?.noise_notice}</small>
      </section>
    </div>
    <section className="file-card file-launch"><div><h2>3 · 检查并运行</h2>
      <p>推荐功能检查分包、带宽和录音覆盖，不保证解码成功；不会改变信道、起点或噪声。</p>
      {suggestion?.identity === identity && <p role="status">建议 {suggestion.rate} bit/s、每包 {suggestion.chunk} 字节，预计 {number(suggestion.plan.duration_per_channel_s)} s。<button disabled={busy} onClick={() => {setRate(suggestion.rate); setChunk(suggestion.chunk); setPreview({identity:JSON.stringify({...request(),bit_rate_bps:suggestion.rate,chunk_bytes:suggestion.chunk}),plan:suggestion.plan});setSuggestion(null);}}>应用推荐配置</button></p>}
      {current ? <p role="status">{current.packet_count} 包 × {current.channel_count} 个信道 · 每信道 {number(current.duration_per_channel_s)} s · {current.notice}</p> :
        <p>先校验录音时长、波形带宽和噪声兼容性；修改输入后需重新检查。</p>}</div>
      <div><button disabled={busy || !file || !selections.length || !name.trim()} onClick={() => recommend.mutate()}>{recommend.isPending ? "正在匹配参数…" : "推荐可运行配置"}</button><button disabled={busy || !file || !selections.length || !name.trim()} onClick={() => check.mutate()}>{check.isPending ? "正在检查…" : "检查配置"}</button>
        <button className="primary" disabled={busy || !current} onClick={() => run.mutate()}>{run.isPending ? "正在冻结输入…" : "开始文件传输测试"}</button></div>
      {error != null && <ErrorState error={error}/>}
    </section>
  </div>;
}

export function FileResultPage() {
  const id = useParams().groupId ?? "";
  const navigate = useNavigate();
  const key = useRef(crypto.randomUUID());
  const q = useQuery({queryKey: ["file-experiment", id], queryFn: () => apiClient.getFile(id),
    refetchInterval: query => query.state.data && (query.state.data.state.startsWith("Running") || query.state.data.state === "Queued") ? 1000 : false});
  const repeat = useMutation({mutationFn: () => apiClient.repeatFile(id, key.current),
    onSuccess: r => {key.current = crypto.randomUUID(); navigate(`/channel-tests/${r.group_id}`);}});
  const cancel = useMutation({mutationFn: () => apiClient.cancelFilePending(id), onSuccess: () => {void q.refetch();}});
  const archive = useMutation({mutationFn: () => apiClient.retryFileArchive(id), onSuccess: () => {void q.refetch();}});
  if (q.error) return <ErrorState error={q.error}/>;
  if (!q.data) return <LoadingState/>;
  const r = q.data;
  return <div className="file-bench"><RecordedWorkspaceNav/><header className="file-hero"><div><small>模式 C · 文件接收对照</small><h1>{r.request.name}</h1>
    <p role="status">{state(r.state)} · {r.request.filename} · {r.plan.file_bytes} 字节 · {r.plan.packet_count} 包</p></div>
    <Link to="/workspace/channel-history">返回实验记录</Link></header>
    <section className="file-card"><h2>各信道接收结果</h2><p>执行完成不代表文件传输成功。未判决帧单列，不计为零误码；下载需 CRC 交付和整文件 SHA-256 一致。</p>
      {r.members.some(m => m.metrics?.crc_fail) && <p>无额外噪声仍可能受多径和时变影响；CRC 失败表示当前波形 / 接收机未正确还原该帧。</p>}
      <div className="file-table"><table><thead><tr><th>CIR / 任务状态</th><th>完整文件</th><th>已收 / 应收包</th><th>CRC 通过 / 失败</th><th>未判决</th><th>错误位 / 比较位</th><th>BER（含包头）</th><th>接收文件</th></tr></thead>
        <tbody>{r.members.map(m => <tr key={m.member}><td>{m.channel}<small>{state(m.state)}</small></td>
          <td className={m.report?.status === "Verified" ? "file-ok" : ""}>{m.report?.status === "Verified" ? "校验一致" : m.report?.status === "Incomplete" ? "不完整" : m.report ? "校验失败" : ["Queued", "Running"].includes(m.state) ? "待接收" : "无接收结果"}</td>
          <td>{m.report ? `${m.report.accepted_frames} / ${m.report.expected_frames}` : "—"}</td>
          <td>{m.metrics ? `${m.metrics.crc_pass} / ${m.metrics.crc_fail}` : "—"}</td><td>{m.metrics?.no_decision ?? "—"}</td>
          <td>{m.metrics ? `${m.metrics.error_bits} / ${m.metrics.compared_bits}` : "—"}</td>
          <td>{m.metrics?.ber == null ? "未评估" : m.metrics.ber === 0 ? "0（本次样本）" : m.metrics.ber.toLocaleString("zh-CN", {maximumSignificantDigits: 6, useGrouping: false})}</td>
          <td>{m.report?.status === "Verified" ? <a href={apiClient.url(`/file-experiments/${id}/members/${m.member}/download`)} download={`received-${r.request.filename}`}>下载</a> : "不可完整下载"}</td></tr>)}</tbody></table></div>
      {r.members.map(m => <details key={m.member}><summary>{m.channel} · 接收与校验详情</summary>
        {m.report && <FileComparison group={id} member={m.member} filename={r.request.filename} verified={m.report.status === "Verified"}/>}
        {m.failure && <p role="alert">{m.failure.message}</p>}
        <p>录音起点样本 {m.start_sample} · {m.noise.mode === "None" ? "不额外加噪声" :
          `${m.noise.manifest?.name} · 种子 ${m.noise.manifest?.seed} · 相对幅度 ${m.noise.manifest?.amplitude_scale}`}</p>
        {m.report && <><p>已接收文件数据 {m.report.received_bytes} / {m.report.expected_bytes} 字节。缺失包序号（从 0 起）：{m.report.missing_frames.length ? m.report.missing_frames.join(", ") : "无"}；无效包 {m.report.invalid_frames}；重复包 {m.report.duplicate_frames}。</p>
          <div className="file-block-map" aria-label="文件分包接收图">{Array.from({length: Math.min(m.report.expected_frames, 1024)}, (_, i) => {
            const missing = m.report!.missing_frames.includes(i);
            return <span key={i} className={missing ? "missing" : "received"} title={`包 ${i}：${missing ? "未收到有效数据" : "已收到"}`}>{i}</span>;
          })}</div><p>绿色：有效交付的分包；空心：未有效交付。下方诊断可查看已判决的错误字节，不用原文件填补缺失部分。</p>
          <p>完整性校验：{m.report.status === "Verified" ? "接收文件与原文件一致" : "尚未收到完整且一致的文件"}</p></>}
        <p>{m.metrics?.ber_scope}</p>
        {!!m.receptions.length && <div className="file-table"><table><thead><tr><th>接收结束（s）</th><th>接收状态</th><th>错误位 / 比较位</th><th>相对信号功率 / 噪声功率</th></tr></thead>
          <tbody>{m.receptions.map(e => <tr key={e.transmission_id}><td>{number(Number(e.at_ns)/1e9)}</td><td>{!e.waveform ? "未能判决" : e.waveform.crc_ok ? "CRC 通过" : "CRC 未通过"}</td>
            <td>{e.waveform ? `${e.waveform.bit_error_count} / ${e.waveform.payload_bit_count}` : "未评估"}</td><td>{e.waveform ? `${number(e.waveform.signal_power_relative)} / ${number(e.waveform.noise_power_relative)}` : "—"}</td></tr>)}</tbody></table></div>}
      </details>)}
    </section>
    <section className="file-card file-launch"><div><h2>冻结配置与复现</h2><p>原文件字节、CIR、噪声实现、分包和波形参数随实验归档；重跑不读取后续编辑。</p>
      <details><summary>查看实际设置</summary><p>{r.request.modulation} · {r.request.bit_rate_bps} bit/s · 每包文件 {r.request.chunk_bytes} 字节 · 相对幅度 {r.request.relative_amplitude} · 种子 {r.request.deterministic_seed}</p>
        {r.request.modulation === "Osdm" && <p>接收方法：{r.request.receiver_version === 3 ? "弱路径保留 · v3（实验性对照）" : r.request.receiver_version === 2 ? "时变跟踪 · v2" : "固定训练估计 · v1"}</p>}
        <p>预设 {r.plan.preset} · 每包发送 {number(r.plan.airtime_per_frame_s)} s · 调度间隔 {number(r.plan.cycle_s)} s · 建模参考时延 {r.request.modeled_delay_s} s（非实测）。</p></details></div>
      <button disabled={!r.rerun_available || repeat.isPending} onClick={() => repeat.mutate()}>{repeat.isPending ? "校验并重跑…" : "按冻结配置重跑"}</button>
      {r.members.some(m => m.state === "Queued") && <button disabled={cancel.isPending} onClick={() => cancel.mutate()}>取消尚未开始的信道测试</button>}
      <a href={apiClient.url(`/run-groups/${encodeURIComponent(id)}/export`)} download>导出完整实验记录</a>
      {repeat.error && <ErrorState error={repeat.error}/>}
      {(cancel.error || archive.error) && <ErrorState error={cancel.error || archive.error}/>}
      {r.archive_failure && <><p role="alert">{r.archive_failure.message}</p><button disabled={archive.isPending} onClick={() => archive.mutate()}>重试保存结果</button></>}
    </section>
  </div>;
}
