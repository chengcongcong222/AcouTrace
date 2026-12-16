import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "../api/client";
import type { StaticBinding, StaticChannel } from "../api/types";
import "./StaticLink.css";

const key = ["static-channels"];
const title = (id: string) => id === "ci-5m-60m-reference" ? "BELLHOP 参考响应" :
  id === "ci-5m-60m-estimate" ? "训练波形反演响应" : "未知信道";

export function StaticLinkSummary({ value }: { value: StaticBinding }) {
  return <div className="static-link-summary">
    <strong>N{value.sender} → N{value.receiver}</strong>
    <span>{title(value.asset_id)} · v{value.version}</span>
    <span>附加损耗 {value.extra_loss_db} dB</span>
    <span>其余方向沿用几何声场</span>
  </div>;
}

export function StaticLink({ value, onChange, issue }: {
  value: StaticBinding | null; onChange: (next: StaticBinding | null) => void; issue: string;
}) {
  const client = useQueryClient();
  const [open, setOpen] = useState(!!value);
  const [pending, setPending] = useState("");
  const resources = useQuery({ queryKey: key, queryFn: () => apiClient.staticChannels(), enabled: open, retry: false });
  const publish = useMutation({
    mutationFn: (item: StaticChannel) => apiClient.publishStaticChannel(item),
    onSuccess: data => client.setQueryData(key, data),
  });
  const list = resources.data ?? [];
  const id = pending || value?.asset_id || list[0]?.asset_id;
  const selected = list.find(item => item.asset_id === id);
  return <details className="parameter-detail static-link" open={open} onToggle={e => setOpen(e.currentTarget.open)}>
    <summary>指定链路信道 · {value ? "N1 → N0 已绑定" : "沿用几何声场"}</summary>
    {value && <><StaticLinkSummary value={value} />
      <button type="button" onClick={() => onChange(null)}>解除绑定</button></>}
    <small>仅限配套 5 m 浅水声场。N1 固定在 (60, 0, −2) m，N0 固定在 (0, 0, −2) m。</small>
    {resources.isLoading ? <p>正在读取信道…</p> : resources.isError || !list.length ?
      <p role="alert">当前服务未提供静态信道资源。</p> : <>
      <label>信道资源与版本<select value={id} onChange={e => setPending(e.target.value)}>
        {list.map(item => <option key={item.asset_id} value={item.asset_id}>{title(item.asset_id)} · v{item.version}</option>)}
      </select></label>
      {selected?.state === "Invalid" || !selected ? <p role="alert">资源不可用，请核对已发布的版本。</p> : <>
        <small>{selected.solver === "platform_path_grid_v1" ? "由 BELLHOP 多径到达记录生成" : "由仿真收发波形经正则化 QR 反演"} · 拖尾 {selected.tail_ms} ms</small>
        <small>25 kHz 中心频率 · 4 kHz 带宽 · 8 kHz 采样 · 有效 60 s</small>
        {selected.state === "Available" ?
          <button type="button" disabled={publish.isPending} onClick={() => publish.mutate(selected)}>发布所选版本</button> :
          value?.asset_id === id ? <label>附加传播损耗（dB）
            <input type="number" min="0" max="60" step="any" value={value.extra_loss_db}
              onChange={e => onChange({ ...value, extra_loss_db: Number(e.target.value) })} />
            <small>0 保留原增益。增加损耗仅用于模拟该链路的衰落。</small></label> :
          <button type="button" onClick={() => onChange({ asset_id: selected.asset_id, version: selected.version,
            sender: 1, receiver: 0, extra_loss_db: value?.extra_loss_db ?? 0 })}>绑定到 N1 → N0</button>}
      </>}
      {publish.isError && <p role="alert">发布失败，请检查来源和版本。</p>}
    </>}
    {issue && <p role="alert">{issue}</p>}
  </details>;
}
