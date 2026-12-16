#include <cstdlib>
#include <filesystem>
#include <iostream>
#include <string>
#include <string_view>
#include <utility>

#include <ns3_factory/worker/codec/json_codec.hpp>
#include <ns3_factory/worker/protocol.hpp>

#include "adapter/identified_samples.hpp"
#include "adapter/json_line_message_sink.hpp"
#include "adapter/authored_run_definition.hpp"
#include "adapter/bearing_evidence_archive.hpp"
#include "adapter/algorithm_catalog.hpp"
#include "adapter/planning_evidence_archive.hpp"
#include "internal/environment_asset_repository.hpp"
#include "internal/simulation_worker.hpp"

namespace {

using namespace ns3_factory;

auto ProtocolFailure(std::string_view message) -> int {
  std::cerr << "platform_sim_worker protocol failure: " << message << '\n';
  return static_cast<int>(worker::WorkerExitCode::kProtocolFailure);
}

auto ReadBoundedCommandLine() -> contracts::Result<std::string> {
  std::string line;
  line.reserve(4096U);
  char character{};
  while(std::cin.get(character)) {
    if(character == '\n') return line;
    if(character == '\r') continue;
    if(line.size() == worker::codec::kMaximumInputLineBytes) {
      return std::unexpected(
          contracts::Error{contracts::ErrorCode::kInvalidArgument,
                           "StartRunCommand exceeds maximum line bytes"});
    }
    line.push_back(character);
  }
  if(!line.empty()) return line;
  return std::unexpected(
      contracts::Error{contracts::ErrorCode::kInvalidArgument,
                       "StartRunCommand input ended before one frame"});
}

auto EmitProtocolFailure(const contracts::Error& error) -> int {
  worker::adapter::JsonLineWorkerMessageSink output{std::cout};
  (void)output.Emit(worker::WorkerFailed{
      std::nullopt,
      worker::WorkerFailureCategory::kProtocol,
      error,
      std::nullopt});
  return ProtocolFailure(error.message);
}

auto RunWireWorker(const std::filesystem::path& repository_root) -> int {
  auto line = ReadBoundedCommandLine();
  if(!line) return EmitProtocolFailure(line.error());
  auto command = worker::codec::DecodeStartRunCommand(*line);
  if(!command) return EmitProtocolFailure(command.error());
  auto asset_id = environment::internal::EnvironmentAssetId::Create(
      command->environment.asset_id);
  if(!asset_id) return EmitProtocolFailure(asset_id.error());
  auto environments =
      environment::internal::EnvironmentAssetRepository::Open(
          repository_root);
  if(!environments) {
    worker::adapter::JsonLineWorkerMessageSink output{std::cout};
    const auto emitted = output.Emit(worker::WorkerFailed{
        command->run_id,
        worker::WorkerFailureCategory::kComposition,
        environments.error(),
        std::nullopt});
    if(!emitted) return ProtocolFailure(emitted.error().message);
    return static_cast<int>(worker::WorkerExitCode::kExecutionFailure);
  }
  worker::internal::RunExecutionRequest request{
      command->run_id,
      command->scenario_id,
      command->experiment_id,
      command->definition_version,
      command->environment,
      command->profile,
      command->simulation_cycle_count,
      command->quality_mode,
      command->equivalent_noise_power_db_re_1upa2,
      command->deterministic_seed,
      command->physical_layer,
      command->waveform_modulation,
      command->waveform_noise,
      command->waveform_noise_psd_db_re_1upa2_per_hz};
  std::optional<worker::internal::RunExecutionDefinition> authored;
  if(command->authored_definition_path) {
    if(std::filesystem::path{*command->authored_definition_path}.filename() !=
       *command->authored_definition_sha256 + ".json") {
      return EmitProtocolFailure(contracts::Error{
          contracts::ErrorCode::kFailedPrecondition,
          "Authored definition path does not match its captured SHA256 identity"});
    }
    auto loaded = worker::adapter::LoadAuthoredRunDefinition(
        *command->authored_definition_path, request);
    if(!loaded) {
      worker::adapter::JsonLineWorkerMessageSink output{std::cout};
      (void)output.Emit(worker::WorkerFailed{command->run_id,
          worker::WorkerFailureCategory::kComposition, loaded.error(), std::nullopt});
      return static_cast<int>(worker::WorkerExitCode::kExecutionFailure);
    }
    authored.emplace(std::move(*loaded));
  }
  worker::adapter::JsonLineWorkerMessageSink output{std::cout};
  worker::adapter::PlanningEvidenceArchive planning_evidence;
  worker::internal::SimulationWorker simulation_worker{*environments,&planning_evidence};
  std::optional<worker::adapter::BearingEvidenceArchive> evidence;
  if(const auto* capture = std::getenv("PLATFORM_BEARING_EVIDENCE");
     capture && std::string_view{capture} == "1" && command->authored_definition_path) {
    const auto* diagnostics = std::getenv("PLATFORM_GEOMETRY_RX_DIAGNOSTICS");
    evidence.emplace(diagnostics && std::string_view{diagnostics} == "1");
  }
  const auto executed = simulation_worker.Run(request, output, std::move(authored),
      evidence ? &*evidence : nullptr, evidence ? &*evidence : nullptr);
  if(command->authored_definition_path) {
    const auto workspace = std::filesystem::path{*command->authored_definition_path}.parent_path().parent_path();
    const auto directory = workspace / "planning-evidence" / command->run_id.value();
    const auto saved=planning_evidence.Write(directory);
    if(!saved) std::cerr << saved.error().message << '\n';
    if(executed && evidence && simulation_worker.last_execution()) {
      try {
        evidence->Write(workspace / "bearing-evidence", *command->authored_definition_sha256,
                        *simulation_worker.last_execution());
      } catch(const std::exception& error) {
        std::cerr << "Bearing evidence could not be archived: " << error.what() << '\n';
      }
    }
  }
  if(!executed) {
    std::cerr << "platform_sim_worker execution/bridge failure: "
              << executed.error().message << '\n';
    return static_cast<int>(worker::WorkerExitCode::kExecutionFailure);
  }
  return static_cast<int>(worker::WorkerExitCode::kCompleted);
}

}  // namespace

auto main(int argc, char** argv) -> int {
  if (argc == 2 && std::string_view{argv[1]} == "--check-identified-cir") {
    try {
      auto input = ReadBoundedCommandLine();
      if (!input) return ProtocolFailure("missing identified samples");
      auto doc = nlohmann::json::parse(*input);
      const auto channel = worker::adapter::LoadIdentified(doc.at("response"), doc.at("iq"),
          contracts::NodeId{1}, contracts::NodeId{0}, 0);
      const auto& d = channel.descriptor();
      std::cout << nlohmann::json{{"delay_grid_hz", d.delay_sample_rate_hz},
          {"center_frequency_hz", d.center_frequency_hz}, {"bandwidth_hz", d.bandwidth_hz},
          {"tap_count", d.delay_bin_count}, {"verified_sha256", doc["response"]["taps"]["sha256"]}};
      return 0;
    } catch (const std::exception& e) { return ProtocolFailure(e.what()); }
  }
  if(argc==2 && std::string_view{argv[1]}=="--freeze-bearing-inputs") {
    // Offline source computation: no environment query, Run admission or ns-3
    // scheduler is created. Reuses the exact production report encoder.
    try {
      auto line=ReadBoundedCommandLine();
      if(!line)return ProtocolFailure(line.error().message);
      auto c=worker::codec::DecodeStartRunCommand(*line);
      if(!c || !c->authored_definition_path)return ProtocolFailure("Missing authored command for bearing freeze");
      worker::internal::RunExecutionRequest request{
        c->run_id,c->scenario_id,c->experiment_id,c->definition_version,c->environment,c->profile,
        c->simulation_cycle_count,c->quality_mode,c->equivalent_noise_power_db_re_1upa2,
        c->deterministic_seed,c->physical_layer,c->waveform_modulation,c->waveform_noise,
        c->waveform_noise_psd_db_re_1upa2_per_hz};
      auto definition=worker::adapter::LoadAuthoredRunDefinition(*c->authored_definition_path,request);
      if(!definition)return ProtocolFailure(definition.error().message);
      auto inputs=worker::adapter::BuildFrozenBearingInputs(*definition);
      if(!inputs)return ProtocolFailure(inputs.error().message);
      std::cout<<worker::adapter::BearingInputJson(*inputs,*definition->experiment.planning()->fusion_receiver_node_id).dump()<<'\n';
      return 0;
    } catch(const std::exception& error) { return ProtocolFailure(error.what()); }
  }
  if(argc==3 && std::string_view{argv[1]}=="--replay-planning-context") {
    try {
      const auto path=std::filesystem::path{argv[2]};
      if(std::filesystem::file_size(path)>8U*1024U*1024U) return ProtocolFailure("Replay export exceeds 8 MiB deployment limit");
      std::ifstream input{path};input.exceptions(std::ios::badbit|std::ios::failbit);
      auto result=worker::adapter::ReplayPlanningEvidence(nlohmann::json::parse(input));
      if(!result) return ProtocolFailure(result.error().message);
      std::cout << result->dump() << '\n';return 0;
    } catch(const std::exception& error) { return ProtocolFailure(error.what()); }
  }
  if(argc == 2 && std::string_view{argv[1]} == "--algorithm-catalog") {
    std::cout << worker::adapter::AlgorithmCatalogJson().dump() << '\n';
    return 0;
  }
  if(argc == 2) {
    return RunWireWorker(std::filesystem::path{argv[1]});
  }
  if(argc != 5) {
    return ProtocolFailure(
        "expected <repository-root> <environment-asset-id> <run-id> "
        "<pass|verdict-fail>");
  }
  const auto mode = std::string_view{argv[4]};
  if(mode != "pass" && mode != "verdict-fail") {
    return ProtocolFailure("unsupported worker mode");
  }
  auto environments =
      environment::internal::EnvironmentAssetRepository::Open(
          std::filesystem::path{argv[1]});
  auto run_id = application::RunId::Create(argv[3]);
  auto scenario_id =
      application::ScenarioId::Create("worker-acceptance4-scenario");
  auto experiment_id =
      application::ExperimentId::Create("worker-acceptance4-experiment");
  if(!environments || !run_id || !scenario_id || !experiment_id) {
    return ProtocolFailure("worker input validation failed");
  }
  worker::internal::RunExecutionRequest request{
      std::move(*run_id),
      std::move(*scenario_id),
      std::move(*experiment_id),
      1,
      application::EnvironmentReference{argv[2], 1},
      application::AcceptanceProfile::kAcceptance4Node,
      2,
      application::RxQualityMode::kModeledBpskAwgn,
      mode == "verdict-fail" ? 180.0 : 45.0,
      0,
      worker::PhysicalLayerImplementation::kChannel1Abstract,
      worker::WaveformModulation::kBpsk,
      worker::WaveformNoiseModel::kNone,
      0.0};
  worker::NullWorkerMessageSink output;
  worker::internal::SimulationWorker simulation_worker{*environments};
  const auto executed = simulation_worker.Run(request, output);
  if(!executed) {
    std::cerr << "platform_sim_worker execution failure: "
              << executed.error().message << '\n';
    return static_cast<int>(worker::WorkerExitCode::kExecutionFailure);
  }
  return static_cast<int>(worker::WorkerExitCode::kCompleted);
}
