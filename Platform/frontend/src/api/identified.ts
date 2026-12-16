import { apiClient } from "./client";
export const resource = "/channel-assets",
  source = "/channel-datasets",
  tasks = "/channel-identification/jobs";
export async function get<T>(
  path: string,
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const file = body instanceof Blob;
  const r = await fetch(
    apiClient.url(path),
    body === undefined
      ? { signal }
      : {
          method: "POST",
          signal,
          headers: {
            "content-type": file ? "application/zip" : "application/json",
          },
          body: file ? body : JSON.stringify(body),
        },
  );
  if (!r.headers.get("content-type")?.includes("json"))
    throw Error("服务版本不匹配或连接已断开");
  const d = await r.json();
  if (!r.ok)
    throw Error(d.message ?? d.detail?.message ?? d.detail ?? "请求未完成");
  return d;
}
export type Ref = { id: string; version: number; manifest_sha256: string };
export function ref({ id, version, manifest_sha256 }: Ref) {
  return { id, version, manifest_sha256 };
}
export type Data = Ref & { name: string; source: string };
type Signal = {
  sample_rate_hz: number;
  sample_count: number;
  center_frequency_hz: number;
  source_sample_range?: number[];
  unit: string;
  encoding: string;
  known_frequency_interval_hz: number[] | null;
  file: { path: string; sha256: string };
};
type Pair = {
  tx: Signal;
  rx: Signal;
  pair_id: string;
  time_reference: {
    absolute_first_arrival_ns: string | null;
    basis_note: string;
  };
};
type Context = {
  geometry: {
    tx_xyz_m: number[];
    rx_xyz_m: number[];
    environment_identity: string;
  } | null;
  snapshot_index: number | null;
  record_index: string | null;
};
export type Detail = Data & {
  manifest: {
    name: string;
    source: { title: string; license: string; uri: string };
    source_context: Context;
    notes: string;
    training: Pair;
    validation_pairs: { pair: Pair }[];
    reference_cir: unknown;
    amplitude_reference: {
      phase_reference: string;
      gain_reference: string;
      noise_convention: string;
    };
  };
};
export type Config = {
  grid: number;
  taps: number;
  method: string;
  alpha: number;
  tx_start: number;
  tx_stop: number;
  rx_start: number;
  rx_stop: number;
};
export type Task = {
  id: string;
  dataset_id: string;
  status: string;
  kind: string;
  config: Config;
  stage: string;
  name: string;
  error?: string;
  cached?: boolean;
  started: number;
  updated: number;
  result?: { dataset_id: string; reused: boolean };
};
export type NmseState = "Finite" | "ExactMatch" | "NotAvailable";
export type Quality = {
  hashes: Record<string, string>;
  training_db: number | null;
  training_state?: NmseState;
  fft: number;
  fc: number;
  band: number[] | null;
  correlation_peak: number;
  solver: { engine: string; regularization: number };
  reference: {
    band_db: number | null;
    tap_db: number | null;
    band_state?: NmseState;
    tap_state?: NmseState;
    reason?: string;
  };
  validation: {
    pair: string;
    prediction_db: number | null;
    prediction_state?: NmseState;
    reason?: string;
  }[];
};
type Report = {
  job_id: string;
  usage: { capability: string; max_reuse_duration_ns: string | null };
  response: {
    delay_grid_hz: number;
    valid_frequency_interval_hz: number[];
    absolute_first_arrival_ns: string | null;
    full_tail_ns: string;
    gain_reference: string;
    phase_reference: string;
    center_frequency_hz: number;
    taps: { tap_count: number };
  };
  reasons: string[];
  native: unknown;
  transform: {
    origin_ms: number;
    band_db: number | null;
    band_state?: NmseState;
    convolution_db: number | null;
    convolution_state?: NmseState;
  } | null;
};
export type Candidate = { report: Report; report_sha256: string };
export type Asset = Ref & {
  manifest: {
    name: string;
    source_context: Context;
    dataset: Ref;
    job_id: string;
    source_kind: string;
  };
  report: Report;
  archived: boolean;
};
export const caption = (s: string) =>
  ({
    bellhop_simulation: "BELLHOP 仿真",
    measured_cir_replay: "实测 CIR 回放",
    public_raw_measurement: "公开收发记录",
    synthetic_test_fixture: "合成测试",
  })[s] ?? s;
export const isActive = (t?: Task) =>
  ["queued", "running"].includes(t?.status ?? "");
export const available = (a: Asset) =>
  !a.archived && a.report.usage.capability === "static_propagation";
export async function binary(path: string, signal?: AbortSignal) {
  const response = await fetch(apiClient.url(path), { signal });
  if (!response.ok) throw Error("原始数据不可用");
  return response;
}
