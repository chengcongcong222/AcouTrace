import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import { safeRasterDimensions } from "../features/fileDataInput";
import { installApi, renderRoute } from "./render";

const plan = {file_bytes: 3, packet_count: 1, frame_bytes: 184, airtime_per_frame_s: .512,
  cycle_s: .9, duration_per_channel_s: .9, channel_count: 1, preset: "osdm-file-v1", notice: "不自动重传"};
const request = {name: "文件测试", filename: "test.bin", file_sha256: "a".repeat(64), channels: [], chunk_bytes: 128,
  modulation: "Osdm", bit_rate_bps: 6000, relative_amplitude: 1, deterministic_seed: 23, modeled_delay_s: .1};
const resources = {channels: [{manifest: {asset_id: "blue", name: "Blue 实录", fc: 13000,
  duration_s: 52, usable_bandwidth_hz:5000, element: 0}}], noise: [], noise_pairing: {blue: {source: "blue_noise", asset_ids: [], message: "未安装配套噪声"}},
  max_file_bytes: 65536, max_channels: 8, noise_notice: "不自动代用"};
const result = {group_id: "group-file", state: "Completed", request, plan, rerun_available: true, archive_failure: null,
  members: [{member: "C01", run_id: "run-file", state: "Completed", channel: "Blue 实录", failure: null,
    noise: {mode: "None"}, start_sample: "0", receptions: [],
    report: {status: "Incomplete", expected_frames: 1, accepted_frames: 0, missing_frames: [0], invalid_frames: 0,
      duplicate_frames: 0, received_bytes: 0, expected_bytes: 3, received_sha256: null, expected_sha256: "a".repeat(64)},
    metrics: {compared_bits: 0, error_bits: 0, ber: null, crc_pass: 0, crc_fail: 0, no_decision: 1, arrived_frames: 1, ber_scope: "已判决帧"}}]};

it("moves growing history out of the editor and removes legacy proxy links", async () => {
  installApi({"/file-experiments/resources":{body:resources}});
  renderRoute("/workspace/channel-test");
  await screen.findByText(/Blue 实录/);
  expect(screen.queryByText("最近文件实验")).toBeNull();
  expect(screen.queryByRole("link",{name:/代理网络/})).toBeNull();
  expect(screen.getByRole("link",{name:/实验记录/}).getAttribute("href")).toBe("/workspace/channel-history");
});

it("filters a separate paginated history and confirms reversible deletion", async () => {
  const body={items:[result],total:31,page:1,page_size:15,channels:[{id:"blue",name:"Blue 实录"}]};
  const api=installApi({"/file-experiments/history?":{body},
    "/file-experiments/history?outcome=incomplete&page=1":{body},
    "DELETE /file-experiments/group-file":{body:{deleted:true}}});
  renderRoute("/workspace/channel-history");
  await screen.findByRole("link",{name:"文件测试"});
  expect(screen.getByText("共 31 条 · 每页 15 条")).toBeTruthy();
  fireEvent.change(screen.getByLabelText("结果"),{target:{value:"incomplete"}});
  await waitFor(()=>expect(api.mock.calls.some(([p])=>String(p).includes("outcome=incomplete"))).toBe(true));
  await userEvent.click(await screen.findByRole("button",{name:"删除"}));
  expect(api.mock.calls.some(([,i])=>i?.method==="DELETE")).toBe(false);
  await userEvent.click(screen.getByRole("button",{name:"移入回收站"}));
  await waitFor(()=>expect(api.mock.calls.some(([,i])=>i?.method==="DELETE")).toBe(true));
});

it("previews damaged text as text, preserves gaps and keeps full-download blocked", async () => {
  const fetch=installApi({"/file-experiments/group-file":{body:{...result,request:{...request,filename:"x.txt"}}},
    "/file-experiments/group-file/members/C01/diagnostic":{body:{available:true,bytes:3,decided_bytes:2,coverage:[{frame_index:0,start:0,end:2,state:"CrcFailed"},{frame_index:1,start:2,end:3,state:"NoDecision"}]}}});
  const original=fetch.getMockImplementation()!;
  fetch.mockImplementation(async (input,init)=>String(input).endsWith("/source") ? new Response(new Uint8Array([65,66,67])) : String(input).endsWith("?output=bytes") ? new Response(new Uint8Array([65,255,0])) : original(input,init));
  renderRoute("/channel-tests/group-file");
  await userEvent.click(await screen.findByText(/接收与校验详情/));
  await userEvent.click(screen.getByRole("button",{name:"查看发送 / 接收文件对比"}));
  await screen.findByText(/1 \/ 2 字节不同/);
  expect(await screen.findByText(/字节 2–2：无接收判决/)).toBeTruthy();
  expect(screen.queryByRole("link",{name:"下载"})).toBeNull();
  expect(screen.getByRole("link",{name:/下载诊断包/})).toBeTruthy();
});

it("rejects oversized or broken image headers before invoking the image decoder",()=>{
  const b=new Uint8Array(54),v=new DataView(b.buffer);b[0]=66;b[1]=77;
  v.setInt32(18,32,true);v.setInt32(22,32,true);expect(safeRasterDimensions(b)).toBe(true);
  v.setInt32(18,2147483647,true);expect(safeRasterDimensions(b)).toBe(false);
  expect(safeRasterDimensions(new Uint8Array([255,216,255]))).toBe(false);
});

it("uploads raw bytes, invalidates preflight on edit, and retains input after failure", async () => {
  const mock = installApi({"/file-experiments/resources": {body: resources}, "/file-experiments": {body: []},
    "POST /file-experiments/inputs?name=test.bin": {body: {sha256: "a".repeat(64), bytes: 3, filename: "test.bin"}},
    "POST /file-experiments/preview": {body: plan},
    "POST /file-experiments": {status: 409, body: {error: {code: "BackendBusy", message: "已有任务运行，请稍后重试"}}}});
  renderRoute("/workspace/channel-test");
  await userEvent.upload(await screen.findByLabelText("选择数据文件"), new File([new Uint8Array([0, 128, 255])], "test.bin"));
  await screen.findByText("test.bin · 3 字节 · 已保存");
  expect((screen.getByRole("combobox", {name: /接收方法/}) as HTMLSelectElement).value).toBe("2");
  await userEvent.click(screen.getByRole("checkbox", {name: /Blue 实录/}));
  await userEvent.click(screen.getByRole("button", {name: "检查配置"}));
  await waitFor(() => expect((screen.getByRole("button", {name: "开始文件传输测试"}) as HTMLButtonElement).disabled).toBe(false));
  fireEvent.change(screen.getByRole("combobox", {name: /接收方法/}), {target: {value: "1"}});
  expect((screen.getByRole("button", {name: "开始文件传输测试"}) as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("实验名称"), {target: {value: "修改后的名称"}});
  expect((screen.getByRole("button", {name: "开始文件传输测试"}) as HTMLButtonElement).disabled).toBe(true);
  await userEvent.click(screen.getByRole("button", {name: "检查配置"}));
  await waitFor(() => expect((screen.getByRole("button", {name: "开始文件传输测试"}) as HTMLButtonElement).disabled).toBe(false));
  await userEvent.click(screen.getByRole("button", {name: "开始文件传输测试"}));
  await screen.findByText("已有任务运行，请稍后重试");
  expect((screen.getByLabelText("实验名称") as HTMLInputElement).value).toBe("修改后的名称");
  const upload = mock.mock.calls.find(([path]) => String(path).includes("/inputs?"));
  expect(upload?.[1]?.body).toBeInstanceOf(File);
  const submitted = mock.mock.calls.find(([path, init]) => String(path).endsWith("/file-experiments") && init?.method === "POST");
  expect(JSON.parse(submitted?.[1]?.body as string).receiver_version).toBe(1);
});

it("does not equate completed with delivered or zero BER; disallows incomplete download", async () => {
  installApi({"/file-experiments/group-file": {body: result}});
  renderRoute("/channel-tests/group-file");
  await screen.findByRole("heading", {name: "各信道接收结果"});
  expect(screen.getByText("不完整")).toBeTruthy();
  expect(screen.getByText("未评估")).toBeTruthy();
  expect(screen.queryByRole("link", {name: "下载"})).toBeNull();
  expect(screen.queryByText("0（本次样本）")).toBeNull();
});

it("recommends only a validated configuration and applies it explicitly", async () => {
  installApi({"/file-experiments/resources":{body:resources},"/file-experiments":{body:[]},
    "POST /file-experiments/inputs?name=test.bin":{body:{sha256:"a".repeat(64),bytes:3,filename:"test.bin"}},
    "POST /file-experiments/preview":{body:plan}});
  renderRoute("/workspace/channel-test");
  await userEvent.upload(await screen.findByLabelText("选择数据文件"),new File(["abc"],"test.bin"));
  await screen.findByText("test.bin · 3 字节 · 已保存");
  await userEvent.click(screen.getByRole("checkbox",{name:/Blue 实录/}));
  await userEvent.click(screen.getByRole("button",{name:"推荐可运行配置"}));
  await userEvent.click(await screen.findByRole("button",{name:"应用推荐配置"}));
  expect((screen.getByRole("button",{name:"开始文件传输测试"}) as HTMLButtonElement).disabled).toBe(false);
});

it("renders BER as a decimal and hides raw hashes", async () => {
  installApi({"/file-experiments/group-file":{body:{...result,members:[{...result.members[0],metrics:{...result.members[0].metrics,ber:.00001234}}]}}});
  renderRoute("/channel-tests/group-file");
  expect(await screen.findByText("0.00001234")).toBeTruthy();
  expect(screen.queryByText("a".repeat(64),{exact:false})).toBeNull();
});

it("keeps small nonzero noise visible and distinguishes failed execution from pending reception", async () => {
  installApi({"/file-experiments/group-file": {body: {...result, state: "PartialFailed",
    members: [{...result.members[0], receptions: [{at_ns: "1000000000", transmission_id: "1",
      disposition: "NotDecoded", waveform: {payload_bit_count: "1472", bit_error_count: "1",
        crc_ok: false, signal_power_relative: 1, noise_power_relative: 1e-12}}]},
      {...result.members[0], member: "C02", run_id: "run-failed", state: "Failed", report: null,
        metrics: null, failure: {message: "信道读取失败"}}]}}});
  renderRoute("/channel-tests/group-file");
  await screen.findByRole("heading", {name: "各信道接收结果"});
  expect(screen.getByText("1 / 1.00e-12")).toBeTruthy();
  expect(screen.getByText("无接收结果")).toBeTruthy();
  expect(screen.queryByText("待接收")).toBeNull();
});
