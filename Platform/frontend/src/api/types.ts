export type DecimalString = string;
export type Lifecycle = "Created" | "Running" | "Completed" | "Failed";
export type MetricStatus = "Pass" | "Fail" | "NotEvaluated";
export type OverallStatus = "Pass" | "Fail" | "NotFullyEvaluated";

export type DraftKind = "environment" | "scenario" | "experiment";
export interface TrajectoryPointDto { time_s: number; x_m: number; y_m: number; z_m: number; pitch_rad?: number | null; yaw_rad?: number | null; u_mps?: number | null; v_mps?: number | null; w_mps?: number | null; q_radps?: number | null; r_radps?: number | null; }
export interface TrajectoryAssetDto { asset_id: string; version: number; name: string; coordinate_system: "LocalCartesianMetersZUp"; source: string; source_notice: string | null; tracks: Array<{ track_id: string; points: TrajectoryPointDto[] }>; checksum_sha256: string; }
export interface AuthoringDraftDto {
  kind: DraftKind;
  draft_id: string;
  name: string;
  payload: Record<string, unknown>;
  revision: number;
  created_at: string;
  updated_at: string;
  validation_issues: string[];
}
export interface EnvironmentBuildDto {
  build_id: string;
  draft_id: string;
  state: "Draft" | "Validating" | "Ready" | "Queued" | "Running" | "Parsing" | "Normalizing" | "ValidatingAsset" | "Completed" | "Failed";
  steps: Array<{ key: string; label: string; state: "Waiting" | "Running" | "Completed" | "Failed" }>;
  created_at: string;
  updated_at: string;
  artifact: Record<string, unknown> | null;
  failure: { code: string; message: string } | null;
}

export interface FailureDto {
  code: string;
  message: string;
}

export interface RunActionsDto {
  run_id: string;
  experiment_name: string | null;
  scenario_name: string | null;
  environment_asset_id: string;
  edit: { available: boolean; experiment_draft_id: string | null; captured_revision: number | null;
    current_revision: number | null; scenario_draft_id: string | null; captured_scenario_revision: number | null;
    current_scenario_revision: number | null; reason: string | null };
  rerun: { available: boolean; reason: string | null };
  timing: { minimum_airtime_ns: string; guard_interval_ns: string; minimum_slot_duration_ns: string;
    configured_slot_duration_ns: string; slot_contains_airtime_and_guard: boolean; explanation: string } | null;
}

export interface AxisDto {
  unit: "Hz" | "m";
  count: DecimalString;
  minimum: number;
  maximum: number;
}

export interface EnvironmentDto {
  environment_asset_id: string;
  format: string;
  package_format_version: DecimalString;
  asset_format_version: DecimalString;
  provenance: {
    producer: string;
    created_by_build_version: string;
    source_description: string;
    raw_source_logical_name: string;
    normalization_policy_version: string;
  };
  coordinate_frame: { surface_z_meters: number; vertical_axis: string };
  axes: {
    frequency: AxisDto;
    source_depth: AxisDto;
    receiver_depth: AxisDto;
    horizontal_range: AxisDto;
  };
  cell_count: DecimalString;
  signal_cell_count: DecimalString;
  no_arrival_cell_count: DecimalString;
  payload_bytes: DecimalString;
  checksum: { algorithm: string; value: string };
  validation_state: "Valid";
}

export interface ScenarioDto {
  spatial_domain?: SceneSpatialDomain | null;
  scenario_id: string;
  version: DecimalString;
  name: string;
  nodes: Array<{
    node_id: DecimalString;
    can_transmit: boolean;
    can_receive: boolean;
    duplex_mode: string;
    initial_position: {
      x_meters: number;
      y_meters: number;
      z_meters: number;
    };
    initial_velocity: {
      x_meters_per_second: number;
      y_meters_per_second: number;
      z_meters_per_second: number;
    };
  }>;
  environment: {
    environment_asset_id: string;
    asset_format_version: DecimalString;
  };
  mobility: { model: string };
  fusion_center_node_id: DecimalString | null;
}

export interface SceneSpatialDomain {
  model: "ProfileExtrusion";
  x_min_m: number; x_max_m: number; y_min_m: number; y_max_m: number;
  surface_clearance_m: number; bottom_clearance_m: number;
}

export interface StaticChannel {
  asset_id: string; version: number; state: "Published" | "Available" | "Invalid";
  solver: string; tail_ms: number;
}
export interface StaticBinding {
  asset_id: string; version: number; sender: number; receiver: number; extra_loss_db: number;
}

export interface ExperimentDto {
  identified_channel?: import("../features/identification/Binding").Frozen | null;
  static_channel?: StaticBinding | null;
  execution_mode?: "PlanningV1";
  planning_cycle_duration_ns?: DecimalString;
  adaptive_tdma?: { safety_margin_ns: DecimalString } | null;
  mac_algorithm?: import("../domain/algorithms").AlgorithmSelection & { worker_sha256?: string } | null;
  flows?: CommunicationFlowDto[];
  fusion_receiver_node_id?: DecimalString | null;
  experiment_id: string;
  version: DecimalString;
  name: string;
  scenario: { scenario_id: string; version: DecimalString };
  routing: { mode: string };
  mac: {
    mode: string;
    slot_duration_ns: DecimalString | null;
    guard_interval_ns: DecimalString | null;
  };
  phy: {
    physical_layer?: "Channel1Abstract" | "Channel2Waveform" | "Channel3Recorded";
    waveform_modulation?: string;
    waveform_noise?: string;
    waveform_noise_psd_db_re_1upa2_per_hz?: number;
    bit_rate_bits_per_second: DecimalString;
    center_frequency_hz: number;
    occupied_bandwidth_hz: number;
    source_level_db_re_1upa_at_1m: number;
    equivalent_noise_power_db_re_1upa2: number;
    rx_quality_mode: "None" | "ModeledBpskAwgn";
  };
  fusion: {
    workload: string;
    target_reference?: { x_meters: number; y_meters: number } | null;
    acceptance_profile: string | null;
    minimum_bearing_points: DecimalString;
    maximum_fusion_period_ns: DecimalString;
    maximum_ber: number;
  };
  network_update_interval_cycles: DecimalString;
  simulation_cycle_count: DecimalString;
  deterministic_seed: DecimalString;
}

export interface RunDefinitionContextDto {
  run_id: string;
  source: "AuthoredDefinition" | "Preset";
  definition_sha256: string | null;
  scenario: ScenarioDto & { trajectory_bindings?: Array<{ node_id: string; asset_id: string; version: string; track_id: string }> };
  experiment: ExperimentDto;
  execution: Record<string, unknown>;
  limitations: string[];
  recorded_channel?: RecordedChannelConfig;
  recorded_proxy?: RecordedProxyResolved;
}

export interface ProxyNode { node_id: string; can_transmit: boolean; can_receive: boolean }
export interface ProxySample {
  asset_id: string; version: 1; start_sample: string; modeled_reference_delay_ns: string; relative_amplitude: number;
}
export interface ProxyBindings {
  schema: "ns3-factory-recorded-proxy-bindings-v1";
  nodes: ProxyNode[]; allocation: "Explicit" | "GlobalSame" | "GlobalPool"; samples: ProxySample[];
  overrides: { tx_id: string; rx_id: string; sample: ProxySample }[];
  receiver_noise: { rx_id: string; mode: "None" | "ContinuousLibrary"; asset_id?: string; version?: 1 }[];
  carrier_hz: number; baseband_rate_hz: number; occupied_bandwidth_hz: number; duration_ns: string;
  transmitter_modulations?: { node_id: string; modulation: "Bpsk" | "Bfsk" | "Osdm" }[];
}
export interface RecordedProxyResolved {
  nodes: ProxyNode[];
  resolved_links: (ProxySample & RecordedChannelDto & { tx_id: string; rx_id: string; origin: string; evidence: string })[];
  rx_noise: { rx_id: string; mode: string; manifest?: Record<string, unknown> }[];
  transmitter_modulations?: { node_id: string; modulation: "Bpsk" | "Bfsk" | "Osdm" }[];
  receiver_clock?: { baseband_rate_hz: number; passband_rate_hz: number; carrier_hz: number; oscillator: string };
  assumptions: { real_joint_multitransmitter_measured: false; geometry_drives_channel: false; link_temporal_relation: string };
}
export interface RecordedChannelDto {
  manifest_sha256: string;
  manifest: {
    asset_id: string; version: number; name: string; source_sha256: string;
    citation: string; license: string; fc: number; usable_bandwidth_hz: number;
    fs_delay: number; fs_time: number; duration_s: number;
    element: number; axis_kind: string; reference_revision: string;
    [key: string]: unknown;
  };
}
export interface RecordedChannelConfig extends RecordedChannelDto {
  transmitter_node_id: string; receiver_node_id: string; start_sample: string;
  modeled_reference_delay_ns: string; relative_amplitude: number;
  noise: { mode: string; [key: string]: unknown };
}
export interface RecordedNoiseDto {
  manifest_sha256: string;
  manifest: { asset_id: string; version: number; name: string; seed: number;
    alpha: number; amplitude_scale: number; sample_rate_hz: number; shape: number[];
    center_frequency_hz: number; bandwidth_hz: number; elements: number[] };
}

export interface CommunicationFlowDto {
  flow_id?: DecimalString | null;
  source_node_id: DecimalString;
  destination_node_id: DecimalString;
  packets_per_cycle: number;
}

export interface RunDto {
  run_id: string;
  experiment_id: string;
  experiment_version: DecimalString;
  scenario_id: string;
  scenario_version: DecimalString;
  environment_asset_id: string;
  environment_format_version: DecimalString;
  lifecycle: Lifecycle;
  simulation_started_at_ns: DecimalString | null;
  simulation_ended_at_ns: DecimalString | null;
  final_snapshot_version: DecimalString | null;
  event_stream_complete: boolean | null;
  failure: FailureDto | null;
}

export interface RunSummaryDto {
  created_at?: string | null;
  history_error?: string | null;
  catalog_sequence: DecimalString;
  run_id: string;
  experiment_id: string;
  experiment_version: DecimalString;
  scenario_id: string;
  scenario_version: DecimalString;
  environment_asset_id: string;
  environment_format_version: DecimalString;
  lifecycle: Lifecycle;
  event_stream_complete: boolean | null;
  result_available: boolean;
  failure: FailureDto | null;
}

export interface AcceptanceReportDto {
  network_node_count: MetricStatus;
  communication_rate: MetricStatus;
  bit_error_rate: MetricStatus;
  feature_level_fusion: MetricStatus;
  bearing_point_count: MetricStatus;
  fusion_period: MetricStatus;
  overall: OverallStatus;
  evaluated_target_receptions: DecimalString;
  missing_ber_evidence_count: DecimalString;
  maximum_ber: number | null;
  mean_ber: number | null;
  required_maximum_ber: number;
  minimum_bearing_points: DecimalString | null;
  required_minimum_bearing_points: DecimalString;
  maximum_fusion_period_ns: DecimalString | null;
  required_maximum_fusion_period_ns: DecimalString;
  ber_reason: string;
}

export interface PositionSample { node_id: DecimalString; at_ns: DecimalString; x_meters: number; y_meters: number; z_meters: number }
export interface RunVisualization {
  positions_complete: boolean;
  generated_feature_count: DecimalString;
  positions: PositionSample[];
  fusion_sources: { fusion_sequence: DecimalString; node_id: DecimalString; observation_sequence: DecimalString }[];
  waveform: { transmission_id: DecimalString; receiver_node_id: DecimalString; payload_bit_count: DecimalString; bit_error_count: DecimalString; crc_ok: boolean }[];
}

export interface RunGroupDto {
  common_snapshot?: { family?: string };
  rerun_available?: boolean;
  parent_group_id?: string | null;
  group_id: string;
  state: string;
  archived: boolean;
  common_snapshot_sha256: string;
  workload_sha256: string;
  workload: { count: string };
  archive_failure?: { code: string; message: string };
  members: Array<{
    member: "A" | "B" | "C";
    run_id: string;
    state: string;
    result: ResultDto | null;
    failure: { code: string; message: string } | null;
  }>;
}

export interface ResultDto {
  provenance?: { physical_layer?: string; [key: string]: unknown } | null;
  visualization?: RunVisualization | null;
  run_id: string;
  experiment_id: string;
  experiment_version: DecimalString;
  scenario_id: string;
  scenario_version: DecimalString;
  environment_asset_id: string;
  environment_format_version: DecimalString;
  projection: {
    simulation_started_at_ns: DecimalString;
    simulation_ended_at_ns: DecimalString;
    simulation_duration_ns: DecimalString;
    final_snapshot_version: DecimalString;
    cycle_count: DecimalString;
    node_count: DecimalString;
    transmission_count: DecimalString;
    channel_signal_count: DecimalString;
    channel_no_arrival_count: DecimalString;
    reception_count: DecimalString;
    local_delivery_count: DecimalString;
  };
  acceptance_report: AcceptanceReportDto | null;
  fusion_results: Array<{
    fusion_sequence: DecimalString;
    started_at_ns: DecimalString;
    completed_at_ns: DecimalString;
    fusion_period_ns: DecimalString;
    observation_count: DecimalString;
    estimated_target_x_meters: number;
    estimated_target_y_meters: number;
  }>;
  nodes: Array<{
    node_id: DecimalString;
    x_meters: number;
    y_meters: number;
    z_meters: number;
    is_fusion_center: boolean;
  }>;
}

export interface ResultSummaryDto {
  catalog_sequence: DecimalString;
  run_id: string;
  experiment_id: string;
  experiment_version: DecimalString;
  scenario_id: string;
  scenario_version: DecimalString;
  environment_asset_id: string;
  environment_format_version: DecimalString;
  acceptance_overall: OverallStatus | null;
  simulation_duration_ns: DecimalString;
  fusion_result_count: DecimalString;
}

export interface SystemInfoDto {
  schema_version: number;
  platform_name: string;
  platform_version: string;
  product_baseline: string;
  release_id: string;
  build_target: string;
  reference_environment_asset_id: string;
  reference_environment_checksum: string;
  build: { source_revision: string; configuration: string; cxx_standard: string };
  simulation: { engine: string; version: string; time_authority: string; scheduler_authority: string; scheduling_gateway: string };
  interfaces: { api_schema_version: string; worker_wire_schema_version: string; acceptance_evidence_schema_version: string; frontend_release: string };
  runtime_mode: string;
}

export interface AcceptanceEvidenceDto {
  schema_version: 1;
  immutable_snapshot: true;
  baseline: {
    baseline_id: "Acceptance4Node";
    baseline_version: string;
    classification: string;
    hard_requirements: {
      network_node_count_minimum: string;
      network_node_count_maximum: string;
      communication_rate_bits_per_second: string;
      maximum_bit_error_rate: number;
      feature_level_fusion_required: boolean;
      minimum_bearing_points: string;
      maximum_fusion_period_ns: string;
    };
    demo_parameters: Record<string, unknown>;
  };
  manifest: { run_id: string; system: SystemInfoDto; environment: EnvironmentDto; scenario: ScenarioDto; experiment: ExperimentDto };
  run: { run_id: string; lifecycle: Lifecycle; event_stream_complete: boolean };
  projection: ResultDto["projection"];
  acceptance_report: AcceptanceReportDto;
  fusion_results: ResultDto["fusion_results"];
  nodes: ResultDto["nodes"];
  semantics: {
    verdict_origin: "BackendAcceptanceReport";
    environment_evidence: "Reference / modeled";
    propagation_evidence: "Bellhop-derived";
    ber_evidence_source: "Modeled" | "NotEvaluated";
    ber_interpretation: string;
    no_arrival: string;
    not_decoded: string;
    aggregate_policy: string;
  };
}

export interface CycleCommitTraceDto {
  occurred_at_ns: DecimalString;
  kind: "CycleCommit";
  payload: {
    cycle_id: DecimalString;
    base_snapshot_version: DecimalString;
    committed_snapshot_version: DecimalString;
    committed_at_ns: DecimalString;
  };
}

export interface TransmissionTraceDto {
  occurred_at_ns: DecimalString;
  kind: "Transmission";
  payload: {
    transmission_id: DecimalString;
    packet_id: DecimalString;
    sender_node_id: DecimalString;
    target:
      | { type: "Unicast"; node_id: DecimalString }
      | { type: "Broadcast" };
    started_at_ns: DecimalString;
    ended_at_ns: DecimalString;
  };
}

export interface ChannelOutcomeTraceDto {
  occurred_at_ns: DecimalString;
  kind: "ChannelOutcome";
  payload: {
    transmission_id: DecimalString;
    receiver_node_id: DecimalString;
    outcome:
      | {
          type: "Signal";
          first_arrival_delay_ns: DecimalString;
          aggregate_transmission_loss_db: number;
          path_count: DecimalString;
        }
      | { type: "Recorded"; reference_delay_ns: DecimalString; receive_duration_ns: DecimalString;
          gain_reference: "Normalized"; delay_reference: "Modeled" }
      | { type: "NoArrival" };
  };
}

export interface ReceptionWaveformDto {
  payload_bit_count: DecimalString;
  bit_error_count: DecimalString;
  crc_ok: boolean;
  signal_power_upa2?: number;
  noise_power_upa2?: number;
  signal_power_relative?: number;
  noise_power_relative?: number;
}

export interface ReceptionTraceDto {
  occurred_at_ns: DecimalString;
  kind: "Reception";
  payload: {
    reception_id: DecimalString;
    transmission_id: DecimalString;
    packet_id: DecimalString;
    receiver_node_id: DecimalString;
    disposition: "NotDecoded" | "Overheard" | "LocalDelivery" | "RelayEnqueue";
    waveform?: ReceptionWaveformDto | null;
    mixture?: { signal_count: DecimalString; sample_count: DecimalString; mixture_power_relative: number; noise_power_relative: number };
    quality: {
      signal_to_noise_ratio_db: number;
      eb_n0_db: number;
      bit_error_rate: number;
      source: "Modeled" | "Measured" | "External";
    } | null;
  };
}

export interface SignalArrivalTraceDto {
  occurred_at_ns: DecimalString;
  kind: "SignalArrival";
  payload: {
    transmission_id: DecimalString;
    receiver_node_id: DecimalString;
  };
}

export interface NodePositionTraceDto {
  occurred_at_ns: DecimalString;
  kind: "NodePosition";
  payload: {
    node_id: DecimalString;
    x_meters: number;
    y_meters: number;
    z_meters: number;
  };
}

export interface FusionTraceDto {
  occurred_at_ns: DecimalString;
  kind: "Fusion";
  payload: {
    fusion_sequence: DecimalString;
    fusion_center_node_id: DecimalString;
    started_at_ns: DecimalString;
    completed_at_ns: DecimalString;
    observation_count: DecimalString;
    estimated_target_x_meters: number;
    estimated_target_y_meters: number;
  };
}

export type TraceEventDto =
  | CycleCommitTraceDto
  | TransmissionTraceDto
  | ChannelOutcomeTraceDto
  | ReceptionTraceDto
  | SignalArrivalTraceDto
  | NodePositionTraceDto
  | FusionTraceDto;

export interface RunEventDto {
  run_id: string;
  sequence: DecimalString;
  trace: TraceEventDto;
}
