# 信道辨识证据入口

## G0 工程基线

- [工具与五项原有回归](../environment/baseline.txt) 和 [输入登记](../environment/input.sha256)。本次仅验证独立研究入口。
- [入口合同](../../../contracts/include/ns3_factory/contracts/channel.hpp) 的 IChannelFieldProvider::Query 接收发送标识、收发节点、时刻、频带、位置。 [TransmissionExecutor](../../../runtime/internal/transmission_executor.hpp) 先发射再枚举接收者。[装配](../../../application/internal/acceptance_run_executor.hpp) 使用 WaveformExecutionOptions、TransmissionWaveformStore 和独立 Tx/Rx。
- [离线到达归一化](../../../environment/internal/import/bellhop_raw_arrival_normalizer.hpp) 和 [几何查询](../../../environment/internal/acoustic_field_channel_provider.hpp) 负责绝对首达与相对路径。 [静态外部 CIR](../../../adapters/internal/external_cir_channel_provider.hpp) 已支持 format_version=1、snapshot_receiver_delay、IQ 交错、cir_origin_delay_ns 和显式 sender_node_id/receiver_bindings，单快照可用。载频延时相位在适配器预补偿，在 [波形卷积](../../../phy/internal/channel_processor.hpp) 扣回，不重复施加 TL。噪声见 [noise_generator](../../../phy/internal/noise_generator.hpp) 和 [waveform_pipeline](../../../phy/internal/waveform_pipeline.hpp)。
- [官方时变导入](../../../adapters/tools/import_recorded_channel.py)、[资源冻结](../../../backend/src/ns3_factory_backend/recorded_channels.py)、[运行回放](../../../phy/internal/recorded_waveform_channel.hpp) 属于另一条记录信道路径。静态诊断不更改 v4/v5，不声称可替代官方时变回放。 [原始定义](../../../worker/internal/simulation_worker.hpp) 由 Worker 读取。遵循 ADR-0001、0003、0004、0006、0011、0013、0017。

## G1 来源与配对

[官方入口和核对依据](../reference/sources.md) · [文件清单](../datasets/manifest.csv) · [候选配对](../datasets/pairings.csv)。UNKNOWN 保持未知，不将日程或同海试推作配对。[G2 预注册](../configs/known.json) 中固定首达触发，独立参考与实测辨识分离。
