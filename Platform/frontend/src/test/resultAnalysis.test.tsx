import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { ResultDto, RunEventDto } from "../api/types";
import { matchingRunExperiment, physicalMode, resultEventStatistics, sampleSummary, targetBerReference, waveformSignalToNoise, waveformSummary } from "../domain/resultAnalysis";
import { ResultAnalysis } from "../features/resultAnalysis";
import { acceptance4Result } from "./acceptance4Golden";
import { experiment } from "./fixtures";

const result: ResultDto = {
  ...acceptance4Result,
  run_id: "analysis-run",
  projection: { ...acceptance4Result.projection, transmission_count: "1", channel_signal_count: "2", channel_no_arrival_count: "0", cycle_count: "0", reception_count: "2", local_delivery_count: "1" },
};
const events: RunEventDto[] = [
  { run_id: result.run_id, sequence: "1", trace: { kind: "Transmission", occurred_at_ns: "1000000000", payload: { transmission_id: "7", packet_id: "9", sender_node_id: "0", target: { type: "Unicast", node_id: "2" }, started_at_ns: "1000000000", ended_at_ns: "2000000000" } } },
  { run_id: result.run_id, sequence: "2", trace: { kind: "ChannelOutcome", occurred_at_ns: "1000000000", payload: { transmission_id: "7", receiver_node_id: "2", outcome: { type: "Signal", first_arrival_delay_ns: "500000000", aggregate_transmission_loss_db: 30, path_count: "2" } } } },
  { run_id: result.run_id, sequence: "3", trace: { kind: "ChannelOutcome", occurred_at_ns: "1000000000", payload: { transmission_id: "7", receiver_node_id: "3", outcome: { type: "Signal", first_arrival_delay_ns: "900000000", aggregate_transmission_loss_db: 40, path_count: "4" } } } },
  { run_id: result.run_id, sequence: "4", trace: { kind: "Reception", occurred_at_ns: "2500000000", payload: { reception_id: "4", transmission_id: "7", packet_id: "9", receiver_node_id: "2", disposition: "LocalDelivery", quality: { signal_to_noise_ratio_db: 20, eb_n0_db: 20, bit_error_rate: 0.0001, source: "Modeled" } } } },
  { run_id: result.run_id, sequence: "5", trace: { kind: "Reception", occurred_at_ns: "2900000000", payload: { reception_id: "5", transmission_id: "7", packet_id: "9", receiver_node_id: "3", disposition: "Overheard", quality: null } } },
];

describe("result statistics retain measurement scope", () => {
  it("counts recorded channel events as covered without inventing Bellhop loss or delay samples", () => {
    const recorded: RunEventDto[] = events.map(event => event.trace.kind === "ChannelOutcome" ? {
      ...event, trace: { ...event.trace, payload: { ...event.trace.payload, outcome: {
        type: "Recorded", reference_delay_ns: "2000000000", receive_duration_ns: "500000000",
        gain_reference: "Normalized", delay_reference: "Modeled",
      } } },
    } : event);
    const stats = resultEventStatistics({ ...result, fusion_results: [] }, recorded, true);
    expect(stats.complete).toBe(true);
    expect(stats.loss).toEqual([]);
    expect(stats.delay).toEqual([]);
    expect(stats.paths).toEqual([]);
    expect(resultEventStatistics({ ...result, fusion_results: [] }, recorded.slice(1), true).complete).toBe(false);
  });
  it("computes waveform SNR from recorded powers without replacing absent or unbounded values with zero", () => {
    expect(waveformSignalToNoise({ signal_power_upa2: 1000, noise_power_upa2: 1 })).toBe(30);
    expect(waveformSignalToNoise({ signal_power_upa2: 1e300, noise_power_upa2: 1e-300 })).toBe(6000);
    expect(waveformSignalToNoise({ signal_power_upa2: 1, noise_power_upa2: 0 })).toBe("no-noise");
    expect(waveformSignalToNoise({ signal_power_upa2: 0, noise_power_upa2: 1 })).toBe("no-signal");
    expect(waveformSignalToNoise()).toBeNull();
    expect(waveformSignalToNoise({ signal_power_upa2: -1, noise_power_upa2: 1 })).toBeNull();
  });
  it("does not mistake missing waveform evidence for mode A", () => {
    expect(physicalMode(result)).toBe("unknown");
    expect(physicalMode(result, "Channel1Abstract")).toBe("A");
    expect(physicalMode(result, "Channel2Waveform")).toBe("B");
  });
  it("uses weighted bit counts, not an average of frame BER or CRC failures", () => {
    const item = { ...result, visualization: { positions_complete: true, generated_feature_count: "0", positions: [], fusion_sources: [], waveform: [
      { transmission_id: "1", receiver_node_id: "2", payload_bit_count: "10", bit_error_count: "1", crc_ok: false },
      { transmission_id: "2", receiver_node_id: "2", payload_bit_count: "90", bit_error_count: "0", crc_ok: true },
    ] } };
    expect(waveformSummary(item)).toEqual({ frames: 2, bits: 100n, errors: 1n, ber: 0.01, crcPassed: 1, crcFailed: 1 });
    expect(physicalMode(item)).toBe("B");
    expect(waveformSummary(result).ber).toBeNull();
  });
  it("counts a unicast target separately from overhearing and keeps link timing distinct", () => {
    const stats = resultEventStatistics({ ...result, fusion_results: [] }, [...events, events[0], { ...events[0], run_id: "another-run" }], true);
    expect(stats.complete).toBe(true);
    expect(stats.targetAttempts).toBe(1);
    expect(stats.targetsDecoded).toBe(1);
    expect(stats.targetDecodeRatio).toBe(1);
    expect(stats.overheard).toBe(1);
    expect(stats.deliveredPairs).toBe(1);
    expect(stats.receiveDurationSeconds).toEqual([1.5]);
    expect(stats.links.size).toBe(1);
  });
  it("will not produce a run-wide ratio from partial history or a missing target", () => {
    expect(resultEventStatistics(result, events.slice(0, 4), true).targetDecodeRatio).toBeNull();
    expect(resultEventStatistics(result, events, false).targetDecodeRatio).toBeNull();
    const failedEvents = events.map(event => event.trace.kind === "Reception" && event.trace.payload.receiver_node_id === "2"
      ? { ...event, trace: { ...event.trace, payload: { ...event.trace.payload, disposition: "NotDecoded" as const } } } : event);
    expect(resultEventStatistics({ ...result, fusion_results: [], projection: { ...result.projection, local_delivery_count: "0" } }, failedEvents, true).targetDecodeRatio).toBe(0);
  });
  it("summarizes finite measured samples without adding sentinel samples", () => {
    expect(sampleSummary([0.5, 0.9])).toEqual({ count: 2, minimum: 0.5, mean: 0.7, maximum: 0.9 });
    expect(sampleSummary([])).toBeNull();
  });
  it("does not use another experiment or revision as the run's configured rate", () => {
    expect(matchingRunExperiment(result, experiment)).toBe(experiment);
    expect(matchingRunExperiment(result, { ...experiment, version: "999" })).toBeNull();
    expect(matchingRunExperiment(result, { ...experiment, experiment_id: "other" })).toBeNull();
    expect(matchingRunExperiment(result)).toBeNull();
  });
  it("compares waveform BER only for declared targets, without averaging in overhearing", () => {
    const item: ResultDto = { ...result, fusion_results: [], visualization: { positions_complete: true, generated_feature_count: "0", positions: [], fusion_sources: [], waveform: [
      { transmission_id: "7", receiver_node_id: "2", payload_bit_count: "10", bit_error_count: "2", crc_ok: false },
      { transmission_id: "7", receiver_node_id: "3", payload_bit_count: "90", bit_error_count: "0", crc_ok: true },
    ] } };
    const evidence = targetBerReference(item, resultEventStatistics(item, events, true), "B");
    expect(evidence).toEqual({ groups: [{ source: "Waveform", maximum: 0.2, count: "1", weighted: 0.2, bits: "10", errors: "2" }], missing: 0, complete: true, targetAttempts: 1 });
    const absent = { ...item, visualization: { ...item.visualization!, waveform: item.visualization!.waveform.slice(1) } };
    expect(targetBerReference(absent, resultEventStatistics(absent, events, true), "B")).toEqual({ groups: [], missing: 1, complete: false, targetAttempts: 1 });
  });
  it("keeps modeled and formally measured BER sources distinct", () => {
    const item = { ...result, fusion_results: [] };
    expect(targetBerReference(item, resultEventStatistics(item, events, true), "A").groups).toEqual([{ source: "Modeled", maximum: 0.0001, count: "1" }]);
    const measured = events.map(event => event.trace.kind === "Reception" && event.trace.payload.quality ? { ...event, trace: { ...event.trace, payload: { ...event.trace.payload, quality: { ...event.trace.payload.quality, source: "Measured" as const } } } } : event);
    expect(targetBerReference(item, resultEventStatistics(item, measured, true), "A").groups).toEqual([{ source: "Measured", maximum: 0.0001, count: "1" }]);
    const historical = targetBerReference(item, resultEventStatistics(item, []), "unknown");
    expect(historical.groups[0].source).toBe("Unspecified");
    expect(historical.complete).toBe(false);
  });
  it("reports the target waveform bit-weighted BER separately from the maximum frame BER", () => {
    const first = events[0];
    if (first.trace.kind !== "Transmission") throw Error("fixture");
    const paired = [...events, { ...first, sequence: "6", trace: { ...first.trace,
      payload: { ...first.trace.payload, transmission_id: "8" } } }];
    const item = { ...result, visualization: { positions_complete: true, generated_feature_count: "0", positions: [], fusion_sources: [], waveform: [
      { transmission_id: "7", receiver_node_id: "2", payload_bit_count: "100", bit_error_count: "1", crc_ok: false },
      { transmission_id: "8", receiver_node_id: "2", payload_bit_count: "9900", bit_error_count: "0", crc_ok: true },
      { transmission_id: "8", receiver_node_id: "3", payload_bit_count: "100000", bit_error_count: "0", crc_ok: true },
    ] } };
    expect(targetBerReference(item, resultEventStatistics(item, paired, true), "B").groups).toEqual([
      { source: "Waveform", maximum: 0.01, weighted: 0.0001, bits: "10000", errors: "1", count: "2" },
    ]);
  });
});

describe("compact result report", () => {
  const select = (name: string) => fireEvent.click(screen.getByRole("tab", { name }));
  const waveResult: ResultDto = { ...result, fusion_results: [], visualization: { positions_complete: true, generated_feature_count: "0", positions: [], fusion_sources: [], waveform: [
    { transmission_id: "7", receiver_node_id: "2", payload_bit_count: "120", bit_error_count: "6", crc_ok: false },
    { transmission_id: "7", receiver_node_id: "3", payload_bit_count: "120", bit_error_count: "0", crc_ok: true },
  ] } };

  it("uses professional metric labels and removes marked commentary and reference sections", () => {
    render(<ResultAnalysis result={result} experiment={experiment} events={events} physicalLayer="Channel1Abstract" />);
    expect(screen.getByText("所有节点发送次数")).toBeTruthy();
    expect(screen.getByText("目标成功接收次数")).toBeTruthy();
    expect(screen.queryByText("参考要求对照")).toBeNull();
    expect(screen.queryByText("统计口径与当前数据覆盖")).toBeNull();
    expect(screen.queryByText(/发出了多少|汇总覆盖完整运行|不是硬件实测|不能用“送达次数/)).toBeNull();
    expect(screen.queryByText(/满足要求|PASS|验收通过/)).toBeNull();
    expect(screen.getByText("本次实验的资源版本").closest("details")?.open).toBe(false);
  });

  it("switches panels using tabs and keyboard without changing the result", () => {
    render(<ResultAnalysis result={waveResult} events={events} physicalLayer="Channel2Waveform" />);
    expect(screen.getAllByRole("tabpanel")).toHaveLength(1);
    const first=screen.getByRole("tab", {name:"运行概览"});
    fireEvent.keyDown(first,{key:"ArrowRight"});
    expect(screen.getByRole("tab",{name:"水声链路"}).getAttribute("aria-selected")).toBe("true");
    expect(document.activeElement).toBe(screen.getByRole("tab",{name:"水声链路"}));
    expect(screen.getAllByRole("tabpanel")).toHaveLength(1);
    expect(screen.getByText("平均传播时延").closest('[role="tabpanel"]')?.hasAttribute("hidden")).toBe(false);
    fireEvent.keyDown(document.activeElement!,{key:"Home"});
    expect(first.getAttribute("aria-selected")).toBe("true");
  });

  it("defaults to declared targets and lets users inspect overhearing without averaging frame rates", () => {
    render(<ResultAnalysis result={waveResult} events={events} physicalLayer="Channel2Waveform" eventStreamComplete />);
    select("波形通信");
    const panel=screen.getByRole("tabpanel");
    expect(within(screen.getByText("通信误码率 BER").closest("div")!).getByText("5.00e-2")).toBeTruthy();
    expect(within(panel).getByText("0 通过 / 1 失败")).toBeTruthy();
    expect((screen.getByLabelText("波形接收范围") as HTMLSelectElement).value).toBe("target");
    fireEvent.change(screen.getByLabelText("波形接收范围"),{target:{value:"all"}});
    expect(within(panel).getByText("2.50e-2")).toBeTruthy();
    expect(within(panel).getByText("1 通过 / 1 失败")).toBeTruthy();
    fireEvent.click(screen.getByText("逐帧误码与校验记录"));
    expect(screen.getByRole("table",{name:"逐帧误码与校验"}).querySelectorAll("tbody tr")).toHaveLength(2);
    fireEvent.click(screen.getByLabelText("仅看 CRC 失败"));
    expect(screen.getByRole("table",{name:"逐帧误码与校验"}).querySelectorAll("tbody tr")).toHaveLength(1);
    expect(screen.getByText("6 / 120")).toBeTruthy();
    expect(waveResult.visualization?.waveform).toHaveLength(2);
  });

  it("does not report zero BER for an absent target frame or an empty waveform result", () => {
    const item={...waveResult,visualization:{...waveResult.visualization!,waveform:waveResult.visualization!.waveform.slice(1)}};
    const view=render(<ResultAnalysis result={item} events={events} physicalLayer="Channel2Waveform" />);
    select("波形通信");
    expect(screen.getByText("暂无目标链路波形记录。")).toBeTruthy();
    expect(within(screen.getByRole("tabpanel")).queryByText("通信误码率 BER")).toBeNull();
    fireEvent.change(screen.getByLabelText("波形接收范围"),{target:{value:"all"}});
    expect(within(screen.getByRole("tabpanel")).getByText("通信误码率 BER")).toBeTruthy();
    view.rerender(<ResultAnalysis result={result} physicalLayer="Channel2Waveform" />);
    expect(screen.getByText("未保存波形接收帧。")).toBeTruthy();
  });

  it("keeps waveform SNR independent of an abstract quality model and preserves no-noise values", () => {
    const measured=events.map(e=>e.trace.kind==="Reception" ? {...e,trace:{...e.trace,payload:{...e.trace.payload,
      waveform:{payload_bit_count:"120",bit_error_count:"0",crc_ok:true,signal_power_upa2:100,noise_power_upa2:1}}}} : e);
    const view=render(<ResultAnalysis result={waveResult} events={measured} physicalLayer="Channel2Waveform" />);
    select("水声链路");
    expect(within(screen.getByText("平均接收信噪比 SNR").closest("div")!).getByText("20")).toBeTruthy();
    const quiet=measured.map(e=>e.trace.kind==="Reception" ? {...e,trace:{...e.trace,payload:{...e.trace.payload,waveform:{...e.trace.payload.waveform!,noise_power_upa2:0}}}}:e);
    view.rerender(<ResultAnalysis result={waveResult} events={quiet} physicalLayer="Channel2Waveform" />);
    expect(within(screen.getByText("平均接收信噪比 SNR").closest("div")!).getByText("未加噪声")).toBeTruthy();
  });

  it("keeps cumulative charts as steps and link observations as scatter points", () => {
    render(<ResultAnalysis result={result} events={events} physicalLayer="Channel1Abstract" />);
    expect(screen.getByRole("img",{name:"累计发送次数趋势"}).querySelector(".analysis-curve")).toBeTruthy();
    select("水声链路");
    const chart=screen.getByRole("img",{name:"传播时延分布趋势"});
    expect(chart.querySelector(".analysis-curve")).toBeNull();
    expect(chart.querySelectorAll(".analysis-point")).toHaveLength(2);
    expect(screen.queryByRole("tab",{name:"波形通信"})).toBeNull();
    expect(screen.getByText("理论误码率（BPSK / AWGN）").closest("details")?.open).toBe(false);
  });

  it("uses frozen configuration only and retains exact time in collapsed provenance", () => {
    render(<ResultAnalysis result={result} experiment={{...experiment,version:"999"}} />);
    expect(within(screen.getByText("配置速率").closest("div")!).getByText("未记录")).toBeTruthy();
    const duration=within(document.querySelector<HTMLElement>(".analysis-summary")!).getByTitle("180 s (180000000000 ns)");
    expect(duration.textContent).toBe("180 s");
    expect(screen.getByText("180000000000").closest("details")?.open).toBe(false);
  });

  it("switches actual fusion results with compact labels and retains source identities", () => {
    const first=result.fusion_results[0];
    const item={...result,fusion_results:[first,{...first,fusion_sequence:"2",observation_count:"7",fusion_period_ns:"30000000000"}],visualization:{positions_complete:true,generated_feature_count:"8",positions:[],waveform:[],fusion_sources:[{fusion_sequence:first.fusion_sequence,node_id:"0",observation_sequence:"3"}]}};
    render(<ResultAnalysis result={item} />);
    select("探测融合");
    expect(screen.getByText("有效方位维数")).toBeTruthy();
    expect(screen.getByText("观测来源节点")).toBeTruthy();
    expect(screen.getByText("融合窗口时长")).toBeTruthy();
    expect(screen.getByText("目标位置估计（X，Y）")).toBeTruthy();
    expect(screen.getByText("N0 / #3").closest("details")?.open).toBe(false);
    expect((screen.getByRole("button",{name:"上一轮"}) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button",{name:"下一轮"}));
    expect((screen.getByLabelText("融合轮次") as HTMLSelectElement).value).toBe("2");
    expect(within(screen.getByText("融合窗口时长").closest("div")!).getByText("30 s")).toBeTruthy();
    expect(within(screen.getByText("观测来源节点").closest("div")!).getByText("未记录")).toBeTruthy();
  });

  it("omits fusion tabs for communication-only runs and preserves the C resource boundary", () => {
    render(<ResultAnalysis result={{...result,fusion_results:[]}} experiment={{...experiment,phy:{...experiment.phy,physical_layer:"Channel3Recorded"},fusion:{...experiment.fusion,workload:"CommunicationOnly"}}} />);
    expect(screen.queryByRole("tab",{name:"探测融合"})).toBeNull();
    expect(screen.getByRole("tab",{name:"信道资源"})).toBeTruthy();
    select("信道资源");
    expect(screen.getByText("未保存信道资源清单。")).toBeTruthy();
    expect(screen.queryByText("平均传播损失")).toBeNull();
  });
});
