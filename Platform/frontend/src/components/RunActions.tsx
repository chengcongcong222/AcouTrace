import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiClient } from "../api/client";
import { queries } from "../api/queries";
import { formatNanoseconds } from "../domain/format";
import { ErrorState } from "./common";
import "../features/runLibrary.css";

export function RunActions({ runId, compact = false, lifecycle }: { runId: string; compact?: boolean; lifecycle?: string }) {
  const action = useQuery(queries.runActions(runId));
  const navigate = useNavigate(), client = useQueryClient();
  useEffect(() => { if (lifecycle === "Completed" || lifecycle === "Failed") void client.invalidateQueries({ queryKey: queries.runActions(runId).queryKey }); }, [client, runId, lifecycle]);
  const repeat = useMutation({ mutationFn: () => apiClient.repeatRun(runId), onSuccess: async created => {
    await client.invalidateQueries({ queryKey: ["runs"] }); navigate(`/runs/${created.run_id}?presentation=live`);
  } });
  if (!action.data) return <small className="run-action-unavailable">{action.isPending ? "正在核对原实验…" : "当前服务未提供原配置操作，未跳转到空白实验。"}</small>;
  const { edit, rerun, timing } = action.data;
  return <div className={`run-actions ${compact ? "compact" : ""}`}>
    <div className="run-action-buttons">{edit.available && edit.experiment_draft_id ? <Link title="打开原实验的当前草稿；可能已包含本次运行之后的修改" to={`/workspace/experiment?draft=${encodeURIComponent(edit.experiment_draft_id)}`}>修改本实验</Link> : <span title={edit.reason ?? undefined}>原草稿不可编辑</span>}
      <button disabled={!rerun.available || repeat.isPending} title={rerun.reason ?? "按本次实验配置重新运行，并保留当前结果"} onClick={() => repeat.mutate()}>{repeat.isPending ? "正在创建新运行…" : "按原配置重新运行"}</button></div>
    {!compact && <><p className="run-action-meaning">修改实验可继续编辑；重新运行沿用本次配置。
      {edit.reason && <span className="run-edit-reason"> {edit.reason}</span>}</p>
      {timing && !timing.slot_contains_airtime_and_guard && <p className="run-timing-warning">本次配置的时隙为 {formatNanoseconds(timing.configured_slot_duration_ns).split(" (")[0]}，仅数据发送与保护时间就至少需要 {formatNanoseconds(timing.minimum_slot_duration_ns).split(" (")[0]}。请先修改时隙；直接重跑同一配置仍会失败。</p>}</>}
    {repeat.error && <ErrorState error={repeat.error} />}
  </div>;
}
