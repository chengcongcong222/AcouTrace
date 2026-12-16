# G6 信道复用与平台执行

基线为 5523cc9。与 [G0 至 G5](../channel-identification/README.md) 并列，保留原清单的范围。[审阅记录](../channel-identification/review/REVIEW.md)。

## 预先确定的比较

[配置](configs/design.json) 在运行前登记。Green 取文件首、中、末三次发射，各取第 4、24、44 秒开始的片段，按笛卡尔积全取。每段先发上扫频，1.5 秒后另发下扫频，含全部尾部，无重叠。比较固定快照与含相位和漂移的时变回放。保留估计失败与较差的跨时预测，不根据表现更换样本。6 kHz 仅作归一化回放，原始 SODAC 未解锁。

一致性试验包含 Green 9→8 kHz 网格、已知分数时延、未知整采样偏移、幅相与能量窗。压缩只用于对照，正式绑定保留全部原始抽头。

平台试验沿用 5 m 环境和 G5 位置，用正式模式 B 自带的 100 样点/符号 BFSK 和 80 bit/s 对齐 8 kHz，固定 4 个 14 s 周期。沿用既有普通方位融合的五个观测点门槛，逐次另数不同来源。与独立任务策略分开。三档功率谱密度包含基准、升噪及强扰动，预先增加仅指定边的 26 dB 插入损耗作为受控衰落（压力试验假设）。不以出现多少错误为筛选条件。

## G6.1 回放

在本专题根目录执行。沿用 G2 的 Python 依赖，设置 CJK_FONT 指向中文字体。需要 g++ 13 及同一份已核验的 green.mat，无网络操作。

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
python scripts/green.py
python scripts/plot_base.py
python -m unittest discover -s tests
```

[数据来源和许可](../channel-identification/reference/sources.md) · [Green 官方说明](https://uwa-channels.github.io/channels/green/)。全程 6 kHz，36 kHz 实通带，9 kHz 包络，在 ±2 kHz 以 2 Hz 间距评分。固定快照按起点相位旋转后保持不变。时变支路把 h_hat 和 phi_hat 送入平台 recorded::Replay，包含时变样条、相位与时延跟踪。无额外噪声。时变支路的抽头与带内误差仅对起点旋转快照作诊断，含时变的实际回放输出是预测参照。原始增益保持库内归一化，未作时移或增益拟合。索引为 0 基、右端开区间，按 9 kHz 计。哈希为小端双精度实通带序列。时间变化相邻片段不视为独立海试。

训练仅使用上扫频的已知发射与回放接收包络，全卷积保留 3600 抽头，排除回放 API 末尾一格补零。LSMR 的阻尼平方为 0.005 倍训练能量，和 G2 解同一正则化目标，迭代上限 500。留出波形延后 1.5 秒且不参与拟合，预测也转回实通带后在完整样点范围计算 NMSE，最小显示 −300 dB。所有片段可按索引从原文件重放，仓库保留逐段摘要与首例抽头、预测片段。

## G6.2 网格、触发、幅相和时窗

执行 `python scripts/consistency.py`，结果在 [consistency](results/consistency)。保留了初次两侧卷积长度不同的检查失败说明。9 kHz 信号全卷积转为 8 kHz 后向上取整，多出一格。低速卷积一侧在末端显式补一个零，保持所有样点与相同时间原点。

- grid 使用 Green 记录 0 的第 18 个快照和单个已知复脉冲。双侧补 16 ms，865 点 Kaiser 抗混叠核，8/9 多相重采样，离散冲激增益再乘 9/8。相同物理下扫频在两侧独立采样，直接比较输出。未修正时增益约 −1.023 dB。第 19 格映射为 16.888889 格。Green 的带内复频响和卷积 NMSE 分别为 −114.82、−83.63 dB。保留前置支撑，不可把数组首格当成物理零时延。
- sync 以完整导频搜索相关绝对峰，估计器不知道注入偏移。独立复高斯噪声按干净接收段平均功率施加。单径 9 条全部命中，Green 全部晚 19 格（2.111 ms）。相对误差仅在评分时扣除干净峰位置。单向观测无法分离时钟偏差与传播时延。
- gain 以单位均方根复包络及 10^(SL/20) 微帕缩放。源级增 20 dB 对应均方声压增至百倍。保留相位与完整传播增益。对反演抽头作单位范数归一化会额外增加 29.94 dB。仅仿真传播面使用绝对声压，Green 保持相对量。
- window 对 G5 原始 128 抽头仅在内存遮挡窗外值。频响、下扫频、BFSK 都分别对完整自身与参考响应计分。按原 100 baud 及 152 bit、首达 39.059162 ms、保护 250 ms 计算预算和 2 s 时隙余量。反演窗取 99.99% 时拖尾从 15.875 ms 缩到 10.875 ms，下扫频相对参考 −38.97 dB。99% 时仅 −22.13 dB。固定时隙不会自动缩短，未改变 MAC 或正式复用资产。

## G6.3 工作台与正式运行

[绑定界面](results/platform/binding.png) · [结果页](results/platform/result.png) · [操作记录](results/platform/browser.json) · [实际版本](results/platform/identity.json) · [负例](results/platform/negative.json) · [接口规范](../../docs/adr/ADR-0018-directed-static-cir.md)

检查了发布目录、authoring 草稿及运行 API、run_context、控制面归档、Worker 装配和原有定向适配器。实录模式 C 使用时变文件及不同传播模型。这里走原有几何工作台和模式 B，单独运行。进入“通信仿真方式”，展开“指定链路信道”，查看参考或反演来源，发布所选版本并明确绑定。选择待发布版本不会更换当前绑定。当前只开放已有证据覆盖的 N1 → N0 和两种 v1 资源。其余方向保持基础场。可解除绑定。

使用提交 4d6ccd0 的真实 SPA、FastAPI、目录适配器和 ns-3.47 Worker。隔离根目录及 127.0.0.1:18673，未使用主服务。系统信息中的默认参考环境是软件默认值，实际环境以归档 definition.environment 和 field.bin 为准。原 .arr 由平台发布器按米导入。执行时仅开启原有观测记录开关。场景及初始实验由脚本调用正式 API 创建，发布、选择、绑定、保存、重开、运行和查看结果由 Chromium 操作。两张截图均为原生 1760×1100。背景回放进度独立于已经结束的仿真。历史命令路径为当时隔离目录的原值，在新机器重建时路径与运行标识会变化。

浏览器运行 run-ace09cf5db7f41f096ac312876d99ebe，重启隔离服务后将实验草稿改为种子 987 和附加损耗 12 dB，再从原配置运行 run-4432f6e161b0475f96b7000dec9215bd。冻结定义、1462 条原始 trace 和 100 次接收解调记录一致。前端按可视类别显示部分事件。预先检查拒绝 15 项无效请求，未创建运行。Worker 对重算外层摘要的 7 份非法定义均拒绝装配。另有 [测试输出](results/platform/tests.log)，含 306 项前端、73 项后端、6 项 C++ 定向回归。保留 FastAPI 弃用提示和 Vite 块大小提示，不影响执行。

[初联记录](results/platform/preliminary) 单列，不计入正式矩阵。开发中修正了 SimTime 返回类型和应用路由初始化顺序，草稿点数改用规定的十进制字符串。第一次浏览器运行 run-c0ba5d3b33244de2901bac0d260d05b1 已完成，脚本等待 URL 忽略回放查询参数而超时。修正后第二次运行成功，但初始 Linux 字库缺中文，故保留数据并舍弃缺字截图。正式取证前补充 Worker 业务方向校验、改进样式，浏览器经 fontconfig 使用现有中文字体，重新构建及验证。两次早期联调的临时二进制未单独存档。

### 隔离重现

以下均从本专题根目录执行。先按平台锁文件准备前端依赖和 Python 后端测试环境，包括 httpx、uvicorn。使用 Node 24、playwright-core 1.55 和已有 Chromium，设置 G6_CHROME 为可执行文件名，必要时设置 NODE_PATH 和中文字体。另为数据分析准备 NumPy、SciPy、Matplotlib、Pillow。每次使用独立工作树和空实验目录，避免覆盖证据。第二个终端沿用相同环境变量。

```sh
export G6_BUILD=$(mktemp -d) G6_HOME=$(mktemp -d)
export PYTHONPATH="$PWD/../../backend/src"
cmake -S ../.. -B "$G6_BUILD" -G Ninja -DPLATFORM_ENABLE_NS3=ON -DBUILD_TESTING=ON -DCMAKE_PREFIX_PATH="$HOME/.local/ns3/3.47"
cmake --build "$G6_BUILD" -j 3 --target platform_sim_worker platform_resource_catalog_adapter platform_trajectory_generator_bridge platform_environment_asset_publisher
(cd ../../frontend && npm run build)
python scripts/sandbox.py
# 第二个终端，空工作树中的 .local 未保存过场景
python scripts/client.py
node scripts/browser.cjs
# 停止并重启上面的隔离 sandbox.py，再执行
python scripts/platform_checks.py
```

## G6.4 系统级复用验证

[运行索引](results/matrix/index.csv) · [分组表](results/matrix/groups.csv) · [逐运行](results/matrix/summary.csv) · [接收](results/matrix/receptions.csv) · [采纳](results/matrix/accepted.csv) · [周期](results/matrix/cycles.csv) · [融合](results/matrix/fusion.csv) · [复核](results/matrix/verified.json)

![两颗种子下的实际通信与融合结果](figures/matrix.svg)

同一进程使用 G6.3 的构建与发布版本 4d6ccd0，未切换主系统。以预登记 1abe163 为准。每一行包含 2 个种子、每次 4 轮、40 个目标帧，共比较 4,800 个有效载荷位。参考声源级 120 dB，固定 5 m 浅水环境，N1 到 N0 相距 60 m。N1 至 N5 各自向 N0 发送。业务沿用普通方位报告。每帧 15 字节载荷及 4 字节 CRC，BFSK 80 bit/s、8 kHz 复基带、频偏参数 30 Hz、理想成帧与相位、无均衡。每帧 15,200 个样点、1.9 秒，净载荷速率约 63.158 bit/s。G5 的 100 baud 仅用于前面的保护预算复算。这里没有重做项目速率验收。

| 噪声谱级 dB re 1 μPa²/Hz | 传播条件 | 错误位 | 载荷 BER | CRC 通过与目标交付 | N1 成功 | 采纳 | 融合次数 |
|---:|---|---:|---:|---:|---:|---:|---:|
|37.61|几何、参考、反演各自|0|0|40/40|8/8|40|8|
|37.61|反演加 26 dB 损耗|8|0.001667|34/40|2/8|34|4|
|54|几何、参考、反演各自|7|0.001458|33/40|8/8|33|5|
|54|反演加 26 dB 损耗|433|0.090208|25/40|0/8|25|4|
|64|几何、参考、反演各自|819|0.170625|3/40|2/8|3|0|
|64|反演加 26 dB 损耗|1,295|0.269792|1/40|0/8|1|0|

表中三种常规配置分别列在 CSV，各自统计值相同。错误位图使用对称对数刻度，零值以短横标记。每个指定方向的实际首达均为 39.059162 ms，几何、参考和反演分别产生 17、23、128 条路径，接收结束相对起发依次为 1.946943307、1.947059162、1.954934162 s。相同交付数不能证明两个传播模型等价。声源、业务、轨迹、目标和发送帧固定，同一噪声条件及种子内比较。只在反演资产的指定方向乘以 10^(−26/20) 复压力比例，保留原噪声。此损耗为受控试验假设。37.61 档 N1 接收信噪比均值从 16.051 降到 −9.949 dB。54 档的常规配置 7 次失败均来自其他方向，64 档所有运行均未融合。仅两个种子，不外推为海上成功率。

### 传递路径

![指定方向受控衰落与累计窗口](figures/accumulation.svg)

固定 612161、37.61 档。原增益 run-9f24c723bd574e95b019b24756a25c2d 每轮收到 5 条，连续 4 次输出。[原增益波形](results/matrix/estimate-waveform.png) · [原增益融合](results/matrix/estimate-fusion.png)。

受控衰落 run-6a1585ca9c9f4c7991df18cf9f3d0250 中，N1 发送 1000、1005、1014、1018 的载荷分别错 1、1、3、0 位，4 帧 CRC 均失败，均无应用交付。1018 的校验字段按线上字节顺序由 372fa367 变为 372fab67。全矩阵共 9 次目标帧只有校验字段受损。解调的 15 字节逐位比较独立于 CRC，以所有可比较目标帧为分母。未将旁听和 CRC 位混入 BER。[受控衰落波形](results/matrix/estimate_loss_26dB-waveform.png) · [受控衰落融合](results/matrix/estimate_loss_26dB-fusion.png)。

N2 至 N5 每轮各贡献 1 条。14 秒时 4 条留存，28 秒时用 8 条生成第 1 次输出，随后清空，56 秒生成第 2 次。**8 条观测只来自 4 个独立节点**。普通累计策略按节点和观测序号去重，阈值为五个观测点。47 个结果中有 35 个来自 5 个节点，11 个来自 4 个节点，1 个来自 3 个节点。后 12 个不能作为五个独立来源的证明。未改用独立任务模式，未人为删除报文或填补未输出窗口。

### 复算与证据边界

- 每个 [原始包](results/matrix/raw) 按 RunId 命名。gzip 中的 JSON 保留原始命令、事件、结果、冻结定义、运行上下文，以及 Worker 原始帧、解调字节、接收路径、功率与采纳记录。未导出每一个中间浮点波形。SHA-256 见 index.csv。history.events 的 sequence 是原序号，时间为 ns。审计表 cycle 从 1 起。
- [独立复算脚本](scripts/audit.py) 从归档检查 35,039 条事件的次序、身份和提交时刻。2,400 次接收全部复算逐位异或和小端 CRC-32。480 次目标接收中 288 次交付与采纳。对每个实际融合来源按节点和观测序号反查 15 字节，读取有符号坐标与百分之一度方位，用最小二乘法独立求交。最大数值差 4.34×10⁻¹⁴ m，距设定目标的最大差 0.006761 m。两者含义不同。窗口按最早入选观测采样至实际输出计算。空白窗口表示无输出，remaining 记录尚未形成结果的观测。
- 每个噪声和种子组合内，配置、几何、轨迹、执行参数和实际发送帧计算共同摘要。按发送编号与接收节点比较完整 ChannelOutcome、SignalArrival、Reception、接收诊断及解调字节。每次 100 次接收中，4 次属于 N1 → N0。另 96 次在 18 个非基准运行中逐项相同，共 1,728 对。仅限本批调度与业务未被绑定改变的输入。
- [浏览器复核](results/matrix/browser.json) 为隔离服务重启后的归档页面。首次直达运行页时遇到同路径页面缓存与 JSON 请求冲突，隔离静态页响应增加 no-store 和 Vary: Accept 后，从原 URL 重新验证。无须重做实验，未修改产品或原始运行。
- [Green 全部反演结果](results/green/estimates.c128le.gz) 解压后按 metrics.csv 行序排列，18 × 3600 个小端 complex128，先行后延迟。由 CC BY 4.0 数据进行回放、相位处理与估计，[来源与署名](../channel-identification/reference/sources.md)。独立重放全部估计时 18 条预测波形摘要均与原记录一致。不在 Git 复制原始 MAT。

### 操作命令

只读复核无需原始 MAT 或运行中的平台。使用与取证相同的数值环境可以复核二进制摘要。其他 FFT 或线性代数库的末位差异可能影响逐字节比较。取证环境为 Python 3.12.3、NumPy 2.5.5、SciPy 1.18.1、h5py 3.14.0、Matplotlib 3.11.2、Pillow 13.0.0。服务使用 FastAPI 0.141.1、uvicorn 0.52.4、httpx 0.28.1。

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
sha256sum -c evidence.sha256
python -m unittest discover -s tests
python ../channel-identification/scripts/check_evidence.py
```

完整复现实验时，使用新的独立检出。先在该副本将已有 results/platform 和 results/matrix 目录改名留存，重新创建空的 results/platform，再执行上节服务与浏览器步骤。matrix.py 只允许新建索引。不要对原始交付目录执行覆盖操作。

```sh
python scripts/matrix.py
python scripts/audit.py
python scripts/plot_matrix.py
# 重启同一个隔离服务，读取归档
node scripts/inspect_results.cjs
```
