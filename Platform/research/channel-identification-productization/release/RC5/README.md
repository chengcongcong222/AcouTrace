# AcouTrace RC5 正式部署验收记录

2026-12-16，UTC+8。正式入口 http://127.0.0.1:4182 ，后端 8012。**部署验收通过，正式程序冻结。** [操作与回滚](OPERATIONS.md) · [构建摘要](build.json) · [正式版身份](primary/final-info.json) · [校验清单](SHA256SUMS)

## 正式版本

- 远端 main 从 65405f204f71ad8b05eb4bedfe7feb691925767a 快进至 [978d80216f87b3ed6aaa757cbf43f9953f5bb3d2](https://github.com/chengcongcong222/AcouTrace/commit/978d80216f87b3ed6aaa757cbf43f9953f5bb3d2)。[分支记录](logs/git.txt)保留 feature/channel-identification-workbench。此资料分支 docs/rc5-deployment-20261216 只增加本目录，未移动正式版本。
- 批准版与 374dad2e2c6802835719e14f474f66f01411ee36 之间无应用变更。在独立目录 `/home/ccc/work/NS3_Factory/acoutrace-rc5-978d802` 固定检出。旧工作树、启动配置、算法安装和历史报告保持原位。
- [正式进程校验](primary/final-identity.json)含前端实取文件、执行程序及配套工具摘要。`PLATFORM_RUN_HISTORY=1`，独立探测融合时延 76,000 ns。Python 3.12 独立 venv，依赖[版本](logs/versions.txt)与 [pip check](logs/pip-check.txt)通过。[海洋数据与信道专项](logs/checks.log)共 47 项通过，保留依赖弃用提示。
- 初次独立编译中，C++ 头文件嵌入的绝对路径影响摘要。经[编译路径映射](logs/build-flags.txt)，无额外算法的程序与获批候选完全相同。旧系统实际有 4 个额外算法。通过 `PLATFORM_MAC_PLUGIN_DIRS` 按 package-0、3、1、2 注册原激活版本的包，完整编译并重跑部署检查。最终通用 Worker 为 `035e7cf54989d91330b38769c4824f002940ae571ae9cb0af77e86ebfc6bfb38`。它包含本机已安装算法，与仅内置 TDMA 的候选二进制不同。[原有](baseline/before-algorithms.json)与[现有](primary/final-algorithms.json)的 5 个算法描述及包摘要完全相同。[流轮询样例](logs/algorithms.log)在 A、B 各执行 8 个授权并精确重放。另三个专用 Worker 单独复制并与原摘要核对。

## 主入口验收

| 检查 | 实际记录 |
|---|---|
| 服务与版本 | [/ready](primary/final-ready.json) 全部就绪。[信道辨识能力](primary/final-capabilities.json) available=true，revision 与获批提交相同。 |
| 启停及桌面 | [切换日志](logs/switch.log)记录 18:24:11 首次通过，正常停止、Windows 启动器冷启动和重复启动后 18:24:49 再次通过。另用 Windows 实际 [桌面快捷方式](logs/desktop-entry.json) 启动，核对同一 PID 和 Windows 端版本。旧桌面配置已备份，仅调整 RepositoryRoot。 |
| 旧数据 | [切换前](baseline/before-history.json)、[首次启动](primary/start-history.json)和[重启后](primary/final-history.json)的 40 个 Run 逐个 GET 结果，核对冻结定义、归档摘要及结果内容，合计 576,512 个事件。原始两份声场、11 个轨迹、33 个草稿、4 个实录信道、2 个噪声资源均保留。另追加已验证演示基础场 `ci-g6-5m-25k`。 |
| 物理隔离 | 正式库继续使用原路径，验收写入只在独立数据副本进行。其额外 4 个 Run 未迁入正式库。服务启停自动持久化历史。18673 与临时 18675、18676 已关闭，[最终监听](logs/ports.log)为 4182、8012。 |
| 正式浏览器 | 1920×1080 Chromium。[入口](primary/home.png) · [环境](primary/environments.png) · [案例](primary/cases.png) · [历史](primary/history.png) · [原结果](primary/result.png) · [辨识](primary/identify.png) · [环境选择](primary/environment-selection.png) · [系统信息](primary/version.png)。[页面清单](primary/pages.json)记录路径。正式页面仅发起只读请求。 |

## 正式构建的隔离副本

在原数据副本使用最终正式程序、正式静态文件和正式 venv。浏览器自动化将本次测试对 8012 的请求定向到本机副本 18675，前端 18676。副本额外开启采集，正式服务不全局开启诊断。以下 20 张[原像素截图](ui/pages.ndjson)和本次 4 个 Run 均属于隔离副本。

- [5 m、15 m 复核](isolated/cases.json)与旧案例全量事件、结果一致。目标载荷误码分别为 1/18,000、2/25,200，融合 29、30 轮。独立探测 [V3.1 T01 重放](isolated/detection.json)与[逐轮验算](isolated/detection-cycles.csv)验证 12,548 条协议消息和 30 轮时序，150/150 帧交付。只验证兼容性。
- [导入](ui/UI02.png) → [辨识](ui/UI04.png) → [一致性](ui/UI07.png) → [发布](ui/UI08.png) → [严格装配](ui/UI09.png)或[受控回放](ui/UI10.png) → [运行](ui/UI12.png) → [重跑](ui/UI14.png)。[频带不符](ui/UI11.png)阻断。Green 只用于[分析](ui/UI15.png)。[独立预测复核](ui/independent.csv)与 [CSV](ui/prediction.csv)、[SVG](ui/prediction.svg)、[900 DPI PNG](ui/prediction.png)随附。
- [运行清单](ui/runs.csv)含严格装配和固定位置受控回放各 1 次及各自重跑。[逐接收记录](ui/receptions.csv)共 400 条，含非目标接收，CRC 和误码均从 [原始帧](ui/raw/) 核对。[融合记录](ui/fusion.csv)共 16 条。两次重跑保持原定义，归档 v1 后编辑草稿并发布 v2，[旧受控回放重跑](ui/history.json)仍逐事件匹配 1,558 条。此组和此前 26 dB 附加损耗矩阵分别归档，不合计。
- [重新打开](ui/reopened.json)通过 3 种宽度共 9 项。初次重开检查后测试器提前关闭事件流上下文，[保留异常](logs/reopen-early-close.log)。在关闭前等候已发请求结束，再次执行通过。[检查脚本](checks/)供审阅，使用本机部署环境变量。未重新开展 G0–G6、硬件验证或 SODAC 原始波形辨识。

## 备份与真实回滚

首次停机冷备通过后，额外的 SQLite 整文件等值检查触发[回滚](rollback/first-attempt.log)。18:21:52 旧服务恢复，40 份[历史与结果](rollback/rollback-history.json)再次核对。原 `catalog.shutdown` 保存全部记录，`RunHistory.save_many` 使用 INSERT OR REPLACE，物理页面会变化。随后按主键顺序逐表比较完整字段、校验各记录 SHA-256、数据库结构、计数器、删除记录与完整性，同时保留物理文件摘要。核对[原快照](rollback/db-online.json)、[回滚后](rollback/db-rollback.json)、[最终停机](rollback/db-frozen.json)、[正式重启后](rollback/db-final.json)，逻辑完全一致。每份压缩备份仍独立逐文件按字节验证。

最终冷备存于 `D:\CodexExperiments\AcouTrace-rollbacks\RC5-978d802-20261216\final-cold`。[校验结果](rollback/cold.json)为 15,327 项，40 条运行，SQLite 完整，源清单稳定。`stable.tar.gz` SHA-256 为 `6ca1be2337009c4757e495ec8f1afd7a008e0ee4355561c45775b51d5f49b2f0`。原库和完整备份只保留在本机。
