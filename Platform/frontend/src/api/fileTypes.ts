import type { RecordedChannelDto, RecordedNoiseDto } from "./types";

export interface FileInput { sha256: string; bytes: number; filename: string }
export interface FileSelection { asset_id: string; version: 1; start_time_s: number; noise_asset_id: string | null }
export interface FileRequest {
  name: string; file_sha256: string; filename: string; channels: FileSelection[];
  chunk_bytes: number; modulation: "Osdm" | "Bpsk" | "Bfsk"; bit_rate_bps: number;
  relative_amplitude: number; deterministic_seed: number; request_key: string;
  modeled_delay_s: number;
  receiver_version?: 1 | 2 | 3;
}
export interface FilePlan {
  file_bytes: number; packet_count: number; frame_bytes: number; airtime_per_frame_s: number;
  cycle_s: number; duration_per_channel_s: number; channel_count: number; preset: string; notice: string;
}
export interface FileReport {
  status: "Verified" | "Incomplete" | "IntegrityFailed"; expected_frames: number; accepted_frames: number;
  missing_frames: number[]; invalid_frames: number; duplicate_frames: number; received_bytes: number;
  expected_bytes: number; received_sha256: string | null; expected_sha256: string;
}
export interface FileMetrics {
  compared_bits: number; error_bits: number; ber: number | null; crc_pass: number; crc_fail: number;
  no_decision: number; arrived_frames: number; ber_scope: string;
}
export interface FileRecord {
  created_at?: string | null; deleted?: boolean;
  group_id: string; state: string; request: Omit<FileRequest, "request_key">; plan: FilePlan; rerun_available: boolean;
  archive_failure: {message: string} | null;
  members: { member: string; run_id: string; state: string; channel: string;
    failure: {message: string} | null; report: FileReport | null; metrics: FileMetrics | null;
    noise: {mode: string; manifest?: {name: string; seed: number; amplitude_scale: number; alpha: number}};
    start_sample: string;
    receptions: {at_ns: string; transmission_id: string; disposition: string; waveform: {
      payload_bit_count: string; bit_error_count: string; crc_ok: boolean; signal_power_relative: number; noise_power_relative: number;
    } | null}[] }[];
}
export interface FileHistory {items: FileRecord[]; total: number; page: number; page_size: number; channels: {id:string; name:string}[]}
export interface FileDiagnostic {
  available: boolean; message?: string; notice?: string; bytes?: number; decided_bytes?: number;
  coverage?: {frame_index:number; start:number; end:number; state:"CrcPassed" | "CrcFailed" | "NoDecision"}[];
}
export const fileHistory = (v: unknown): v is FileHistory => object(v) && Array.isArray(v.items) && v.items.every(fileRecord) && typeof v.total === "number" && Array.isArray(v.channels);
export const fileDiagnostic = (v: unknown): v is FileDiagnostic => object(v) && typeof v.available === "boolean" && (!v.available || Array.isArray(v.coverage));
export interface FileResources {
  channels: RecordedChannelDto[]; noise: RecordedNoiseDto[]; max_file_bytes: number; max_channels: number; noise_notice: string;
  noise_pairing: Record<string, {source: string | null; asset_ids: string[]; message: string}>;
}

const object = (v: unknown): v is Record<string, unknown> => !!v && typeof v === "object" && !Array.isArray(v);
export const fileInput = (v: unknown): v is FileInput => object(v) && typeof v.sha256 === "string" && typeof v.bytes === "number" && typeof v.filename === "string";
export const filePlan = (v: unknown): v is FilePlan => object(v) && typeof v.packet_count === "number" && typeof v.duration_per_channel_s === "number";
export const fileRecord = (v: unknown): v is FileRecord => object(v) && typeof v.group_id === "string" && typeof v.state === "string" &&
  Array.isArray(v.members) && v.members.every(m => object(m) && typeof m.member === "string" && typeof m.state === "string")
  && object(v.request) && filePlan(v.plan);
export const fileResources = (v: unknown): v is FileResources => object(v) && Array.isArray(v.channels) && Array.isArray(v.noise) && typeof v.max_file_bytes === "number";
