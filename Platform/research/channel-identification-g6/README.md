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
