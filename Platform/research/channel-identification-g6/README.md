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
