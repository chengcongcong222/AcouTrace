# 信道辨识与复用 · 发布候选审阅

**2026-12-16 发布前复核**　[收尾结论与实际差异](../release/README.md) · [操作指南](../release/GUIDE.md) · [21 张界面与科研图](../release/MEDIA.md) · [发布步骤](../release/DEPLOY.md)

受测应用为 374dad2。下文保留 e21c2d3 阶段验收记录。RC4 待批准，正式服务未切换。

[44 项验收](acceptance.csv) · [阶段提交](STATUS.md) · [真实界面与图件](SCREENSHOTS.md) · [原始运行](../evidence/rc/raw/) · [证据清单](../evidence/manifest.csv) · [复现和回滚](RELEASE.md)

## 一、基线及版本

仓库 [chengcongcong222/AcouTrace](https://github.com/chengcongcong222/AcouTrace)，分支 `feature/channel-identification-workbench`。G6 基线为 `638ea764aefec5ede1aae761ec6a068925e3cbcf`。[受测源码 cd9d58049f2320738018fd26a6c8d358df02898a](https://github.com/chengcongcong222/AcouTrace/commit/cd9d58049f2320738018fd26a6c8d358df02898a) 经 ns-3.47 运行。请以本文件所在提交固定全部审阅材料。提交号可用 git rev-parse HEAD 核对。最后一次提交只增加测试、文档和证据。

2026-12-16 在 127.0.0.1:18673 运行 [channel-rc-isolated](../evidence/rc/system.json)，前端、Worker、后端、环境和四份契约的 [构建摘要](../evidence/regression/build.txt) 配套。主服务仍为 DETECTION-V31-20261209。4182 首页摘要、8012 的 [运行前](../evidence/regression/primary-before.json) 与 [运行后](../evidence/regression/primary-after.json) 版本响应一致。仅访问主服务的只读身份信息。

## 二、代码变更与能力边界

- [ADR-0019](../../../docs/adr/ADR-0019-channel-workbench.md) 规定单进程持有资源目录、不可变版本和旧定义兼容。G6 封存的 sandbox.py 原有依赖例外仅限原路径和原文摘要，其余边界检查继续执行。
- [后端](../../../backend/src/ns3_factory_backend/identification/) 的 data、storage、routes 负责标准 ZIP、限额、来源、排队、取消与恢复。solver 使用训练数据，assets 生成评价与版本。binding.inspect 与 freeze 按真实场景预检并在提交时复核。四份 [JSON 契约](../../../backend/src/ns3_factory_backend/identification/contracts/) 分开约束数据、资源、绑定与预检。
- [工作台](../../../frontend/src/features/identification/) 的四页共享资源和任务。画布选择精确版本、收发节点、用途及附加损耗。运行结果读取冻结信息。旧 v7 与新增 v8 并行保留，原有接收判据、协议、时钟、普通累计融合逻辑不变。
- [原生装配](../../../worker/adapter/identified_channel.hpp) 与 [样点读回](../../../worker/adapter/identified_samples.hpp) 核对样点、相位、首达、拖尾、时窗、受控确认和端点。发布时按完整线性卷积推导响应长度。原生适配层接受 1 至 4096 点。129 点弱尾仅作适配器测试，不授予额外来源资格。

本次可用于静态传播的来源限定为经过验证的 G2 数据集清单摘要、固定 5 m 基础场、中心 25 kHz、有效频带 23–27 kHz、8 kHz 网格。使用模式 B、PlanningV1、BFSK 80 bit/s、直接路由、自适应 TDMA、单条有向覆盖、固定端点且深度均为 2 m、距离 1–300 m、时长不超过 60 s、附加损耗 0–60 dB。普通通信与方位融合分别验证。其它标准包可按证据进行辨识与分析，不能自行声明传播资格。移动覆盖、多覆盖、跨载频、成对运行及未知传播参考均阻断。

## 三、数据、反演与一致性

[开工容差](BASELINE.md) 为与同一归档单例相差不超过 0.05 dB。[数据来源与许可](../adapters/README.md)、[ZIP、任务与样点摘要](../evidence/rc/independent.csv)、[原生发布内容](../evidence/rc/products/assets/) 可交叉追溯。G2 使用 20 dB、seed 20261215、α=0.005。Green 为记录 0 快照 18 的实测信道驱动回放，原始实测 TX/RX 配对仍缺。

| 数据 | 网格 | 抽头 | 带内 NMSE | 独立下扫频预测 NMSE |
|---|---:|---:|---:|---:|
| BELLHOP 仿真 | 8 kHz | 128 | −37.379737 dB | −37.204816 dB |
| Green 归一化回放 | 9 kHz | 3600 | −56.239364 dB | −56.991550 dB |

独立 BFSK 预测为 −40.972241 dB。Green 复原至 36 kHz 实通带后预测为 −56.995683 dB。以上数值由 [独立脚本](../tests/check_archive.py) 对样点直接计算离散频响和全长卷积。修改参考和留出接收数据后估计抽头摘要未变。缺失参考或分母为零时不生成假数值。

采样及频带按实际网格核验。时间上分别保留首达和相对拖尾。G2 首达 39.059162 ms，末抽头相对首达 15.875 ms。幅相按复声压保留。Green 的 9→8 kHz 派生检查了频响、相位、卷积和增益，原版保留，绝对传播未标定，仍为分析资源。参见 [专项日志](../evidence/regression/channel2.log)。

## 四、画布与 Worker

[浏览器操作](../evidence/rc/assembly.json) 在画布指定 N11→N10。60 m 严格同工况成功。80 m 严格模式阻断，受控模式须填写目的并确认。两次冻结 IQ 相同，回放保留 60 m 的传播响应，不能解读为 80 m 实测。6 kHz 不具备运行资格。3 kHz 子带使用 25 kHz 载频通过。[42 次负向检查](../evidence/rc/negative.json) 包括 21 项预检、6 次提交、15 项原生拒绝。检查了未确认、变更后旧确认、方向、运动、网格、时窗、非法损耗及篡改等情形。

[原配置重跑](../evidence/rc/history.json) 在草稿种子变化、发布 v2、归档 v1 后与原 v1 的定义、接收判决及 1558 条事件一致。[8 份 v8 记录](../evidence/rc/timing.csv) 中 740 次接收均在下一次发送或结束前完成，最小余量 95.100682 ms。样本仅代表本次固定覆盖工况。

## 五、真实接收及融合

使用 G6 预设 seed 612161、噪声谱级 37.61 dB、4 个 14 s 周期。每组目标接收比较 2400 bit。[逐次接收](../evidence/rc/receptions.csv) 覆盖所有方向，表中交付与误比特仅计业务目标。[汇总](../evidence/rc/groups.csv) 与 [冻结输入](../evidence/rc/index.csv) 配套。

| 工况 | N1→N0 平均 SNR | 目标错误比特 | 目标 CRC 通过与交付 | 融合结果 | 每次独立来源 |
|---|---:|---:|---:|---:|---:|
| 原声场 | 16.0592 dB | 0 | 20/20 | 4 × 14 s | 5 |
| G6 参考 | 16.0592 dB | 0 | 20/20 | 4 × 14 s | 5 |
| 新发布辨识响应 | 16.0392 dB | 0 | 20/20 | 4 × 14 s | 5 |
| 仅 N1→N0 附加 26 dB | −9.9608 dB | 5 | 16/20 | 2 × 28 s | 4 |

受控损耗组有 4 次 CRC 失败，其中 1 次仅校验字段出错。每次融合累计 8 条观测，分别来自 4 个节点。不能据此声称有 5 个独立来源。该组用于 80 bit/s 的机制对照，与项目 60 bit/s 案例分开。核对 [400 次接收与 14 次融合](../evidence/rc/verified.json)，288 对非覆盖接收均一致。[双向附加对照](../evidence/rc/direction.json) 仅 4 次指定方向变化，另 36 次不变，含反向 4 次。[独立复算](../evidence/rc/fusion.csv) 最大数值差 7.11×10⁻¹⁵ m，定位误差另列。

## 六、回归、异常记录与磁盘

[验收表](acceptance.csv) 的相对路径以本专题为根，命令从 Platform 目录运行，环境见 [部署指南](RELEASE.md)。43 项通过，A09 延期。以下测试集有覆盖重叠，数量不相加。

- [CTest](../evidence/regression/ctest2.log) 128 个目标全部通过。[前端](../evidence/regression/ui.log) 39 个文件 306 项通过。专项 37 项通过。[后端](../evidence/regression/backend2.log) 424 项通过、6 项跳过。[补测](../evidence/regression/optional.log) 使用现存 netCDF4 与旧 A 基线，2 项通过。仍缺旧 B/C 两份指定冻结定义、ALG02 外挂实例及原失败文件实验组。保留这四个选配用例的未运行记录。现有 B、C 与实录代理回归已执行。
- [原 60 bit/s 两例](../evidence/rc/cases.json) 逐事件及完整结果一致。5 m 为 12365 条事件、1/18000 错误比特、29 次融合。15 m 为 27488 条事件、2/25200 错误比特、30 次融合。仅在临时目录向 Worker 提交原始冻结输入。
- [G2](../evidence/regression/g2-new.log) 118 件校验、13 测试，[G6](../evidence/regression/g6.log) 86 件校验、10 测试。早期构建中断曾造成 [不可执行文件](../evidence/regression/interrupted-build.log)，清点 69 个异常生成物并重建，保留[清单](../evidence/regression/invalid-build.txt)与 [105 项二进制摘要](../evidence/regression/first/elf.json)。最终 Worker 以本次构建摘要为准。
- e95b731 恢复副本的 [求解运行中及导入排队中断](../evidence/regression/first/interrupted.json) 在 [重启后](../evidence/regression/first/recovered.json) 明确失败，71 个既有文件未变。cd9d580 复核磁盘不足、取消、并发及 [原子提交前后中断](../evidence/regression/fault.log)，原有 13 件均未变，未暴露半成品。[运行历史](../evidence/regression/recovery.log) 验证中断与重试。发布是同步原子操作，无单独的中途撤回按钮。
- 运行与图件证据约 8 MiB。只保留小型衍生包、压缩事件、构建清单和摘要。未重复存入完整 Green、运行库、依赖和二进制。恢复副本、初次候选临时目录及可重建中间文件在归档后清理。

## 七、截图与复现

[20 张原生截图](SCREENSHOTS.md) 覆盖四页、装配、预检、运行、结果和重跑。浏览器检查 1280×800、1440×900 和 1920×1080。首次重开脚本直接等待结果卡超时，保留 [错误](../evidence/regression/reopen-first.log)。改为按实际入口点击“查看结果”后，[9 个重开组合](../evidence/regression/reopen.json) 均无横溢和页面异常。完成导入弹窗键盘和焦点恢复检查。图件可按 [脚本](../tests/figures.py) 从 CSV 重绘，留出预测图由产品直接导出。

## 八、发布审批

RC1 通过现阶段核心功能，A09 原始数据延期。RC2 完成本次限定科学复核与核心回归。RC3 隔离候选已验证。[候选合并树](../evidence/regression/merge.txt) 与受测树相同。远端 main 为 `65405f204f71ad8b05eb4bedfe7feb691925767a`，是受测提交的祖先。[冷恢复演练](../evidence/rc/restore.json) 先验证缺轨迹拒绝，再由原轨迹重放 v7 和 v8。审批前不合并、不切换、不改原工作区。

**RC4 等待用户审批。RC5 尚未执行。** 未开展 SODAC 原始波形、项目硬件反演、实时硬件在环或新增融合算法。第七章及原验收报告保持原样。

### 独立审查后的发布准备

[主服务实况](../release/evidence/primary.json) · [原工作树逐文件对照](../release/evidence/working-tree.csv)。新增资料单独保存，以上历史审查证据仍对应 cd9d580 与 e21c2d3。未切换正式服务。
