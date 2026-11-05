import { useState } from "react";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { queries } from "../api/queries";
import { apiClient } from "../api/client";
import { ErrorState, LoadingState, PageHeader } from "../components/common";
import { RunActions } from "../components/RunActions";
import { runFailureExplanation } from "../components/RunFailure";
import "./runLibrary.css";
import { productLabel } from "../productLanguage";
const Status = ({ value }: { value: string }) => <span className={`status status-${value.toLowerCase()}`}>{productLabel(value)}</span>;

export function RunCatalogPage() {
  const client = useQueryClient();
  const query = useQuery({ ...queries.runs(), refetchInterval: 1000 });
  const environments = useQuery(queries.environmentSummaries());
  const metadata = useQueries({ queries: (query.data ?? []).map(run => queries.runActions(run.run_id)) });
  const [search, setSearch] = useState("");
  const [lifecycle, setLifecycle] = useState("All");
  const [page, setPage] = useState(0);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [selected, setSelected] = useState<string[]>([]);
  const [deleting, setDeleting] = useState<string[] | null>(null);
  const [notice, setNotice] = useState('');
  const deletion = useMutation({ mutationFn: (ids: string[]) => apiClient.deleteRuns(ids),
    onSuccess: async value => { setSelected([]); setDeleting(null); setNotice(`已删除 ${value.deleted_run_ids.length} 条运行记录及其结果。`); await client.invalidateQueries(); } });
  const archive = useMutation({ mutationFn: (id: string) => apiClient.retryRunArchive(id), onSuccess: async () => { await client.invalidateQueries(); } });
  if (query.isPending) return <LoadingState />;
  if (query.error) return <ErrorState error={query.error} />;
  const items = query.data.map((run, index) => ({ run, details: metadata[index].data }));
  const groups = new Map<string, typeof items>();
  for (const item of [...items].reverse()) {
    const key = item.details?.edit.experiment_draft_id ?? item.run.experiment_id;
    const content = [item.details?.experiment_name, item.details?.scenario_name, item.run.run_id,
      item.run.experiment_id, item.run.scenario_id, item.run.environment_asset_id].join(" ");
    if (search && !content.toLowerCase().includes(search.toLowerCase())) continue;
    if (lifecycle !== "All" && item.run.lifecycle !== lifecycle) continue;
    groups.set(key, [...(groups.get(key) ?? []), item]);
  }
  const pageSize = 6;
  const pageCount = Math.max(1, Math.ceil(groups.size / pageSize));
  const currentPage = Math.min(page, pageCount - 1);
  const visibleGroups = [...groups.entries()].slice(currentPage * pageSize, (currentPage + 1) * pageSize);
  const completed = query.data.filter(run => run.lifecycle === 'Completed' || run.lifecycle === 'Failed');
  const selectable = [...groups.values()].flat().filter(({run}) => completed.some(r => r.run_id === run.run_id)).map(({run}) => run.run_id);
  const select = (id: string, checked: boolean) => setSelected(previous => checked ? [...new Set([...previous, id])] : previous.filter(v => v !== id));
  const environmentName = (id: string) => {
    const info = environments.data?.[id] as { name?: string } | undefined;
    return info?.name || (id.startsWith('uwa-') ? '实录信道' : id === 'reference-shallow-water-v1' ? '南海浅水参考环境' : '声学环境');
  };
  return <div className="run-library"><PageHeader title="运行与结果" detail="结果与回放自动保存，重启后仍可查看。可按实验查找或清理历史记录。" />
    <Link to="/run-groups">查看对照实验 →</Link>
    <div className="run-library-toolbar"><label>查找实验或运行<input type="search" value={search} onChange={e => { setSearch(e.target.value); setPage(0); }} placeholder="实验、场景、环境或运行编号" /></label><label>运行状态<select value={lifecycle} onChange={event => { setLifecycle(event.target.value); setPage(0); }}><option value="All">全部状态</option><option value="Running">运行中</option><option value="Completed">已完成</option><option value="Failed">运行失败</option><option value="Created">已创建</option></select></label><span className="run-library-count">{groups.size} 个实验 · {[...groups.values()].reduce((count, records) => count + records.length, 0)} 次运行</span><Link to="/workspace/experiment">新建实验</Link></div>
    {!groups.size && <p>尚无匹配的运行记录。实验草稿可从首页“我的实验”继续编辑。</p>}
    <div className="run-library-cleanup"><label><input type="checkbox" aria-label="全选筛选结果" checked={selectable.length > 0 && selectable.every(id => selected.includes(id))} disabled={!selectable.length} onChange={e => setSelected(e.target.checked ? selectable : [])} />全选筛选结果</label><span>已选 {selected.length} 条</span><button disabled={!selected.length || deletion.isPending} onClick={() => setDeleting(selected)}>删除所选</button><button disabled={!completed.length || deletion.isPending} onClick={() => setDeleting(completed.map(r => r.run_id))}>清除全部已结束记录</button></div>
    {notice && <p role="status">{notice}</p>}{deletion.error && <ErrorState error={deletion.error} />}{archive.error && <ErrorState error={archive.error} />}
    {deleting && <div className="run-delete-confirm" role="dialog" aria-modal="true" aria-label="确认删除运行记录"><h2>删除 {deleting.length} 条运行记录？</h2><p>将永久删除结果和事件回放。同组对照或文件实验的其他成员也会一并删除。实验配置、环境和轨迹保留。</p><button disabled={deletion.isPending} onClick={() => { setDeleting(null); deletion.reset(); }}>取消</button><button disabled={deletion.isPending} onClick={() => deletion.mutate(deleting)}>{deletion.isPending ? '正在删除…' : '确认删除'}</button></div>}
    {visibleGroups.map(([key, records], index) => {
      const latest = records[0];
      const name = latest.details?.experiment_name ?? '实验记录';
      const open = expanded[key] ?? index === 0;
      return <section key={key} className="experiment-run-group">
      <header><button type="button" className="run-group-toggle" aria-label={`${open ? "收起" : "展开"} ${name}`} aria-expanded={open} onClick={() => setExpanded(previous => ({ ...previous, [key]: !open }))}><span aria-hidden="true">{open ? "▾" : "▸"}</span></button><div className="run-group-title"><h2>{name}</h2><small>最近场景：{latest.details?.scenario_name ?? '场景信息未保留'}</small></div><span>{records.length} 次运行</span><Status value={latest.run.lifecycle} /><Link to={`/runs/${latest.run.run_id}`}>打开最近运行 →</Link></header>
      {open && <div className="run-record-table"><table><thead><tr><th>选择</th><th>运行时间</th><th>状态</th><th>场景与环境</th><th>操作</th></tr></thead><tbody>{records.map(({ run, details }, index) => <tr key={run.run_id}>
        <td><input type="checkbox" aria-label={`选择${name}第${records.length - index}次运行`} checked={selected.includes(run.run_id)} disabled={!completed.some(r => r.run_id === run.run_id)} onChange={e => select(run.run_id, e.target.checked)} /></td>
        <td><Link to={`/runs/${run.run_id}`}>{run.created_at ? new Date(run.created_at).toLocaleString('zh-CN') : '历史运行'}</Link><small>第 {records.length - index} 次运行</small></td>
        <td><Status value={run.lifecycle} />{run.failure && <span className="run-library-failure" title={run.failure.message}>{runFailureExplanation(run.failure)}</span>}{run.history_error && <p role="alert">{run.history_error}<button onClick={() => archive.mutate(run.run_id)} disabled={archive.isPending}>重试保存</button></p>}</td>
        <td><span>{details?.scenario_name ?? '场景信息未保留'}</span><small>{environmentName(run.environment_asset_id)}</small></td>
        <td><div className="run-record-links"><Link to={`/runs/${run.run_id}`}>查看运行</Link>{run.result_available && <Link to={`/results/${run.run_id}`}>查看结果</Link>}<button disabled={!completed.some(r => r.run_id === run.run_id) || deletion.isPending} onClick={() => setDeleting([run.run_id])}>删除</button></div><details className="run-record-actions"><summary>重新运行 / 修改</summary><RunActions runId={run.run_id} compact lifecycle={run.lifecycle} /></details></td>
      </tr>)}</tbody></table></div>}
    </section>; })}
    {groups.size > 0 && <nav className="run-library-pagination" aria-label="运行目录分页"><span>第 {currentPage + 1} / {pageCount} 页 · 每页至多 {pageSize} 个实验</span><button type="button" disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>上一页</button><button type="button" disabled={currentPage + 1 >= pageCount} onClick={() => setPage(currentPage + 1)}>下一页</button></nav>}
  </div>;
}
