import { useEffect, useRef, useState } from "react";
import { ExperimentAuthoringPage } from "./authoring";
import { RecordedWorkbench } from "./recordedProxy";
import { ExperimentEditorContext, type ResourceKind } from "./experimentEditorContext";
import "./unifiedExperimentEditor.css";

/** Two constrained resource adapters retain separate editing buffers.
 * Switching never retypes or overwrites a persisted experiment/scene.
 */
export function UnifiedExperimentEditor({ initialKind, draftId, scenarioId }: {
  initialKind: ResourceKind; draftId: string | null; scenarioId: string | null;
}) {
  const [kind, setKind] = useState(initialKind);
  const [visited, setVisited] = useState<ResourceKind[]>([initialKind]);
  const [states, setStates] = useState<Partial<Record<ResourceKind, { dirty: boolean; busy: boolean }>>>({});
  const busy = Object.values(states).some(s => s.busy);
  const dirty = Object.values(states).some(s => s.dirty);
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  const saves = useRef<Partial<Record<ResourceKind, () => Promise<unknown>>>>({});
  const switchKind = (next: ResourceKind) => {
    setVisited(v => v.includes(next) ? v : [...v, next]);
    setKind(next);
  };
  return <div className="resource-experiment-shell">
    <nav className="experiment-family-tabs" aria-label="实验类型">
      {(["Bellhop", "Recorded"] as const).map(family => <button key={family}
        type="button" aria-label={family === "Bellhop" ? "几何声场网络" : "实录信道通信"}
        aria-pressed={kind === family} disabled={busy}
        onClick={() => switchKind(family)}>
        <strong>{family === "Bellhop" ? "几何声场网络" : "实录信道通信"}</strong>
        <span>{family === "Bellhop" ? "位置驱动 · Bellhop" : "实测 CIR · 逻辑链路"}</span>
      </button>)}
    </nav>
    {visited.map(source => <div key={source} hidden={source !== kind}>
      <ExperimentEditorContext.Provider value={{ draftId: source === initialKind ? draftId : null,
        scenarioId: source === initialKind ? scenarioId : null, selection: null,
        registerSave: save => { saves.current[source] = save; },
        reportResource: () => {},
        reportState: (dirty, busy) => setStates(v => v[source]?.dirty === dirty && v[source]?.busy === busy ? v : { ...v, [source]: { dirty, busy } }) }}>
        {source === "Bellhop" ? <ExperimentAuthoringPage /> : <RecordedWorkbench />}
      </ExperimentEditorContext.Provider>
    </div>)}
  </div>;
}
