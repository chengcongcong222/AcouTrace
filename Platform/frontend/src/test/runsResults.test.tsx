import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { experiment, result, resultSummary, run, runSummary } from "./fixtures";
import { acceptance4Result, acceptance4Run } from "./acceptance4Golden";
import { installApi, renderRoute } from "./render";

describe("authoritative Run and Result views", () => {
  it("uses GET /runs as catalog authority and renders lifecycle", async () => {
    installApi({ "/runs": { body: [runSummary] } });
    renderRoute("/runs");
    const row = (await screen.findByRole("link", { name: "历史运行" })).closest("tr")!;
    expect(row).toBeTruthy();
    expect(within(row).getByText("已完成")).toBeTruthy();
    expect(within(row).getByRole("link", { name: "查看结果" }).getAttribute("href"))
      .toBe(`/results/${runSummary.run_id}`);
  });

  it("renders a basic Run monitor with captured identities", async () => {
    installApi({ [`/runs/${run.run_id}`]: { body: run } });
    renderRoute(`/runs/${run.run_id}`);
    expect(await screen.findByText("节点初始位置")).toBeTruthy();
    expect(document.body.textContent).toContain(run.run_id);
    expect(screen.getAllByText(experiment.name).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(new RegExp(run.environment_asset_id))).toBeTruthy();
    const transmissionFilter = screen.getByRole("button", { name: "开始发送" });
    expect(transmissionFilter.getAttribute("aria-pressed")).toBe("false");
    await userEvent.click(transmissionFilter);
    expect(document.querySelector(".lane-transmission")).not.toBeNull();
    expect(transmissionFilter.getAttribute("aria-pressed")).toBe("true");
  });

  it("keeps Run lifecycle authoritative when SSE disagrees or fails", async () => {
    class ControlledEventSource {
      static current: ControlledEventSource | null = null;
      listener: ((event: MessageEvent<string>) => void) | null = null;
      onerror: ((event: Event) => void) | null = null;
      constructor(_url: string) { ControlledEventSource.current = this; }
      addEventListener(_type: string, listener: (event: MessageEvent<string>) => void) { if (_type === "run-event") this.listener = listener; }
      close() {}
    }
    vi.stubGlobal("EventSource", ControlledEventSource);
    const running = { ...run, lifecycle: "Running", event_stream_complete: false };
    installApi({ [`/runs/${run.run_id}`]: { body: running } });
    renderRoute(`/runs/${run.run_id}`);
    expect(await screen.findByText("运行中")).toBeTruthy();
    await waitFor(() => expect(ControlledEventSource.current).not.toBeNull());
    for (const name of ["开始发送", "声传播计算", "周期完成"]) fireEvent.click(screen.getByRole("button", { name }));
    act(() => {
      ControlledEventSource.current?.listener?.({
        lastEventId: "1",
        data: JSON.stringify({
          run_id: run.run_id,
          sequence: "1",
          lifecycle: "Completed",
          trace: {
            occurred_at_ns: "1",
            kind: "CycleCommit",
            payload: {
              cycle_id: "0",
              base_snapshot_version: "0",
              committed_snapshot_version: "1",
              committed_at_ns: "1",
            },
          },
        }),
      } as MessageEvent<string>);
      ControlledEventSource.current?.onerror?.(new Event("error"));
    });
    expect(screen.getByText("运行中")).toBeTruthy();
    expect(screen.queryByText("已完成")).toBeNull();
    expect(screen.getByRole("progressbar", { name: "已展示周期进度" }).getAttribute("value")).toBe("50");
    expect(screen.getByText(/事件连接暂时中断，正在重连/)).toBeTruthy();
  });

  it("renders Signal and NoArrival from formal ChannelOutcome events", async () => {
    class ControlledEventSource {
      static current: ControlledEventSource | null = null;
      listener: ((event: MessageEvent<string>) => void) | null = null;
      onerror: ((event: Event) => void) | null = null;
      constructor(_url: string) { ControlledEventSource.current = this; }
      addEventListener(_type: string, listener: (event: MessageEvent<string>) => void) { if (_type === "run-event") this.listener = listener; }
      close() {}
      emit(sequence: string, trace: object) {
        this.listener?.({ lastEventId: sequence, data: JSON.stringify({ run_id: run.run_id, sequence, trace }) } as MessageEvent<string>);
      }
    }
    vi.stubGlobal("EventSource", ControlledEventSource);
    installApi({ [`/runs/${run.run_id}`]: { body: { ...run, lifecycle: "Running", event_stream_complete: false } } });
    renderRoute(`/runs/${run.run_id}`);
    await screen.findByText("运行中");
    await waitFor(() => expect(ControlledEventSource.current).not.toBeNull());
    for (const name of ["开始发送", "声传播计算", "周期完成"]) fireEvent.click(screen.getByRole("button", { name }));
    act(() => {
      ControlledEventSource.current?.emit("1", {
        occurred_at_ns: "20",
        kind: "Transmission",
        payload: { transmission_id: "7", packet_id: "3", sender_node_id: "0", target: { type: "Broadcast" }, started_at_ns: "20", ended_at_ns: "30" },
      });
      ControlledEventSource.current?.emit("2", {
        occurred_at_ns: "10",
        kind: "ChannelOutcome",
        payload: { transmission_id: "7", receiver_node_id: "2", outcome: { type: "NoArrival" } },
      });
    });
    expect(screen.getByRole("button", { name: /节点 2 未获得有效声学到达/ })).toBeTruthy();
    expect(screen.getByText(/“声传播计算”显示传播路径查询结果/)).toBeTruthy();
    expect(screen.queryByTestId("communication-arrow")).toBeNull();
    expect(document.querySelector(".link-inspector")?.textContent).toContain("节点 2");
    expect(document.querySelector('.event-stack time[title="0.00000001 s (10 ns)"]')?.textContent).toBe("1.00e-8 s");
    expect(document.querySelector(".event-stack")?.textContent).toContain("节点 2");
  });

  it("replays completed formal events without changing Run lifecycle", async () => {
    class ControlledEventSource {
      static current: ControlledEventSource | null = null;
      listener: ((event: MessageEvent<string>) => void) | null = null;
      onerror: ((event: Event) => void) | null = null;
      constructor(_url: string) { ControlledEventSource.current = this; }
      addEventListener(_type: string, listener: (event: MessageEvent<string>) => void) { if (_type === "run-event") this.listener = listener; }
      close() {}
      emit(sequence: string, trace: object) { this.listener?.({ lastEventId: sequence, data: JSON.stringify({ run_id: run.run_id, sequence, trace }) } as MessageEvent<string>); }
    }
    vi.stubGlobal("EventSource", ControlledEventSource);
    const fetchMock = installApi({ [`/runs/${run.run_id}`]: { body: run } });
    renderRoute(`/runs/${run.run_id}`);
    await screen.findByText("已完成");
    await waitFor(() => expect(ControlledEventSource.current).not.toBeNull());
    for (const name of ["开始发送", "声传播计算", "周期完成"]) fireEvent.click(screen.getByRole("button", { name }));
    act(() => {
      ControlledEventSource.current?.emit("1", { occurred_at_ns: "20", kind: "Transmission", payload: { transmission_id: "7", packet_id: "3", sender_node_id: "0", target: { type: "Unicast", node_id: "2" }, started_at_ns: "20", ended_at_ns: "30" } });
      ControlledEventSource.current?.emit("2", { occurred_at_ns: "30", kind: "ChannelOutcome", payload: { transmission_id: "7", receiver_node_id: "2", outcome: { type: "NoArrival" } } });
    });
    const slider = screen.getByLabelText("按仿真时间定位") as HTMLInputElement;
    expect(Number(slider.value)).toBeGreaterThanOrEqual(0);
    await userEvent.click(screen.getByRole("button", { name: /节点 0 开始发送/ }));
    expect(Number(slider.value)).toBeGreaterThanOrEqual(0);
    expect(screen.getByText("已完成")).toBeTruthy();
    expect(document.querySelector(".run-topology")?.classList.contains("phase-transmission")).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "下一事件" }));
    await userEvent.click(screen.getByRole("button", { name: "完整回放" }));
    expect(screen.getByText("已完成")).toBeTruthy();
    expect(screen.getByText(/不重新计算仿真/)).toBeTruthy();
    expect(fetchMock.mock.calls.every(call => (call[1]?.method ?? "GET") === "GET")).toBe(true);
  });


  it("preserves exact duration and removes verdicts from result catalog and detail", async () => {
    const large = "900719925474099312345";
    installApi({ "/results": { body: [{ ...resultSummary, simulation_duration_ns: large }] },
      [`/runs/${result.run_id}/results`]: { body: { ...result, projection: { ...result.projection, simulation_duration_ns: large } } } });
    const catalog = renderRoute("/results");
    expect(await screen.findByText(`900719925474.099312345 s (${large} ns)`)).toBeTruthy();
    expect(screen.queryByText("Pass")).toBeNull(); catalog.unmount();
    renderRoute(`/results/${result.run_id}`);
    expect(await screen.findByRole("tab", { name: "运行概览" })).toBeTruthy();
    expect(document.body.textContent).toContain(large);
    expect(screen.queryByText("Pass")).toBeNull();
    expect(screen.queryByText("Fail")).toBeNull();
  });

  it("displays missing physical evidence without interpreting acceptance status", async () => {
    installApi({ [`/runs/${result.run_id}/results`]: { body: { ...result,
      acceptance_report: { ...result.acceptance_report!, overall: "Fail", maximum_ber: null } } } });
    renderRoute(`/results/${result.run_id}`);
    expect(await screen.findByText("通信仿真方式未记录")).toBeTruthy();
    expect(screen.queryByText("Fail")).toBeNull();
    expect(screen.queryByRole("columnheader", { name: "帧 CRC" })).toBeNull();
    expect(screen.queryByRole("tab", { name: "波形通信" })).toBeNull();
  });

  it("shows quantitative values, not backend verdicts even when contradictory", async () => {
    installApi({ [`/runs/${result.run_id}/results`]: { body: { ...result,
      acceptance_report: { ...result.acceptance_report!, overall: "Pass", maximum_ber: 0.9 } } } });
    renderRoute(`/results/${result.run_id}`);
    expect(await screen.findByText("目标成功接收次数")).toBeTruthy();
    expect(screen.queryByText("参考要求对照")).toBeNull();
    expect(screen.queryByText("Pass")).toBeNull();
    expect(document.body.textContent).not.toContain("满足要求");
  });

  it("organizes a waveform result into five scientific sections", async () => {
    installApi({ [`/runs/${acceptance4Result.run_id}/results`]: { body: { ...acceptance4Result, provenance: { physical_layer: "Channel2Waveform" } } } });
    renderRoute(`/results/${acceptance4Result.run_id}`);
    for (const name of ["运行概览", "水声链路", "波形通信", "探测融合"])
      expect(await screen.findByRole("tab", { name })).toBeTruthy();
    await userEvent.click(screen.getByRole("tab", { name: "探测融合" }));
    expect(screen.getByText("有效方位维数")).toBeTruthy();
    expect(screen.queryByText("参考要求对照")).toBeNull();
    expect(document.querySelector(".metric-card")).toBeNull();
  });

  it("does not add acceptance requirements to a result without a report", async () => {
    installApi({ [`/runs/${result.run_id}/results`]: { body: { ...result, acceptance_report: null } } });
    renderRoute(`/results/${result.run_id}`);
    await screen.findByRole("tab", { name: "运行概览" });
    expect(screen.queryByText("参考条件（最终判断由实验人员完成）")).toBeNull();
  });

  it("supports the published Experiment to Run to scientific Result path", async () => {
    installApi({ [`/experiments/${experiment.experiment_id}/versions/${experiment.version}`]: { body: experiment },
      "POST /runs": { body: acceptance4Run }, [`/runs/${acceptance4Run.run_id}`]: { body: acceptance4Run },
      [`/runs/${acceptance4Run.run_id}/results`]: { body: acceptance4Result } });
    renderRoute(`/experiments/${experiment.experiment_id}/versions/${experiment.version}`);
    await userEvent.click(await screen.findByRole("button", { name: "开始仿真" }));
    expect(await screen.findByText("节点初始位置")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "查看结果" }));
    expect(await screen.findByRole("dialog", { name: "本次运行结果" })).toBeTruthy();
    await userEvent.click(await screen.findByRole("tab", { name: "探测融合" }));
    expect(screen.getByRole("heading", { name: "探测与融合" })).toBeTruthy();
    expect(screen.queryByText("Pass")).toBeNull();
  });
});
