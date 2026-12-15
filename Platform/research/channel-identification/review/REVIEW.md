# 信道辨识证据入口

## G0 工程基线

- [工具与五项原有回归](../environment/baseline.txt) 和 [输入登记](../environment/input.sha256)。本次仅验证独立研究入口。
- [入口合同](../../../contracts/include/ns3_factory/contracts/channel.hpp) 的 IChannelFieldProvider::Query 接收发送标识、收发节点、时刻、频带、位置。 [TransmissionExecutor](../../../runtime/internal/transmission_executor.hpp) 先发射再枚举接收者。[装配](../../../application/internal/acceptance_run_executor.hpp) 使用 WaveformExecutionOptions、TransmissionWaveformStore 和独立 Tx/Rx。
- [离线到达归一化](../../../environment/internal/import/bellhop_raw_arrival_normalizer.hpp) 和 [几何查询](../../../environment/internal/acoustic_field_channel_provider.hpp) 负责绝对首达与相对路径。 [静态外部 CIR](../../../adapters/internal/external_cir_channel_provider.hpp) 已支持 format_version=1、snapshot_receiver_delay、IQ 交错、cir_origin_delay_ns 和显式 sender_node_id/receiver_bindings，单快照可用。载频延时相位在适配器预补偿，在 [波形卷积](../../../phy/internal/channel_processor.hpp) 扣回，不重复施加 TL。噪声见 [noise_generator](../../../phy/internal/noise_generator.hpp) 和 [waveform_pipeline](../../../phy/internal/waveform_pipeline.hpp)。
- [官方时变导入](../../../adapters/tools/import_recorded_channel.py)、[资源冻结](../../../backend/src/ns3_factory_backend/recorded_channels.py)、[运行回放](../../../phy/internal/recorded_waveform_channel.hpp) 属于另一条记录信道路径。静态诊断不更改 v4/v5，不声称可替代官方时变回放。 [原始定义](../../../worker/internal/simulation_worker.hpp) 由 Worker 读取。遵循 ADR-0001、0003、0004、0006、0011、0013、0017。

## G1 来源与配对

[官方入口和核对依据](../reference/sources.md) · [文件清单](../datasets/manifest.csv) · [候选配对](../datasets/pairings.csv)。UNKNOWN 保持未知，不将日程或同海试推作配对。[G2 预注册](../configs/known.json) 中固定首达触发，独立参考与实测辨识分离。

## G2 已知参考

- [原始程序](../reference/pretest/run_pretest.py) 及 [原表](../reference/pretest/metrics.csv) 来自交接包，包内 14 项 SHA256 全部通过。[复算](../results/pretest/check.json) 按 SNR、种子、方法逐项核对 50 行，两字段最大绝对差 4.06×10⁻¹³ dB 以内。合成五径的 20 dB 正则化中位数为带内 −33.784 dB、独立下扫频 −33.172 dB。
- [G2 实际配置和片段](../results/known/run.json) · [计算程序](../scripts/known.py) · [全部 75 行](../results/known/metrics.csv) · [BELLHOP 身份](../results/known/engine.json)。5 m 恒深、原 WOA23 代理剖面、底质与 4001 波束，收发均取 2 m，水平 60 m。冻结幅度为线性声压比，时延按正数四舍五入至 ns。首达 39059162 ns，17 条路径，最大相对时延 7884145 ns。按平台约定，以幅度乘 exp(2πfc Im τ)，相位取原相位减 2πfc 相对时延，按相邻采样点线性分配。仅已知参考采用首达触发。
- [五频核验](../results/known/frequency_checks.csv) 的 direct 来自独立 23–27 kHz 五个频点到达计算，static 从 25 kHz 连续路径推得，二者最大复差小于 7×10⁻¹⁶。平台 8 kHz 离散网格与连续路径仍有差异，27 kHz 复差 0.01404。反演评分针对平台离散响应，不推广为连续海域精度。
- 训练上扫频覆盖 5.2 kHz，评分取 ±2 kHz（8192 点 FFT），完整线性卷积接收窗内加一次复高斯噪声。误差为 10 log10(误差能量/参考能量)，不补拟合增益、时移或相位。匹配滤波、SVD 普通 LS、增广 QR 正则化共用同一噪声。正则项为 0.005 倍训练能量。独立下扫频和新 BFSK 无噪参考仅评分。[防泄漏测试](../tests/test_known.py) 禁止求解器读取真值和留出波形。
- 20 dB 正则化五种子中位数，带内 −36.694、下扫频 −36.585、BFSK −38.015、抽头 −12.688 dB。普通 LS 带内 −37.337 dB 但 BFSK +26.849 dB、抽头 +65.451 dB，训练带外病态放大值得保留。建议线仅用于原预检。各档复用五组噪声方向，不视为 25 个独立种子。
- [图源](../scripts/figures.py) 从 [训练](../results/known/train.csv)、[下扫频](../results/known/down.csv)、[BFSK](../results/known/bfsk.csv)、[复抽头](../results/known/cir.csv) 与全表生成 [波形](../results/figures/waveforms.svg)、[CIR、PDP 与频响](../results/figures/response.svg)、[预测残差](../results/figures/prediction.svg)、[全分布](../results/figures/sweep.svg)。单次图统一 20 dB、20261215。散点仅横向错开辨识，折线为中位数。所有 SVG 同名 PNG 均为 168 mm、900 dpi。

## G3 数据不足

[周期 01](../results/public/cycle01.log) · [周期 14](../results/public/cycle14.log) · [相关入口](../scripts/pair_lf.py) · [官方脚本入口](../reference/run_official.m)。有数据后先检查原文件头和时间戳，再执行相关入口。相关峰是候选定位，0 基半开样点区间，保留两侧各 0.5 秒。幅度尺度为 PCM 满量程分数。不能直接等同首达或训练段，不使用 Green 序号作配对。官方脚本须在专项根目录用 MATLAB 调用，依赖已固定版本及第 1 轮 WAV。

未执行的必要工作包括核对增益与时标、重复脉冲独立切分、下变频与漂移估计、同段官方和自主 CIR 的相干与 PDP 比较及留出实收误差。无实测图或实测资产，不将下游仿真算入此关。

## G4 仿真资源

[发布命令](../scripts/publish.py) · [原生加载测试](../integration/check_fir.cpp) · [往返核对](../results/publication/native.csv) · [既有 Blue 校验](../results/publication/blue.log) · [估计资源](../assets/ci-5m-60m-estimate/1/provenance.json) · [参考资源](../assets/ci-5m-60m-reference/1/provenance.json)。

- 外部描述文件 external.json 与 IQ 小端双精度二进制由原适配器实际读回。静态单快照的 snapshot_rate_hz=1 仅满足 v1 正数要求，fs_time_hz 为空。来源、几何、首达依据、训练区间和版本由 provenance.json 独立核对。全程无设备补偿和归一化。
- 时延网格由 8 kHz 细化至 16 kHz，离散冲激间插入一格零，保持相同物理延时和系数，不将其用作接收音频插值。在 ±2 kHz 取 1001 点比较复频响。参考和估计相对 L2 均小于 7×10⁻¹⁵。−300 dB 为显示下限。首达一致，参考网格活跃尾 8 ms，估计 15.875 ms，未将前者截给后者。
- 反向、未绑定接收者、6 kHz 查询和超带宽被单资源拒绝。元数据、参考面、时间、二进制破坏均被拒绝。仅适用于 [本轮冻结条件](../configs/binding.json)，G5 只替换 N1→N0，其余由原几何模型提供。每组一次闭周期，避免跨轮融合。BFSK 是既有接收机的专项复用测试，未改正式 OSDM 案例。
