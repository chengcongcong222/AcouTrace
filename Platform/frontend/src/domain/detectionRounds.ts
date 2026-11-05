import type { ExperimentDto, ResultDto, ScenarioDto } from "../api/types";
import type { resultEventStatistics } from "./resultAnalysis";

/** Read-only audit. A commit alone never proves every sensor delivered. */
export function detectionRounds(result: ResultDto, stats: ReturnType<typeof resultEventStatistics>,
  experiment?: ExperimentDto | null, scenario?: ScenarioDto | null) {
  if (!experiment || experiment.execution_mode !== "PlanningV1" || experiment.fusion.workload !== "BearingFusion"
    || experiment.experiment_id !== result.experiment_id || experiment.version !== result.experiment_version
    || !scenario || scenario.scenario_id !== result.scenario_id || scenario.version !== result.scenario_version
    || experiment.fusion_receiver_node_id == null) return null;
  const receiver = experiment.fusion_receiver_node_id;
  const expected = scenario.nodes.filter(n => n.can_transmit && n.node_id !== receiver).map(n => n.node_id);
  if (!expected.length) return null;
  const commits = stats.events.filter(e => e.trace.kind === "CycleCommit").sort((a, b) =>
    BigInt(a.sequence) < BigInt(b.sequence) ? -1 : 1);
  let start = BigInt(result.projection.simulation_started_at_ns);
  const rows = commits.map(event => {
    if (event.trace.kind !== "CycleCommit") throw new Error("unreachable");
    const end = BigInt(event.trace.payload.committed_at_ns);
    const sent = new Set<string>(), delivered = new Set<string>();
    const transmissions = new Map([...stats.transmissions].filter(([, tx]) =>
      BigInt(tx.payload.started_at_ns) >= start && BigInt(tx.payload.started_at_ns) < end
      && expected.includes(tx.payload.sender_node_id) && tx.payload.target.type === "Unicast"
      && tx.payload.target.node_id === receiver));
    for (const tx of transmissions.values()) sent.add(tx.payload.sender_node_id);
    for (const e of stats.events) if (e.trace.kind === "Reception" && e.trace.payload.receiver_node_id === receiver
      && e.trace.payload.disposition === "LocalDelivery" && BigInt(e.trace.occurred_at_ns) <= end) {
      const tx = transmissions.get(e.trace.payload.transmission_id);
      if (tx) delivered.add(tx.payload.sender_node_id);
    }
    const fusions = result.fusion_results.filter(f => BigInt(f.completed_at_ns) === end && BigInt(f.started_at_ns) >= start);
    const sources = result.visualization?.fusion_sources.filter(s => fusions.some(f => f.fusion_sequence === s.fusion_sequence));
    const identities = sources ? new Set(sources.map(s => `${s.node_id}:${s.observation_sequence}`)) : null;
    const distinct = sources ? new Set(sources.map(s => s.node_id)) : null;
    const observations = fusions.reduce((total, f) => total + BigInt(f.observation_count), 0n);
    const complete = stats.complete && sent.size === expected.length && delivered.size === expected.length
      && distinct !== null && expected.every(id => distinct.has(id))
      && identities !== null && BigInt(identities.size) === observations;
    const row = { number: String(BigInt(event.trace.payload.cycle_id) + 1n), startNs: String(start), endNs: String(end),
      durationNs: String(end - start), sent: sent.size, delivered: delivered.size,
      observations: String(observations), sources: distinct?.size ?? null, complete };
    start = end;
    return row;
  });
  return { expected, receiver, rows, eventCoverageComplete: stats.complete };
}
