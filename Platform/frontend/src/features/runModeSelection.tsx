import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { apiClient } from "../api/client";
import type { RunGroupDto } from "../api/types";

/** Only relate runs through their frozen group, never by name or scene. */
export function useRunPair(runId: string) {
  const [params] = useSearchParams();
  const explicit = params.get("group");
  const groups = useQuery({ queryKey: ["run-groups"], queryFn: apiClient.listRunGroups,
    enabled: !explicit, retry: false, staleTime: 30000 });
  const id = explicit ?? groups.data?.find(g => g.members.some(m => m.run_id === runId))?.group_id;
  const group = useQuery({ queryKey: ["run-group", id], queryFn: () => apiClient.getRunGroup(id!),
    enabled: !!id, retry: false,
    refetchInterval: q => q.state.data?.members.some(m => m.state === "Queued" || m.state === "Running") ? 1000 : false });
  const value = group.data;
  return value?.members.some(m => m.run_id === runId) && value.members.length === 2
    && value.members.some(m => m.member === "A") && value.members.some(m => m.member === "B") ? value : undefined;
}

export function RunModeSelect({ group, runId, onChange, resultsOnly = false }: {
  group: RunGroupDto; runId: string; onChange: (runId: string) => void; resultsOnly?: boolean;
}) {
  const states: Record<string, string> = { Queued: "排队中", Running: "运行中", Completed: "完成", Failed: "失败", Cancelled: "已取消", Interrupted: "已中断" };
  return <select className="run-mode-select" aria-label={resultsOnly ? "结果模式" : "查看运行模式"} value={runId} onChange={e => onChange(e.target.value)}>
    {group.members.map(m => <option key={m.run_id} value={m.run_id} disabled={resultsOnly && !m.result}>
      模式 {m.member} · {m.member === "A" ? "快速仿真" : "波形仿真"} · {states[m.state] ?? m.state}
    </option>)}
  </select>;
}
