platform_add_interface_module(assembly)

target_link_libraries(
  platform_assembly
  INTERFACE
    Platform::contracts
    Platform::trajectory
    Platform::environment
    Platform::kernel
    Platform::planning
    Platform::phy
    Platform::runtime
    Platform::structure
)

if(BUILD_TESTING AND PLATFORM_NS3_AVAILABLE)
  add_executable(platform_assembly_flow_runtime_test tests/flow_runtime_test.cpp)
  target_include_directories(platform_assembly_flow_runtime_test PRIVATE
    "${PROJECT_SOURCE_DIR}/assembly" "${PROJECT_SOURCE_DIR}/kernel"
    "${PROJECT_SOURCE_DIR}/planning" "${PROJECT_SOURCE_DIR}/runtime" "${PROJECT_SOURCE_DIR}/structure")
  target_link_libraries(platform_assembly_flow_runtime_test PRIVATE Platform::assembly)
  add_test(NAME platform_assembly_flow_runtime_test COMMAND platform_assembly_flow_runtime_test)
endif()

if(BUILD_TESTING)
  add_executable(platform_assembly_file_transfer_test tests/file_transfer_test.cpp)
  target_include_directories(platform_assembly_file_transfer_test PRIVATE "${PROJECT_SOURCE_DIR}/assembly")
  target_link_libraries(platform_assembly_file_transfer_test PRIVATE Platform::assembly)
  add_test(NAME platform_assembly_file_transfer_test COMMAND platform_assembly_file_transfer_test)
  add_executable(
    platform_assembly_channel2_feature_link_test
    tests/channel2_feature_link_test.cpp
  )
  target_include_directories(
    platform_assembly_channel2_feature_link_test
    PRIVATE "${PROJECT_SOURCE_DIR}/assembly" "${PROJECT_SOURCE_DIR}/environment" "${PROJECT_SOURCE_DIR}/phy"
  )
  target_link_libraries(
    platform_assembly_channel2_feature_link_test PRIVATE Platform::assembly
  )
  target_compile_definitions(
    platform_assembly_channel2_feature_link_test
    PRIVATE PLATFORM_REFERENCE_ENVIRONMENT_ASSET_ROOT="${PROJECT_SOURCE_DIR}/environment/assets/reference_shallow_water_v1"
  )
  add_test(
    NAME platform_assembly_channel2_feature_link_test
    COMMAND platform_assembly_channel2_feature_link_test
  )

  add_executable(
    platform_assembly_acceptance_run_report_test
    tests/acceptance_run_report_test.cpp
  )
  target_include_directories(
    platform_assembly_acceptance_run_report_test
    PRIVATE
      "${PROJECT_SOURCE_DIR}/assembly"
      "${PROJECT_SOURCE_DIR}/environment"
      "${PROJECT_SOURCE_DIR}/phy"
  )
  target_link_libraries(
    platform_assembly_acceptance_run_report_test
    PRIVATE Platform::assembly
  )
  add_test(
    NAME platform_assembly_acceptance_run_report_test
    COMMAND platform_assembly_acceptance_run_report_test
  )

  add_executable(
    platform_assembly_acceptance_feature_test
    tests/acceptance_feature_test.cpp
  )
  target_include_directories(
    platform_assembly_acceptance_feature_test
    PRIVATE "${PROJECT_SOURCE_DIR}/assembly"
  )
  target_link_libraries(
    platform_assembly_acceptance_feature_test
    PRIVATE Platform::assembly
  )
  add_test(
    NAME platform_assembly_acceptance_feature_test
    COMMAND platform_assembly_acceptance_feature_test
  )

  add_executable(
    platform_assembly_applied_mac_schedule_test
    tests/applied_mac_schedule_test.cpp
  )
  target_include_directories(
    platform_assembly_applied_mac_schedule_test
    PRIVATE "${PROJECT_SOURCE_DIR}/assembly"
  )
  target_link_libraries(
    platform_assembly_applied_mac_schedule_test
    PRIVATE Platform::assembly
  )
  add_test(
    NAME platform_assembly_applied_mac_schedule_test
    COMMAND platform_assembly_applied_mac_schedule_test
  )

  add_executable(
    platform_assembly_acceptance_scenario_config_test
    tests/acceptance_scenario_config_test.cpp
  )
  target_include_directories(
    platform_assembly_acceptance_scenario_config_test
    PRIVATE
      "${PROJECT_SOURCE_DIR}/assembly"
      "${PROJECT_SOURCE_DIR}/environment"
      "${PROJECT_SOURCE_DIR}/phy"
  )
  target_link_libraries(
    platform_assembly_acceptance_scenario_config_test
    PRIVATE Platform::assembly
  )
  add_test(
    NAME platform_assembly_acceptance_scenario_config_test
    COMMAND platform_assembly_acceptance_scenario_config_test
  )
endif()

if(BUILD_TESTING AND PLATFORM_NS3_AVAILABLE)
  add_executable(platform_assembly_adaptive_runtime_test tests/adaptive_runtime_test.cpp)
  target_include_directories(platform_assembly_adaptive_runtime_test PRIVATE
    "${PROJECT_SOURCE_DIR}/assembly" "${PROJECT_SOURCE_DIR}/kernel"
    "${PROJECT_SOURCE_DIR}/planning" "${PROJECT_SOURCE_DIR}/runtime"
    "${PROJECT_SOURCE_DIR}/structure")
  target_link_libraries(platform_assembly_adaptive_runtime_test PRIVATE Platform::assembly)
  add_test(NAME platform_assembly_adaptive_runtime_test COMMAND platform_assembly_adaptive_runtime_test)

  add_executable(
    platform_assembly_ns3_gateway_multirun_test
    tests/ns3_gateway_multirun_test.cpp
  )
  target_include_directories(
    platform_assembly_ns3_gateway_multirun_test
    PRIVATE "${PROJECT_SOURCE_DIR}/kernel"
  )
  target_link_libraries(
    platform_assembly_ns3_gateway_multirun_test
    PRIVATE Platform::assembly
  )
  add_test(
    NAME platform_assembly_ns3_gateway_multirun_test
    COMMAND platform_assembly_ns3_gateway_multirun_test
  )

  add_executable(
    platform_assembly_scenario_runtime_test
    tests/scenario_runtime_test.cpp
  )
  target_include_directories(
    platform_assembly_scenario_runtime_test
    PRIVATE
      "${PROJECT_SOURCE_DIR}/assembly"
      "${PROJECT_SOURCE_DIR}/kernel"
      "${PROJECT_SOURCE_DIR}/planning"
      "${PROJECT_SOURCE_DIR}/runtime"
      "${PROJECT_SOURCE_DIR}/structure"
  )
  target_link_libraries(
    platform_assembly_scenario_runtime_test
    PRIVATE Platform::assembly
  )
  add_test(
    NAME platform_assembly_scenario_runtime_test
    COMMAND platform_assembly_scenario_runtime_test
  )
endif()
