import type { RecordedChannelDto } from "./types";

export interface AnalysisRequest {
  asset_id: string; version: 1; start_time_s: number; duration_s: number;
  probe: "None" | "Chirp" | "Tone";
}
export interface ChannelAnalysis {
  schema: "recorded-analysis-v1"; request: AnalysisRequest; resource: RecordedChannelDto;
  time_s: number[]; delay_ms: number[]; power_db: number[][]; power_delay_profile: [number, number][];
  sampled_snapshots: number; native_snapshots: number; delay_buffer_ms: number;
  has_energy: boolean; rms_delay_spread_ms: number | null; mean_delay_ms: number | null;
  scope: string; probe_notice: string;
  probe: null | {preset: string; sample_rate_hz: number; carrier_hz: number; nominal_sweep_bandwidth_hz: number;
    duration_s: number; recording_start_s: number; input_envelope: [number, number][]; output_envelope: [number, number][]};
}
const object = (v: unknown): v is Record<string, unknown> => !!v && typeof v === "object";
const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const numbers = (v: unknown): v is number[] => Array.isArray(v) && v.every(finite);
const pairs = (v: unknown) => Array.isArray(v) && v.length > 0 && v.length <= 256 && v.every(p => numbers(p) && p.length === 2);
export const channelAnalysis = (v: unknown): v is ChannelAnalysis => object(v) && v.schema === "recorded-analysis-v1" &&
  object(v.resource) && object(v.resource.manifest) && object(v.request) &&
  numbers(v.time_s) && v.time_s.length > 0 && v.time_s.length <= 96 &&
  numbers(v.delay_ms) && v.delay_ms.length > 0 && v.delay_ms.length <= 160 &&
  Array.isArray(v.power_db) && v.power_db.length === v.time_s.length &&
  v.power_db.every(row => numbers(row) && row.length === (v.delay_ms as number[]).length) && pairs(v.power_delay_profile) &&
  typeof v.has_energy === "boolean" && (v.rms_delay_spread_ms === null || finite(v.rms_delay_spread_ms)) &&
  (v.mean_delay_ms === null || finite(v.mean_delay_ms)) &&
  (v.probe === null || object(v.probe) && pairs(v.probe.input_envelope) && pairs(v.probe.output_envelope));
