import { binary } from "../../api/identified";
import { useEffect, useState, useRef } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { apiClient } from "../../api/client";
import { Graph, type Trace } from "./Graph";
import {
  type Data,
  type Task,
  type Quality,
  type NmseState,
  type Asset,
  type Candidate,
  type Detail,
  type Config,
  get,
  resource,
  source,
  tasks,
  ref,
  caption,
  available,
  isActive,
} from "../../api/identified";
import "./workspace.css";
type Samples = {
  index: number[];
  i: number[];
  q: number[];
  hz: number[];
  spectrum: number[];
};
const tabs = ["数据管理", "信道辨识", "一致性与评价", "资源发布"];
const db = (x: number | null | undefined, state?: NmseState) =>
  x != null
    ? x.toFixed(2) + " dB"
    : state === "ExactMatch"
      ? "精确匹配"
      : "无法评价";
function predictionName(pair: string) {
  switch (pair.toLowerCase()) {
    case "down":
      return "独立下扫频";
    case "bfsk":
      return "独立 BFSK";
    default:
      return "独立预测 · " + pair;
  }
}
const methods = { ridge: "正则化最小二乘", ls: "普通最小二乘", mf: "匹配滤波" };
const status = (t: Task) =>
  t.status === "failed"
    ? "失败"
    : t.status === "cancelled"
      ? "已取消"
      : t.stage;
function useRead<T>(path: string, watch = false) {
  return useQuery({
    queryKey: ["ci", path],
    queryFn: ({ signal }) => get<T>(path, undefined, signal),
    enabled: !!path,
    refetchInterval: watch ? 800 : false,
    retry: false,
  });
}
function Raw({ d }: { d: Detail }) {
  const [pair, select] = useState(0),
    [field, show] = useState("实部");
  const info = [
    d.manifest.training,
    ...d.manifest.validation_pairs.map((v) => v.pair),
  ][pair];
  const query = useRead<{ tx: Samples; rx: Samples }>(
    source + "/" + d.id + "/1/preview?pair=" + pair + "&limit=16384",
  );
  return (
    <>
      <div className="ci-row">
        <select
          aria-label="数据区间"
          value={pair}
          onChange={(e) => select(+e.target.value)}
        >
          {[
            d.manifest.training,
            ...d.manifest.validation_pairs.map((v) => v.pair),
          ].map((p, i) => (
            <option key={i} value={i}>
              {i ? predictionName(p.pair_id) : "训练波形"}
            </option>
          ))}
        </select>
        <select
          aria-label="波形分量"
          value={field}
          onChange={(e) => show(e.target.value)}
        >
          {["实部", "虚部", "幅度", "功率", "频谱"].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
      </div>
      {query.error?.message}
      {query.data &&
        (["tx", "rx"] as const).map((k) => {
          const s = query.data[k],
            sig = info[k],
            fft = field === "频谱";
          const trace = {
            label: k.toUpperCase(),
            x: fft ? s.hz : s.index.map((n) => (1000 * n) / sig.sample_rate_hz),
            y: fft
              ? s.spectrum
              : s.i.map((a, i) =>
                  field === "实部"
                    ? a
                    : field === "虚部"
                      ? s.q[i]
                      : field === "功率"
                        ? a * a + s.q[i] ** 2
                        : Math.hypot(a, s.q[i]),
                ),
          };
          return (
            <div key={k}>
              <Graph
                key={pair + field}
                title={(k === "tx" ? "发送" : "接收") + " · " + field}
                identity={d.id}
                nonnegative={field === "幅度" || field === "功率"}
                axis={fft ? "频率 / Hz" : "时间 / ms"}
                lines={[trace]}
              />
              <small>
                {sig.file.path} · {sig.sample_rate_hz} Hz · {sig.sample_count}{" "}
                点 · {sig.unit}{" "}
                {sig.source_sample_range &&
                  " · [" + sig.source_sample_range.join(", ") + ")"}
              </small>
            </div>
          );
        })}
    </>
  );
}

function Plots({
  task,
  q,
  version,
  gain,
}: {
  task: Task;
  q: Quality;
  version?: Asset;
  gain: string;
}) {
  const [kind, set] = useState("冲激响应"),
    [mode, choose] = useState("幅度");
  const path = tasks + "/" + task.id;
  const freq = kind === "频率响应";
  const response = kind === "冲激响应" || kind === "时延功率谱";
  const gainLabel =
    gain === "absolute_simulated_pressure_ratio"
      ? "声压比"
      : gain === "normalized"
        ? "归一化"
        : "相对幅度";
  const derived = version?.report.transform;
  const fs = version?.report.response.delay_grid_hz ?? task.config.grid;
  const index = q.validation.findIndex((v) => v.pair === kind);
  const names: Record<string, string> = freq
    ? { frequency: "辨识", referenceF: "参考" }
    : kind === "训练拟合"
      ? { trainRX: "接收", fit: "重构", residual: "残差" }
      : index >= 0
        ? {
            ["RX" + index]: "留出接收",
            ["prediction" + index]: "预测",
            ["error" + index]: "误差",
          }
        : { taps: "辨识", reference: "参考" };
  const keys = Object.keys(names).filter(
    (n) => q.hashes[n] && (!derived || n === "taps"),
  );
  const load = async (all = false): Promise<Trace[]> =>
    Promise.all(
      keys.map(async (n) => {
        let s: Samples;
        if (all || derived) {
          let a: Float64Array;
          if (derived && version)
            a = new Float64Array(
              (
                await get<{ iq: number[] }>(
                  resource + "/" + version.id + "/" + version.version,
                )
              ).iq,
            );
          else {
            const r = await binary(path + "/samples?name=" + n);
            if (!r.ok) throw Error("原始数据不可用");
            a = new Float64Array(await r.arrayBuffer());
          }
          const index = Array.from({ length: a.length / 2 }, (_, i) => i);
          s = {
            index,
            i: index.map((k) => a[2 * k]),
            q: index.map((k) => a[2 * k + 1]),
            hz: [],
            spectrum: [],
          };
        } else
          s = await get<Samples>(path + "/plots?name=" + n + "&limit=16384");
        const x = s.index.map((i) =>
          freq
            ? (q.fc + ((i - q.fft / 2) * fs) / q.fft) / 1000
            : (1000 * i) / fs + (derived?.origin_ms ?? 0),
        );
        const y = s.i.map((a, i) =>
          kind === "时延功率谱"
            ? a * a + s.q[i] ** 2
            : mode === "相位"
              ? Math.atan2(s.q[i], a)
              : mode === "实部"
                ? a
                : mode === "虚部"
                  ? s.q[i]
                  : Math.hypot(a, s.q[i]),
        );
        return { label: names[n], x, y };
      }),
    );
  const { data, error } = useQuery({
    queryKey: ["ci-chart", path, kind, mode, version?.manifest_sha256],
    queryFn: () => load(),
    enabled: kind !== "计算记录",
  });
  const opts = derived
    ? ["冲激响应", "时延功率谱"]
    : [
        "冲激响应",
        "时延功率谱",
        "频率响应",
        "训练拟合",
        ...q.validation.map((i) => i.pair),
        "计算记录",
      ];
  return (
    <>
      <div className="ci-choices">
        {opts.map((o) => (
          <button key={o} aria-pressed={o === kind} onClick={() => set(o)}>
            {q.validation.some((v) => v.pair === o) ? predictionName(o) : o}
          </button>
        ))}
      </div>
      {kind === "计算记录" ? (
        <pre>{JSON.stringify({ task, q }, null, 2)}</pre>
      ) : (
        <>
          <div className="ci-row">
            <small>
              {derived
                ? "派生网格 · 起点 −16 ms"
                : "评价频带 " + (q.band?.join("–") ?? "未知") + " Hz"}{" "}
              · {fs} Hz 网格
            </small>
            {kind !== "时延功率谱" && (
              <select
                value={mode}
                onChange={(e) => choose(e.target.value)}
                aria-label="结果分量"
              >
                {["幅度", "相位", "实部", "虚部"].map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            )}
          </div>
          {error?.message}
          {data?.length ? (
            <Graph
              key={kind + mode}
              title={
                (index >= 0 ? predictionName(kind) : kind) +
                (kind === "时延功率谱"
                  ? " · |h|²"
                  : " · " +
                    mode +
                    (mode === "相位"
                      ? " / rad"
                      : mode === "幅度" && (freq || response)
                        ? "（" + gainLabel + "）"
                        : ""))
              }
              axis={
                freq
                  ? "绝对频率 / kHz"
                  : response
                    ? "相对时延 / ms"
                    : "相对时间 / ms"
              }
              nonnegative={kind === "时延功率谱" || mode === "幅度"}
              identity={version ? version.id + "-v" + version.version : task.id}
              lines={data}
              raw={() => load(true)}
            />
          ) : (
            q.validation[index]?.reason
          )}
          <div className="ci-metrics">
            {(derived
              ? ([
                  ["转换频响", derived.band_db, derived.band_state],
                  [
                    "转换卷积",
                    derived.convolution_db,
                    derived.convolution_state,
                  ],
                ] as const)
              : ([
                  ["训练残差", q.training_db, q.training_state],
                  ["带内复频响", q.reference.band_db, q.reference.band_state],
                  [
                    "独立预测",
                    q.validation[Math.max(index, 0)]?.prediction_db,
                    q.validation[Math.max(index, 0)]?.prediction_state,
                  ],
                ] as const)
            ).map(([name, x, state]) => (
              <div key={name}>
                {name} NMSE<b>{db(x, state)}</b>
              </div>
            ))}
          </div>
          <small>
            {q.reference.reason}{" "}
            {!q.validation.length
              ? "未提供独立留出"
              : q.validation[Math.max(index, 0)]?.reason}{" "}
            · {task.name} · {task.id.slice(0, 10)}
          </small>
        </>
      )}
    </>
  );
}
function facts(rows: Record<string, string | number | undefined | null>) {
  return (
    <dl>
      {Object.entries(rows).map(([k, v]) => (
        <div key={k}>
          <dt>{k}</dt>
          <dd>{v ?? "未知"}</dd>
        </div>
      ))}
    </dl>
  );
}
function suggest(m: Detail["manifest"]): Config {
  const { tx, rx } = m.training;
  return {
    method: "ridge",
    alpha: 0.005,
    grid:
      tx.encoding === "wav_pcm"
        ? Math.ceil(
            (tx.known_frequency_interval_hz?.[1] ?? tx.sample_rate_hz) -
              (tx.known_frequency_interval_hz?.[0] ?? 0),
          ) * 2
        : tx.sample_rate_hz,
    taps: Math.max(
      1,
      Math.round((rx.sample_count * tx.sample_rate_hz) / rx.sample_rate_hz) -
        tx.sample_count +
        1,
    ),
    tx_start: 0,
    tx_stop: tx.sample_count,
    rx_start: 0,
    rx_stop: rx.sample_count,
  };
}
export function ChannelWorkspace() {
  const [params, change] = useSearchParams();
  const query = useQueryClient(),
    dialog = useRef<HTMLDialogElement>(null),
    abort = useRef<AbortController | null>(null);
  const [busy, lock] = useState(false),
    [message, notify] = useState(""),
    [error, fail] = useState(""),
    [filter, search] = useState(""),
    [type, filterBy] = useState(""),
    [hidden, hide] = useState(false);
  const [config, edit] = useState<Config>(),
    [name, rename] = useState(""),
    [label, title] = useState(""),
    [parent, derive] = useState<Asset>(),
    [candidate, check] = useState<Candidate>();
  const step = Math.max(0, tabs.indexOf(params.get("view") ?? ""));
  const list = useRead<Data[]>(source + "?limit=500");
  const catalog = useRead<Asset[]>(resource + "?limit=500");
  const id = params.get("data") ?? list.data?.[0]?.id;
  const detail = useRead<Detail>(id ? source + "/" + id + "/1" : "");
  const d = detail.data,
    m = d?.manifest;
  const history = useRead<Task[]>(
    id ? tasks + "?dataset_id=" + id + "&limit=500" : "",
    true,
  );
  const job = history.data?.find(
    (t) => t.id === (params.get("task") ?? history.data?.[0]?.id),
  );
  const out = useRead<Quality>(
    job?.status === "completed" ? tasks + "/" + job.id + "/result" : "",
  );
  const asset =
    step === 3
      ? catalog.data?.find((a) => a.manifest_sha256 === params.get("version"))
      : undefined;
  const refs = useRead<{
    runs: string[];
    drafts: { id: string; name: string }[];
    unverified: number;
  }>(
    asset
      ? resource + "/" + asset.id + "/" + asset.version + "/references"
      : "",
  );
  const cfg = config ?? job?.config ?? (m ? suggest(m) : undefined);
  const current = asset?.report ?? candidate?.report;
  const selected = job?.id;
  const refresh = () => query.invalidateQueries({ queryKey: ["ci"] });
  function go(i: number, data = id, task = job?.id, v?: Asset) {
    change({
      view: tabs[i],
      ...(data ? { data } : {}),
      ...(task ? { task } : {}),
      ...(v ? { version: v.manifest_sha256 } : {}),
    });
    notify("");
    fail("");
  }
  function pick(data: string, task?: string, v?: Asset) {
    edit(undefined);
    rename("");
    title("");
    check(undefined);
    derive(undefined);
    go(v ? 3 : task ? 1 : 0, data, task ?? "", v);
  }
  useEffect(() => {
    check(undefined);
    derive(undefined);
  }, [id, selected]);
  async function act(fn: () => Promise<void>) {
    lock(true);
    fail("");
    notify("");
    try {
      await fn();
      await refresh();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      lock(false);
      abort.current = null;
    }
  }
  function upload(input: Blob | string) {
    void act(async () => {
      const a = new AbortController();
      abort.current = a;
      notify("正在上传并校验…");
      const file =
        typeof input === "string"
          ? await (await binary(source + "/demo/" + input, a.signal)).blob()
          : input;
      let t = await get<Task>(
        source + "/imports",
        new Blob([file], { type: "application/zip" }),
        a.signal,
      );
      const url = source + "/imports/" + t.id;
      a.signal.onabort = () => {
        void get(url + "/cancel", {});
      };
      while (isActive(t)) {
        notify(t.stage);
        await new Promise((r) => setTimeout(r, 180));
        t = await get<Task>(url);
      }
      if (!t.result) throw Error(t.error ?? "导入未完成");
      dialog.current?.close();
      pick(t.result.dataset_id);
      search("");
      filterBy("");
      notify(t.result.reused ? "已复用相同数据集" : "完整性校验通过");
    });
  }
  function start(force = false) {
    void act(async () => {
      const t = await get<Task>(tasks, {
        dataset_id: id,
        config: cfg,
        name: label,
        force,
      });
      pick(id!, t.id);
      if (t.cached) notify("已复用相同输入与参数的任务");
    });
  }
  async function evaluate(p?: Asset) {
    const c = await get<Candidate>(resource + "/candidates", {
      job_id: selected,
      parent: p ? ref(p) : null,
    });
    derive(p);
    check(c);
    go(3);
  }
  function publish() {
    void act(async () => {
      const a = await get<Asset>(resource + "/publish", {
        job_id: selected,
        parent: parent ? ref(parent) : null,
        name: name || m?.name,
        report_sha256: candidate?.report_sha256,
        capability: candidate?.report.usage.capability,
      });
      pick(a.manifest.dataset.id, a.manifest.job_id, a);
      notify("资源已发布 · v" + a.version);
    });
  }
  const err =
    error ||
    [list, detail, history, out, catalog].find((q) => q.error)?.error?.message;
  const taskMessage =
    step === 1 && job
      ? job.status === "completed"
        ? "辨识已完成"
        : job.status === "cancelled"
          ? "辨识已取消"
          : job.status === "failed"
            ? "辨识失败"
            : job.stage
      : "";
  const feedback = (
    <>
      {err ? (
        <p role="alert">{err}</p>
      ) : (
        (message || taskMessage) && (
          <p role="status">
            {[message, taskMessage].filter(Boolean).join(" · ")}
          </p>
        )
      )}
    </>
  );
  return (
    <div className={"ci " + (hidden ? "compact" : "")}>
      <div className="ci-row ci-bar">
        <div>
          <button onClick={() => hide(!hidden)} aria-label="切换资源栏">
            ☰
          </button>
          <b> 信道辨识与重构</b>
        </div>
        <div className="ci-tabs">
          {tabs.map((v, i) => (
            <button key={v} aria-pressed={i === step} onClick={() => go(i)}>
              {v}
            </button>
          ))}
        </div>
        <button
          className="ci-main"
          disabled={busy}
          onClick={() => {
            fail("");
            notify("");
            dialog.current?.showModal();
          }}
        >
          ＋ 导入标准数据包
        </button>
      </div>
      {feedback}
      <div className="ci-grid">
        <aside>
          <h3>{step === 3 ? "信道资源" : "数据与任务"}</h3>
          <input
            type="search"
            placeholder={step === 3 ? "查找名称、版本" : "查找数据集"}
            value={filter}
            onChange={(e) => search(e.target.value)}
          />
          <select
            aria-label="筛选来源"
            value={type}
            onChange={(e) => filterBy(e.target.value)}
          >
            <option value="">全部来源</option>
            {[
              "bellhop_simulation",
              "measured_cir_replay",
              "public_raw_measurement",
              "synthetic_test_fixture",
            ].map((k) => (
              <option key={k} value={k}>
                {caption(k)}
              </option>
            ))}
          </select>
          {step === 3
            ? catalog.data
                ?.filter(
                  (a) =>
                    (a.manifest.name + " v" + a.version).includes(filter) &&
                    (!type || a.manifest.source_kind === type),
                )
                .map((a) => (
                  <button
                    className="ci-item"
                    key={a.manifest_sha256}
                    aria-pressed={asset === a}
                    disabled={busy}
                    onClick={() =>
                      pick(a.manifest.dataset.id, a.manifest.job_id, a)
                    }
                  >
                    {a.manifest.name} · v{a.version}
                    <small>
                      {caption(a.manifest.source_kind)} ·{" "}
                      {a.archived
                        ? "已归档"
                        : available(a)
                          ? "静态传播"
                          : "分析"}
                    </small>
                  </button>
                ))
            : list.data
                ?.filter(
                  (a) =>
                    a.name.includes(filter) && (!type || a.source === type),
                )
                .map((a) => (
                  <button
                    className="ci-item"
                    key={a.id}
                    disabled={busy}
                    aria-pressed={a.id === id}
                    onClick={() => pick(a.id)}
                  >
                    {a.name}
                    <small>
                      {caption(a.source)} · v{a.version}
                    </small>
                  </button>
                ))}
          {step !== 3 && (
            <>
              <h3>辨识记录</h3>
              {history.data?.map((t) => (
                <button
                  className="ci-item"
                  key={t.id}
                  disabled={busy}
                  aria-pressed={t.id === selected}
                  onClick={() => pick(t.dataset_id, t.id)}
                >
                  {t.name}
                  <small>
                    {t.config.method} · {status(t)} · {t.id.slice(0, 7)}
                  </small>
                </button>
              ))}
              {!history.data?.length && <small>尚未提交任务</small>}
            </>
          )}
        </aside>
        <section key={id + ":" + selected + ":" + step}>
          {!m || !d ? (
            <div className="ci-empty">
              <h2>从一组配对的收发波形开始</h2>
              <p>导入标准 ZIP，或选择下方示例。</p>
              {["bellhop", "green"].map((v) => (
                <button key={v} disabled={busy} onClick={() => upload(v)}>
                  {v === "bellhop" ? "BELLHOP 浅水仿真" : "Green 实测响应回放"}
                </button>
              ))}
            </div>
          ) : (
            <>
              <div className="ci-row">
                <h2>{asset?.manifest.name ?? d.name}</h2>
                <span className="ci-tag">
                  {caption(d.source)} ·{" "}
                  {m.training.tx.center_frequency_hz / 1000} kHz
                </span>
              </div>
              {step === 0 ? (
                <Raw d={d} />
              ) : (
                <>
                  {step === 2 && out.data && cfg && job && (
                    <div className="ci-checks">
                      <div>
                        <b>01　采样与频带</b>
                        <p>
                          收发 {m.training.tx.sample_rate_hz} /{" "}
                          {m.training.rx.sample_rate_hz} Hz → {job.config.grid}{" "}
                          Hz
                        </p>
                        有效频带 {out.data.band?.join("–") ?? "未知"} Hz
                      </div>
                      <div>
                        <b>02　时间与传播时延</b>
                        <p>
                          源首达{" "}
                          {m.training.time_reference.absolute_first_arrival_ns
                            ? +m.training.time_reference
                                .absolute_first_arrival_ns /
                                1e6 +
                              " ms"
                            : "未知"}{" "}
                          · 相关峰 {out.data.correlation_peak} 点
                        </p>
                        完整拖尾{" "}
                        {(
                          ((job.config.taps - 1) * 1000) /
                          job.config.grid
                        ).toFixed(3)}{" "}
                        ms
                      </div>
                      <div>
                        <b>03　幅度与相位</b>
                        <p>
                          {m.amplitude_reference.gain_reference === "normalized"
                            ? "归一化响应"
                            : m.amplitude_reference.gain_reference ===
                                "absolute_simulated_pressure_ratio"
                              ? "仿真绝对声压比"
                              : m.amplitude_reference.gain_reference}
                        </p>
                        {d.source === "bellhop_simulation"
                          ? "复增益包含载频相位"
                          : m.amplitude_reference.phase_reference}
                      </div>
                    </div>
                  )}
                  {step === 3 && current && (
                    <div className="ci-checks">
                      <div>
                        <b>
                          {asset ? "已发布 · v" + asset.version : "发布候选"}
                        </b>
                        <p>
                          {current.usage.capability === "static_propagation"
                            ? "静态传播 · 原生加载通过"
                            : "分析资源"}
                        </p>
                      </div>
                      <div>
                        抽头 {current.response.taps.tap_count} 点
                        <p>网格 {current.response.delay_grid_hz} Hz</p>
                      </div>
                      <div>
                        使用范围
                        <p>
                          {current.reasons.join(" · ") ||
                            "静态模型 · 最长 60 s"}
                        </p>
                      </div>
                    </div>
                  )}
                  {job && out.data ? (
                    <Plots
                      task={job}
                      q={out.data}
                      key={selected + ":" + asset?.version}
                      version={asset}
                      gain={m.amplitude_reference.gain_reference}
                    />
                  ) : (
                    <div className="ci-empty">
                      {job?.error || job?.stage || "请先选择或创建辨识任务"}
                    </div>
                  )}
                </>
              )}
            </>
          )}
        </section>
        <aside>
          {d && m && cfg && (
            <>
              {step === 0 ? (
                <>
                  <h3>数据集属性</h3>
                  <small>{m.notes}</small>
                  {facts({
                    发送采样率: m.training.tx.sample_rate_hz + " Hz",
                    接收采样率: m.training.rx.sample_rate_hz + " Hz",
                    "频带 / Hz":
                      m.training.tx.known_frequency_interval_hz?.join("–"),
                    表示: m.training.tx.encoding,
                    源记录: m.source_context.record_index,
                    快照: m.source_context.snapshot_index,
                    独立留出: m.validation_pairs.length + " 组",
                    参考响应: m.reference_cir ? "已提供" : "未提供",
                  })}
                  <button className="ci-main" onClick={() => go(1)}>
                    进入信道辨识
                  </button>
                  <details>
                    <summary>许可、来源与完整性</summary>
                    <pre>{JSON.stringify(m, null, 2)}</pre>
                  </details>
                </>
              ) : step === 1 ? (
                <>
                  <h3>辨识参数</h3>
                  <label>
                    任务名称
                    <input
                      value={label}
                      placeholder={m.name}
                      onChange={(e) => title(e.target.value)}
                    />
                  </label>
                  <label>
                    辨识方法
                    <select
                      value={cfg.method}
                      onChange={(e) => edit({ ...cfg, method: e.target.value })}
                    >
                      {Object.entries(methods).map(([k, v]) => (
                        <option key={k} value={k}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </label>
                  {(["grid", "taps", "alpha"] as const).map((k, i) =>
                    k === "alpha" && cfg.method !== "ridge" ? null : (
                      <label key={k}>
                        {
                          ["复基带采样率 / Hz", "响应长度 / 点", "正则系数 α"][
                            i
                          ]
                        }
                        <input
                          type="number"
                          step="any"
                          value={cfg[k]}
                          onChange={(e) =>
                            edit({ ...cfg, [k]: +e.target.value })
                          }
                        />
                      </label>
                    ),
                  )}
                  {cfg.method === "ridge" && (
                    <small>
                      λ = α × 训练信号能量
                      {out.data
                        ? " · 上次 λ " +
                          out.data.solver.regularization.toPrecision(5)
                        : ""}
                    </small>
                  )}
                  <details>
                    <summary>训练区间与同步</summary>
                    按声明起点对齐，区间不含终点。
                    {(
                      ["tx_start", "tx_stop", "rx_start", "rx_stop"] as const
                    ).map((k, i) => (
                      <label key={k}>
                        {["发送起点", "发送终点", "接收起点", "接收终点"][i]}
                        <input
                          type="number"
                          value={cfg[k]}
                          onChange={(e) =>
                            edit({ ...cfg, [k]: +e.target.value })
                          }
                        />
                      </label>
                    ))}
                  </details>
                  {job && (
                    <p>
                      {status(job)} ·{" "}
                      {((job.updated ?? job.started) - job.started).toFixed(2)}{" "}
                      s
                    </p>
                  )}
                  {config && job && (
                    <small>参数修改只用于新任务，当前图仍对应原记录。</small>
                  )}
                  {isActive(job) ? (
                    <button
                      onClick={() =>
                        act(() => get(tasks + "/" + selected + "/cancel", {}))
                      }
                    >
                      取消辨识
                    </button>
                  ) : (
                    <>
                      <button
                        className="ci-main"
                        disabled={busy}
                        onClick={() => start()}
                      >
                        开始辨识
                      </button>
                      {job && (
                        <button disabled={busy} onClick={() => start(true)}>
                          重新计算
                        </button>
                      )}
                    </>
                  )}
                  {out.data && (
                    <button onClick={() => go(2)}>进入一致性评价</button>
                  )}
                </>
              ) : step === 2 ? (
                <>
                  <h3>质量与用途</h3>
                  <p>{m.training.time_reference.basis_note}</p>
                  <p>{m.amplitude_reference.noise_convention}</p>
                  {out.data ? (
                    <>
                      {facts({
                        参考抽头误差: db(
                          out.data.reference.tap_db,
                          out.data.reference.tap_state,
                        ),
                        带内误差: db(
                          out.data.reference.band_db,
                          out.data.reference.band_state,
                        ),
                        ...Object.fromEntries(
                          out.data.validation.map((v) => [
                            predictionName(v.pair),
                            db(v.prediction_db, v.prediction_state),
                          ]),
                        ),
                      })}
                      <button
                        className="ci-main"
                        disabled={busy}
                        onClick={() => act(() => evaluate())}
                      >
                        校验发布资格
                      </button>
                    </>
                  ) : (
                    <button onClick={() => go(1)}>选择辨识任务</button>
                  )}
                </>
              ) : (
                <>
                  <h3>{asset ? "版本详情" : "发布设置"}</h3>
                  {asset ? (
                    <>
                      {facts({
                        版本: asset.version,
                        来源任务: asset.manifest.job_id.slice(0, 10),
                        资格: asset.archived
                          ? "已归档"
                          : available(asset)
                            ? "静态传播"
                            : "仅分析",
                      })}
                      {refs.data ? (
                        <details>
                          <summary>
                            使用记录 · {refs.data.drafts.length} 份草稿 /{" "}
                            {refs.data.runs.length} 次运行
                          </summary>
                          {refs.data.unverified > 0 && (
                            <p>另有 {refs.data.unverified} 条记录无法核实</p>
                          )}
                          {refs.data.drafts.map((d) => (
                            <p key={d.id}>{d.name}</p>
                          ))}
                          {refs.data.runs.map((r) => (
                            <p key={r}>{r}</p>
                          ))}
                          <p>归档后停止新绑定，已有记录仍可按原配置重跑。</p>
                        </details>
                      ) : refs.error ? (
                        <small>无法核对使用记录</small>
                      ) : null}
                      {available(asset) && (
                        <Link
                          className="ci-main"
                          to={
                            "/workspace/experiment?channel=" +
                            asset.id +
                            "&version=" +
                            asset.version
                          }
                        >
                          在实验中使用 →
                        </Link>
                      )}
                      {!asset.archived &&
                        asset.report.response.delay_grid_hz === 9000 && (
                          <button
                            disabled={busy}
                            onClick={() => act(() => evaluate(asset))}
                          >
                            创建 8 kHz 派生版本
                          </button>
                        )}
                      <button onClick={() => go(1)}>查看来源任务</button>
                      <details>
                        <summary>资产版本与归档</summary>
                        <pre>{JSON.stringify(asset, null, 2)}</pre>
                        {!asset.archived && (
                          <button
                            disabled={busy}
                            onClick={() =>
                              act(async () => {
                                await get(
                                  resource +
                                    "/" +
                                    asset.id +
                                    "/" +
                                    asset.version +
                                    "/archive",
                                  {},
                                );
                                notify("已归档，保留冻结结果");
                              })
                            }
                          >
                            归档并停止新选用
                          </button>
                        )}
                      </details>
                    </>
                  ) : candidate ? (
                    <>
                      <label>
                        资源名称
                        <input
                          value={name}
                          placeholder={d.name}
                          onChange={(e) => rename(e.target.value)}
                        />
                      </label>
                      <p>
                        {parent
                          ? "保存派生版本，保留完整原响应。"
                          : "同源同名将创建新版本。"}
                      </p>
                      <button
                        disabled={busy}
                        className="ci-main"
                        onClick={publish}
                      >
                        发布信道资源
                      </button>
                      <details>
                        <summary>校验证据</summary>
                        <pre>{JSON.stringify(candidate, null, 2)}</pre>
                      </details>
                    </>
                  ) : (
                    <>
                      <p>选择已发布版本，或从辨识任务创建候选。</p>
                      <button onClick={() => go(2)}>一致性与评价</button>
                    </>
                  )}
                </>
              )}
            </>
          )}
        </aside>
      </div>
      <dialog
        ref={dialog}
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
      >
        <h2>导入标准数据包</h2>
        <p>单声道 PCM WAV 或复基带 IQ · ZIP ≤ 128 MiB</p>
        <a href={apiClient.url(source + "/schema")} download>
          下载数据契约 v1
        </a>
        　
        <a href={apiClient.url(source + "/demo/bellhop")} download>
          下载 BELLHOP 样例
        </a>
        <input
          aria-label="标准 ZIP"
          type="file"
          accept=".zip"
          disabled={busy}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) upload(f);
            e.target.value = "";
          }}
        />
        <div className="ci-row">
          <button disabled={busy} onClick={() => upload("bellhop")}>
            导入 BELLHOP 示例
          </button>
          <button disabled={busy} onClick={() => upload("green")}>
            导入 Green 示例
          </button>
        </div>
        {feedback}
        <p>SODAC 需取得原始收发 WAV 并核对配对记录后导入。</p>
        {busy ? (
          <button onClick={() => abort.current?.abort()}>取消导入</button>
        ) : (
          <button onClick={() => dialog.current?.close()}>关闭</button>
        )}
      </dialog>
    </div>
  );
}
