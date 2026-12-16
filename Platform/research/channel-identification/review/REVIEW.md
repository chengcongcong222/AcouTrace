# 信道辨识证据入口

**第二轮 G6**　[运行和复核说明](../../channel-identification-g6/README.md) · [24 次运行](../../channel-identification-g6/results/matrix/index.csv) · [失效及累计窗口](../../channel-identification-g6/figures/accumulation.svg) · [浏览器界面](../../channel-identification-g6/results/platform/binding.png)。见文末各项证据。6 kHz Green 用于回放与反演，25 kHz 平台验证使用经校验的 BELLHOP 参考和反演资产。主服务未变更。

**首轮审阅结论**　G0 与 G2 完成。G1 已验证 Green，但缺少 SODAC 原始收发波形，G3 依赖的实测配对数为 0。G4 与 G5 完成 BELLHOP 仿真部分，未开放实测复用。详见 [阶段进度](STATUS.md)、[Green 取数与检查](#green-公开估计文件) 和 [运行汇总](../results/reuse/summary.csv)。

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

## G5 已知参考的有向复用

[冻结实验](../configs/binding.json) · [运行身份和源码摘要](../results/reuse/identity.json) · [原生装配](../integration/study.cpp) · [有向适配](../../../adapters/internal/directed_static_overlay.hpp) · [运行与重放](../scripts/run_study.py) · [负向测试](../tests/test_study.py)

1. 入口是独立编译的 ns-3.47 试验程序。使用同一平台的 ScenarioRuntime、WaveformTxPhy、WaveformRxPhy、ConfiguredTdmaMacPlanner、AcceptanceFeatureApplication。单链路为 N1 发 N0 收，混合场景为 N1 至 N5 逐个发给 N0。固定星型直达，每个配置一个完整周期。每次启动新的 ns-3 进程，同一条件再执行一次。未接入生产 Worker、主服务或验收数据库。
2. 使用 G4 预先冻结的 25 kHz 中心频率、4 kHz 业务带宽、8 kHz 复采样、100 Bd BFSK、频偏 ±500 Hz、声源级 120 dB、噪声谱级 37.61 dB 和种子 20261218。接收端加入一次 AWGN，均衡和理想相位同步关闭。每包为 15 B 特征加 4 B CRC32，占用 1.52 s。TDMA 每槽 2 s，保护 250 ms。每个物理接收者均在运行前用同一提供器核对首达、拖尾与保护期。实际到达、接收结束和时隙余量按 ns 复核。
3. 仅 N1→N0 绑定，端点坐标为 (60,0,−2) 与 (0,0,−2) m。反向和未绑定边走原几何路径。绑定边的频率、位置、持续时间和版本不符均拒绝。6 kHz 资源不可用于此场景。真实的业务帧由平台生成，训练波形只用于估计静态抽头。

| 输入 | 单链路原始记录 | 五发一收原始记录 | N1 首达后拖尾 | N1 接收完成 |
| --- | --- | --- | ---: | ---: |
| BELLHOP 原几何 | [1/1](../results/reuse/single-geometry.json) | [5/5](../results/reuse/mixed-geometry.json) | 7.884145 ms | 1.566943307 s |
| 离散参考 | [1/1](../results/reuse/single-reference.json) | [5/5](../results/reuse/mixed-reference.json) | 8 ms | 1.567059162 s |
| 正则化反演 | [1/1](../results/reuse/single-estimate.json) | [5/5](../results/reuse/mixed-estimate.json) | 15.875 ms | 1.574934162 s |

- [每组交付、CRC、BER、重跑与摘要](../results/reuse/summary.csv) 和 [全部尝试](../results/reuse/attempts.csv)。一组单链路比较 120 bit，一组混合比较 600 bit。三种输入在本批目标包均未检出错误。60 条旁听记录（disposition=2）与 18 条目标交付（3）分开计数。每份混合记录均有 25 条尝试，改变指定边后，其余 24 条的调度、接收记录与功率均和基线完全相同。不同拖尾会改变接收窗长和窗内功率均值。逐字节重跑和控制组复用不增加独立样本量。
- [独立复算](../scripts/audit_reuse.py) 按 sender、sequence 找到入选方位，按 packet 关联 CRC 通过且交付记录。将每条方位转换为直线法向量，SVD 最小二乘求交，再与平台和目标分别比较。[三组复算](../results/reuse/fusion_check.csv) 每组均有 5 个来源。首采样 0 s，最后交付 9.591121573 s，周期提交并输出 10 s。平面估计约 (36.00505, 27.00112) m，复算差约 7.1×10⁻¹⁵ m，距设定目标约 0.00517 m。此处为理想几何生成并量化的方位，不能推断实际测向精度。
- [三项一致性图](../results/figures/consistency.svg) 取 native.csv 两行的 grid_nmse_db、first_ns、tail_ns、relative_l2。[复用图](../results/figures/reuse.svg) 取 attempts.csv 的 N0 目标记录和冻结坐标。17 条连续传播路径、23 个参考非零抽头、128 个估计非零抽头属于不同表示，增多不代表真实反射路径增多。[生成脚本](../scripts/reuse_figures.py) 同步保存同名 900 dpi PNG。
- [发布](../results/console/publication.png) · [绑定](../results/console/binding.png) · [结果](../results/console/runs.png) · [按钮与截图摘要](../results/console/events.json)。[离线研究工具](../scripts/console.py) 通过 Matplotlib 按钮实际运行临时发布、校验、绑定及对照。在 Agg 画布用鼠标按下和释放事件触发，直接保存 1536×864 原生像素。六份 JSON 均与命令行归档逐字节一致。仅证明专项客户端操作，不代表主站界面或实测功能已上线。

本批覆盖静态仿真参考的最小复用闭环。无同段公开试验 TX/RX，未做 SODAC 实测反演、跨频套用或硬件在环验证。

## 补充复核

### 正则化系数

[训练内部验证脚本](../scripts/training_check.py) 只读 configs/known.json 与单次示例的 train.csv，按样点编号模 8 留出接收行，保证每折均覆盖上扫频各频段。拟合矩阵作 SVD，正则项按每折的平均列能量缩放。[五个候选的各折误差](../results/known/training_cv.csv) 中 0.0005 的误差均值最小，0.005 是最低均值加该点一倍折间标准误范围内的最大系数。0.005 沿用交接程序，早于 G2 已冻结。这是后续的独立训练内检查，未改写历史选参过程或依据留出波形重选。折间训练集重叠，标准误仅描述稳定性。

### Green 公开估计文件

[上游目录与许可](../reference/sources.md) · [断点获取](../scripts/fetch_green.py) · [文件身份](../datasets/manifest.csv) · [读取结果](../reference/green.json) · [全量数值检查](../results/public/green_scan.json) · [逐记录统计](../results/public/green.csv) · [统计程序](../scripts/green_stats.py)

- Zenodo 21287414，green.mat 版本 1，1,094,029,080 字节。官方 MD5 为 7300ba02d788a551a3b59e164bfe59fb，实际一致。SHA-256 为 0d109788bea9ff705f0ff439384f92cfe310ac8fd6ff2e74066a328fad77b6cd。原件留在本地。
- h_hat 以 HDF5 读出为 232 个快照 × 64 次重复发射 × 3600 个时延格，phi_hat 为 464000 × 64。全部 53,452,800 个复数与 29,696,000 个相位值均有限。单水听器的 element_spacing 在元数据中为 NaN，未作零间距阵列。标识 IndependentTrial 区分重复发射轴与阵元轴，不保证统计独立。
- params 指定中心 6 kHz、时延采样 9 kHz、时变采样 4.5 Hz。首末快照间隔为 231/4.5 = 51.333 s。官网标称约 52 s，执行时取可插值边界。meta.Fs 的 24 kHz 是估计文件字段，未代填原始 WAV 采样率。description 提到多个频段，当前文件只按 6 kHz 处理。没有原始轮次、R1 采集起点、共同时间基准或探测样点的逐条索引。
- 每次发射取 232 个快照的复抽头模平方均值，在完整 400 ms 网格以总能量归一化。未去噪或裁尾。全窗 RMS 时延扩展为 67.415 至 76.681 ms，中位 73.177 ms，累计能量 5% 至 95% 的时延跨度中位 214.889 ms。64 次均在第 19 格（0 基，2.111 ms）达到峰值。这是对齐后存储网格的位置，不能推断为绝对传播时间。统计包含估计噪声底，不能作为净多径长度或 MAC 时隙保证。[图](../results/figures/green.svg) 与同名 PNG 按 green_index_zero_based 绘制 rms_spread_ms、central_90_width_ms，[绘图脚本](../scripts/green_figure.py) 不读取 WAV。
- [原生导入往返](../results/public/green_roundtrip.json) 仅取预定文件索引 0，用平台 [原导入器](../../../adapters/tools/import_recorded_channel.py) 的 IndependentTrial 模式写入临时目录，逐值复核全部实部、虚部和相位，一致后释放临时文件。只检查格式与采样保真。增益为相对量，未发布到实验库，未作为自主反演结果，未与 25 kHz 业务绑定。

### 复核顺序

在未改动的专题检出中，先按 [README](../README.md) 执行 python scripts/check_evidence.py 核对 [文件摘要](artifacts.sha256)。然后可在另一独立检出执行 bash scripts/reproduce.sh。补齐 WAV 前，唯一成立的配对数为 0。所有实测估计差和海试复用性能继续留空。

## 第二轮 G6

[预先登记的比较条件](../../channel-identification-g6/configs/design.json) · [设计与运行说明](../../channel-identification-g6/README.md)。本轮按正式平台集成与实测信道驱动的回放分别取证，原 G0 至 G5 的统计范围保持不变。

### G6.1

[运行身份](../../channel-identification-g6/results/green/identity.json) · [完整指标](../../channel-identification-g6/results/green/metrics.csv) · [回放图](../../channel-identification-g6/figures/green-replay.svg)。固定快照与平台时变回放的 9 段独立下扫频预测 NMSE 中位数为 −57.071 与 −17.728 dB。后者范围 −19.046 至 −15.169 dB。时变场景用起点快照直接预测的中位数为 −14.447 dB。保留全部记录。结果限于公开 CIR 驱动的回放，未验证原始海试收发反演。

### G6.2

[方法与数据](../../channel-identification-g6/README.md) · [同步及时窗](../../channel-identification-g6/figures/window-sync.svg)。非整数转换保留复增益，记录同步参照偏差、幅值归一化反例、不同能量窗的预算与波形代价。

### G6.3a

[正式装配约束](../../../docs/adr/ADR-0018-directed-static-cir.md)。现有资源目录和实验接口新增受限发布与 v7。只允许原验证位置，N1 → N0。运行时使用同一 Worker 的内置直达、自适应 TDMA 和既有融合策略。

### G6.3b

[浏览器操作](../../channel-identification-g6/results/platform/browser.json) · [执行身份](../../channel-identification-g6/results/platform/identity.json) · [失败校验](../../channel-identification-g6/results/platform/negative.json)。正式运行 20 次目标交付、4 次融合。原清单 118 项哈希校验通过。

### G6.4

[分组对照](../../channel-identification-g6/results/matrix/groups.csv) · [逐次接收](../../channel-identification-g6/results/matrix/receptions.csv) · [逐周期](../../channel-identification-g6/results/matrix/cycles.csv) · [独立融合](../../channel-identification-g6/results/matrix/fusion.csv) · [原始记录](../../channel-identification-g6/results/matrix/raw) · [数据摘要](../../channel-identification-g6/evidence.sha256)。

- 对同种子、同噪声下的三个常规传播模型，目标交付数在三档分别为 40/40、33/40、3/40，时延和路径数仍有差异。每组的未绑定接收与几何基准合计 1,728 对逐项一致。
- 612161、37.61 档对照中，反演基线 20/20，N1 → N0 附加 26 dB 损耗后 16/20。4 帧真实 CRC 失败，含一次仅校验位出错。原 14 s 一次的融合改为 28 s 一次。8 条观测来自 N2 至 N5 共 4 个节点。查看[波形](../../channel-identification-g6/results/matrix/estimate_loss_26dB-waveform.png)及[融合](../../channel-identification-g6/results/matrix/estimate_loss_26dB-fusion.png)。
- 47 次实际融合均按输入报文重新求交。12 次少于五个独立来源，不等同于满足五来源条件。64 档各次均无输出。该结论仅限普通累计策略、给定位置、噪声及种子。没有执行海试录音辨识或设备标定。
