import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { installApi, renderRoute } from "./render";
import { sampleImageFile } from "../features/fileDataInput";
import { channelAnalysis } from "../api/channelAnalysisTypes";

const channel = {manifest_sha256:"a".repeat(64), manifest: {asset_id:"blue", name:"Blue 1", fc:13000, duration_s:52, usable_bandwidth_hz:5000, element:0}};
const result = {schema:"recorded-analysis-v1",request:{asset_id:"blue"},resource:channel,time_s:[0,1],delay_ms:[0,1],
  power_db:[[0,-60],[-10,-20]],power_delay_profile:[[0,-5],[1,-40]],sampled_snapshots:2,native_snapshots:2,
  delay_buffer_ms:.1,has_energy:true,rms_delay_spread_ms:.2,mean_delay_ms:.1,probe:null};

it("analyzes without a file/run and invalidates stale plots after editing", async () => {
  vi.spyOn(HTMLCanvasElement.prototype,"getContext").mockReturnValue({fillRect:vi.fn(),fillStyle:""} as never);
  Object.defineProperty(URL,"createObjectURL",{configurable:true,value:vi.fn(()=>"blob:test")});
  Object.defineProperty(URL,"revokeObjectURL",{configurable:true,value:vi.fn()});
  const api = installApi({"/recorded-channels":{body:[channel]},"POST /recorded-channels/analyze":{body:result}});
  renderRoute("/workspace/channel-analysis");
  await screen.findByRole("option",{name:"Blue 1"});
  await userEvent.click(screen.getByRole("button",{name:"开始分析"}));
  await screen.findByRole("heading",{name:"时变冲激响应"});
  expect(screen.queryByLabelText("选择数据文件")).toBeNull();
  expect(api.mock.calls.some(([p])=>String(p).includes("/file-experiments") || String(p)==="/runs")).toBe(false);
  fireEvent.change(screen.getByLabelText("起点（s）"),{target:{value:"2"}});
  expect(screen.queryByRole("heading",{name:"时变冲激响应"})).toBeNull();
  expect(screen.getByText(/设置已改变/)).toBeTruthy();
});

it("rejects malformed and nonfinite analysis grids", () => {
  expect(channelAnalysis(result)).toBe(true);
  expect(channelAnalysis({...result,power_db:[[0]]})).toBe(false);
  expect(channelAnalysis({...result,time_s:[NaN,1]})).toBe(false);
});

it("shows an actionable coverage error without opening technical details and preserves inputs", async () => {
  installApi({"/recorded-channels":{body:[channel]},"POST /recorded-channels/analyze":{
    status:400,body:{error:{code:"AnalysisCoverage",message:"所选区间超出 52.265 秒的信道记录，请缩短分析时长。"}}}});
  renderRoute("/workspace/channel-analysis");
  await screen.findByRole("option",{name:"Blue 1"});
  fireEvent.change(screen.getByLabelText("起点（s）"),{target:{value:"100"}});
  await userEvent.click(screen.getByRole("button",{name:"开始分析"}));
  const alert=await screen.findByRole("alert");
  expect(alert.querySelector(":scope > span")?.textContent).toContain("请缩短分析时长");
  expect((screen.getByLabelText("起点（s）") as HTMLInputElement).value).toBe("100");
});

it("offers direct text and a deterministic raster through the same upload path", async () => {
  const api = installApi({"/file-experiments/resources":{body:{channels:[],noise:[],noise_pairing:{},max_file_bytes:65536,max_channels:8}},
    "/file-experiments":{body:[]},"POST /file-experiments/inputs?name=%E6%96%87%E5%AD%97%E6%B5%8B%E8%AF%95.txt":{body:{sha256:"a".repeat(64),bytes:3,filename:"文字测试.txt"}}});
  renderRoute("/workspace/channel-test");
  await userEvent.click(screen.getByRole("button",{name:"输入文字"}));
  fireEvent.change(screen.getByLabelText("待发送文字"),{target:{value:"abc"}});
  await userEvent.click(screen.getByRole("button",{name:"使用这段文字"}));
  await waitFor(()=>expect(api.mock.calls.some(([p])=>String(p).includes("/inputs?"))).toBe(true));
  const image = sampleImageFile();
  expect(image.size).toBe(3126); expect(image.type).toBe("image/bmp");
  expect(screen.getByRole("link",{name:/信道分析/})).toBeTruthy();
});
