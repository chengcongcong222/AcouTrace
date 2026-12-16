import { useState, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import {
  available,
  caption,
  get,
  ref,
  resource,
  type Asset,
  type Ref,
} from "../../api/identified";
import type { ScenarioDraft } from "../../domain/workspace";
type Binding = {
  schema: string;
  asset: Ref;
  sender_node_id: string;
  receiver_node_id: string;
  extra_loss_db: number | null;
  policy: string;
};
type Report = {
  fingerprint: string;
  can_run_after_ack: boolean;
  can_run_without_ack: boolean;
  issues: {
    severity: string;
    reason: string;
    field: string;
    suggestion: string;
    actual: unknown;
    expected: unknown;
  }[];
};
type Ack = { purpose: string; accepted_codes: string[]; fingerprint: string };
export type Frozen = {
  manifest: Asset["manifest"] & { response: Asset["report"]["response"] };
  binding: Binding;
  ack: Ack | null;
  geometry: number[][];
  slot_budget_ns: number;
  preflight: Report;
};
export function IdentifiedSummary({ v }: { v: Frozen }) {
  const b = v.binding,
    r = v.manifest.response;
  return (
    <div className="identified-summary">
      <div className="static-link-summary">
        <strong>
          指定链路信道　N{b.sender_node_id} → N{b.receiver_node_id}
        </strong>
        <span>
          {v.manifest.name} · v{b.asset.version} ·{" "}
          {caption(v.manifest.source_kind)}
        </span>
        <span>
          {b.policy === "native_geometry" ? "严格同工况" : "受控静态回放"} ·
          附加损耗 {b.extra_loss_db} dB
        </span>
        <span>
          首达 {Number(r.absolute_first_arrival_ns) / 1e6} ms · 拖尾{" "}
          {Number(r.full_tail_ns) / 1e6} ms
        </span>
      </div>
      {v.ack && <p>几何差异已确认 · {v.ack.purpose}</p>}
      <details>
        <summary>传播参考面、运行版本与绑定依据</summary>传播面 · 仿真声压比 ·
        包含载频相位 · 其余方向沿用基础声场
        <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
          {JSON.stringify(v, null, 2)}
        </pre>
      </details>
    </div>
  );
}
export function useOverlay() {
  const [params] = useSearchParams();
  const requested = params.get("channel");
  const catalog = useQuery({
    queryKey: ["ci", resource + "?limit=500"],
    queryFn: () => get<Asset[]>(resource + "?limit=500"),
    retry: false,
  });
  const [link, setLink] = useState<Binding | null>(null);
  const [last, mark] = useState<{ key: string; report: Report }>();
  const [purpose, note] = useState("");
  const [accepted, accept] = useState(false);
  const [done, init] = useState(false);
  const [checking, spin] = useState(false),
    [error, fail] = useState("");
  function change(next: Binding | null) {
    setLink(next);
    mark(undefined);
    accept(false);
    fail("");
    note("");
    init(true);
  }
  function select(a: Asset) {
    change({
      schema: "acoutrace.channel_binding/v1",
      asset: ref(a),
      sender_node_id: "",
      receiver_node_id: "",
      extra_loss_db: 0,
      policy: "native_geometry",
    });
  }
  useEffect(() => {
    if (requested && !done && !params.get("draft") && catalog.data) {
      const a = catalog.data.find(
        (item) =>
          item.id === requested &&
          String(item.version) === params.get("version"),
      );
      if (a && available(a)) select(a);
      else {
        init(true);
        fail("请求的资源版本已停止选用或不可用");
      }
    }
  }, [requested, catalog.data, done]);
  function prepare(
    scene: Record<string, unknown>,
    payload: Record<string, unknown>,
    paired: boolean,
  ) {
    for (const k of ["channel_binding", "channel_preflight", "channel_ack"])
      delete payload[k];
    if (link) payload.channel_binding = link;
    const key = JSON.stringify({ scene, experiment: payload, paired });
    const report = last?.key === key ? last.report : undefined;
    if (link && report) {
      payload.channel_preflight = report.fingerprint;
      if (!report.can_run_without_ack && accepted && purpose.trim())
        payload.channel_ack = {
          purpose: purpose.trim(),
          accepted_codes: ["GEOMETRY_REPLAY"],
          fingerprint: report.fingerprint,
        };
    }
    const ready =
      !link ||
      !!(
        report?.can_run_after_ack &&
        (report.can_run_without_ack || payload.channel_ack)
      );
    const options = catalog.data ?? [];
    const chosen = options.find(
      (a) => a.manifest_sha256 === link?.asset.manifest_sha256,
    );
    const rows = scene.nodes as ScenarioDraft["nodes"];
    async function check() {
      spin(true);
      mark(undefined);
      accept(false);
      fail("");
      try {
        const r = await get<Report>(
          "/channel-bindings/preflight",
          JSON.parse(key),
        );
        mark({ key, report: r });
      } catch (e) {
        fail(String(e));
      } finally {
        spin(false);
      }
    }
    const geom = chosen?.manifest.source_context.geometry;
    const end = (tx: boolean) =>
      rows.find(
        (n) =>
          n.node_id === (tx ? link?.sender_node_id : link?.receiver_node_id),
      )?.initial_position;
    const a = end(true),
      b = end(false);
    const detail = (
      <details className="ci-binding" open={!!link || !!requested}>
        <summary>
          指定链路信道{link ? " · " + (ready ? "已核对" : "待核对") : ""}
        </summary>
        <div>
          <Link to="/workspace/channel-identification">辨识与重构资源库 ↗</Link>
          {catalog.error && <small>新信道资源暂不可用</small>}
          <label>
            已发布信道与版本
            <select
              value={link?.asset.manifest_sha256 ?? ""}
              onChange={(e) => {
                const a = options.find(
                  (v) => v.manifest_sha256 === e.target.value,
                );
                if (a) select(a);
                else change(null);
              }}
            >
              <option value="">基础几何声场</option>
              {link && !chosen && (
                <option value={link.asset.manifest_sha256}>
                  原版本暂不可用
                </option>
              )}
              {options.map((a) => (
                <option
                  key={a.manifest_sha256}
                  value={a.manifest_sha256}
                  disabled={!available(a)}
                >
                  {a.manifest.name} · v{a.version}
                  {a.archived ? "（已归档）" : available(a) ? "" : "（仅分析）"}
                </option>
              ))}
            </select>
          </label>
          {link && (
            <>
              <div className="ci-ends">
                {(["sender_node_id", "receiver_node_id"] as const).map(
                  (k, i) => (
                    <label key={k}>
                      {i ? "接收节点" : "发送节点"}
                      <select
                        aria-label={i ? "覆盖接收节点" : "覆盖发送节点"}
                        value={link[k]}
                        onChange={(e) =>
                          change({ ...link, [k]: e.target.value })
                        }
                      >
                        <option value="">请选择</option>
                        {rows.map((n) => (
                          <option
                            key={n.node_id}
                            value={n.node_id}
                            disabled={!(i ? n.can_receive : n.can_transmit)}
                          >
                            N{n.node_id}
                          </option>
                        ))}
                      </select>
                    </label>
                  ),
                )}
              </div>
              <p>
                源距离{" "}
                {geom
                  ? Math.hypot(
                      ...geom.tx_xyz_m.map((v, i) => v - geom.rx_xyz_m[i]),
                    ) + " m"
                  : "未知"}{" "}
                · 当前{" "}
                {a && b
                  ? Math.hypot(
                      a.x_meters - b.x_meters,
                      a.y_meters - b.y_meters,
                      a.z_meters - b.z_meters,
                    ).toFixed(2) + " m"
                  : "待选择"}
              </p>
              <label>
                使用策略
                <select
                  value={link.policy}
                  onChange={(e) => change({ ...link, policy: e.target.value })}
                >
                  <option value="native_geometry">严格同工况</option>
                  <option value="counterfactual_static">受控静态回放</option>
                </select>
              </label>
              <label>
                附加传播损耗 / dB
                <input
                  type="number"
                  min="0"
                  max="60"
                  step="any"
                  value={link.extra_loss_db ?? ""}
                  onChange={(e) =>
                    change({
                      ...link,
                      extra_loss_db:
                        e.target.value === "" ? null : +e.target.value,
                    })
                  }
                />
              </label>
              <div className="ci-ends">
                <button disabled={checking} onClick={() => void check()}>
                  {checking ? "核对中…" : "检查相容性"}
                </button>
                <button onClick={() => change(null)}>解除绑定</button>
              </div>
              {!report && (
                <small>请在启动前核对当前设置。仅覆盖所选方向。</small>
              )}
              {report?.issues.map((i, j) => (
                <div className={"ci-issue " + i.severity} key={j}>
                  <strong>
                    {i.severity === "BLOCK"
                      ? "禁止运行"
                      : i.severity === "WARN"
                        ? "需确认"
                        : "相容"}
                  </strong>{" "}
                  · {i.reason}
                  <br />
                  {i.suggestion}
                  <details>
                    <summary>具体条件</summary>
                    {i.field}　当前 {JSON.stringify(i.actual)}　要求{" "}
                    {JSON.stringify(i.expected)}
                  </details>
                </div>
              ))}
              {report?.can_run_after_ack && !report.can_run_without_ack && (
                <>
                  <label>
                    试验目的
                    <textarea
                      maxLength={240}
                      value={purpose}
                      onChange={(e) => note(e.target.value)}
                    />
                  </label>
                  <label className="ci-confirm">
                    <input
                      type="checkbox"
                      checked={accepted}
                      onChange={(e) => accept(e.target.checked)}
                    />
                    我确认按原时延与增益回放，当前几何只用于对照。
                  </label>
                </>
              )}
            </>
          )}
          {error && <p role="alert">{error}</p>}
        </div>
      </details>
    );
    return { ready, detail };
  }
  return { link, change, prepare };
}
