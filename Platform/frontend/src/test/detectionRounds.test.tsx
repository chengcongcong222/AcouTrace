import { describe, expect, it } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import type { RunEventDto } from "../api/types";
import { result, experiment, scenario } from "./fixtures";
import { detectionRounds } from "../domain/detectionRounds";
import { resultEventStatistics } from "../domain/resultAnalysis";
import { eventTitle } from "../domain/runAnalytics";
import { ResultAnalysis } from "../features/resultAnalysis";

function fixture() {
  const scene = { ...scenario, nodes: Array.from({ length: 6 }, (_, i) => ({ ...scenario.nodes[0], node_id: String(i), can_transmit: i !== 0 })) };
  const exp = { ...experiment, execution_mode: "PlanningV1" as const, fusion_receiver_node_id: "0",
    fusion: { ...experiment.fusion, workload: "BearingFusion", acceptance_profile: null } };
  const events: RunEventDto[] = [];
  const add = (trace: RunEventDto["trace"]) => events.push({ run_id: result.run_id, sequence: String(events.length + 1), trace });
  const fusions = [], sources = [];
  for (let cycle = 0; cycle < 2; cycle++) {
    const start = String(BigInt(cycle) * 30_000_000_000n), end = String(BigInt(cycle + 1) * 30_000_000_000n);
    for (let i = 1; i <= 5; i++) {
      const id = String(cycle * 5 + i);
      add({ kind: "Transmission", occurred_at_ns: start, payload: { transmission_id: id, packet_id: id,
        sender_node_id: String(i), started_at_ns: start, ended_at_ns: start, target: { type: "Unicast", node_id: "0" } } });
      add({ kind: "ChannelOutcome", occurred_at_ns: start, payload: { transmission_id: id, receiver_node_id: "0",
        outcome: { type: "Signal", first_arrival_delay_ns: "1", aggregate_transmission_loss_db: 20, path_count: "1" } } });
      add({ kind: "Reception", occurred_at_ns: end, payload: { transmission_id: id, packet_id: id, reception_id: id,
        receiver_node_id: "0", disposition: "LocalDelivery", quality: null } });
      sources.push({ fusion_sequence: String(cycle + 1), node_id: String(i), observation_sequence: String(cycle + 1) });
    }
    const f = { fusion_sequence: String(cycle + 1), started_at_ns: start, completed_at_ns: end,
      fusion_period_ns: "30000000000", observation_count: "5", estimated_target_x_meters: 160, estimated_target_y_meters: 70 };
    fusions.push(f);
    add({ kind: "Fusion", occurred_at_ns: end, payload: { ...f, fusion_center_node_id: "0" } });
    add({ kind: "CycleCommit", occurred_at_ns: end, payload: { cycle_id: String(cycle), base_snapshot_version: String(cycle), committed_snapshot_version: String(cycle + 1), committed_at_ns: end } });
  }
  const output = { ...result, fusion_results: fusions, visualization: { positions_complete: true, positions: [],
    generated_feature_count: "10", fusion_sources: sources, waveform: [] },
    projection: { ...result.projection, simulation_started_at_ns: "0", simulation_ended_at_ns: "60000000000", simulation_duration_ns: "60000000000",
      node_count: "6", transmission_count: "10", channel_signal_count: "10", channel_no_arrival_count: "0", reception_count: "10", local_delivery_count: "10", cycle_count: "2" } };
  return { scene, exp, events, output };
}

describe("read-only distributed detection rounds", () => {
  it("uses one-based presentation without changing zero-based simulation identity or large IDs", () => {
    const { events } = fixture(); const commit = events.find(e => e.trace.kind === "CycleCommit")!;
    expect(eventTitle(commit)).toBe("第 1 个通信周期完成");
    if (commit.trace.kind !== "CycleCommit") throw Error();
    expect(commit.trace.payload.cycle_id).toBe("0");
    expect(eventTitle({ ...commit, trace: { ...commit.trace, payload: { ...commit.trace.payload, cycle_id: "9007199254740993" } } })).toBe("第 9007199254740994 个通信周期完成");
  });
  it("keeps boundary transmissions in the next round and renders observed counts", () => {
    const { scene, exp, events, output } = fixture();
    const audit = detectionRounds(output, resultEventStatistics(output, events, true), exp, scene)!;
    expect(audit.rows.map(r => [r.number, r.sent, r.delivered, r.observations, r.sources, r.durationNs, r.complete]))
      .toEqual([["1", 5, 5, "5", 5, "30000000000", true], ["2", 5, 5, "5", 5, "30000000000", true]]);
    render(<ResultAnalysis result={output} events={events} experiment={exp} scenario={scene} eventStreamComplete />);
    fireEvent.click(screen.getByRole("tab", {name: "逐轮记录"}));
    expect(within(screen.getByRole("region", { name: "分布式探测逐轮核对" })).getAllByText("观测收齐", {selector:"td span"})).toHaveLength(2);
    fireEvent.click(screen.getByLabelText("仅看观测未收齐轮次"));
    expect(screen.getByText("无符合条件的轮次。")).toBeTruthy();
  });
  it("does not treat a commit, a partial stream, duplicates or cross-round fusion as a complete round", () => {
    const { scene, exp, events, output } = fixture();
    expect(detectionRounds(output, resultEventStatistics(output, events, false), exp, scene)!.rows.every(r => !r.complete)).toBe(true);
    const dropped = events.filter(e => e.trace.kind !== "Reception" || e.trace.payload.transmission_id !== "1");
    expect(detectionRounds(output, resultEventStatistics(output, dropped, true), exp, scene)!.rows[0].complete).toBe(false);
    const duplicate = structuredClone(output);
    duplicate.visualization.fusion_sources[4] = duplicate.visualization.fusion_sources[0];
    expect(detectionRounds(duplicate, resultEventStatistics(duplicate, events, true), exp, scene)!.rows[0].complete).toBe(false);
    const cross = structuredClone(output); cross.fusion_results[1].started_at_ns = "0";
    expect(detectionRounds(cross, resultEventStatistics(cross, events, true), exp, scene)!.rows[1].complete).toBe(false);
    expect(detectionRounds(output, resultEventStatistics(output, events, true), exp, { ...scene, version: "999" })).toBeNull();
  });
});
