# 原始证据索引与读取方法

本机私有根目录：`D:\Downloads\验收素材\原始证据-20261126`；WSL对应`/mnt/d/Downloads/验收素材/原始证据-20261126`。

| 索引文件 | 内容 |
|---|---|
| `raw-file-index.json` | 两组新30周期Run的完整SSE、definition-context与results，路径、字节、SHA-256 |
| `supplement-raw-index.json` | 单因素对照与冻结重跑的同类完整导出 |
| `bellhop-file-index.json` | 两组原ARR、声线、模型输入和日志；小文件同时在Git中 |
| `capture-log.jsonl` | 每次真实截图的入口、尺寸、时间和操作备注 |
| `run-index.json` | 两组正式Run与历史来源、计数、定义身份和逐项一致性 |
| `final-audit.json` | CSV/Trace/结果交叉核对，以及原记录、资源、源码和服务身份的保护检查 |

SSE文本每条以`data: `开头的行是一段JSON；其中`trace`为真实事件，末尾记录含`last_sequence`。读取器验证从1到末序号无缺口。原始事件中的主时间单位为整数纳秒；导出CSV转换为秒。

Git中的`data/communication_events_5m.jsonl`和`...15m.jsonl`是保留原结构的通信事件；仅把大批NodePosition分开写入`trajectory_runtime_*.csv`。事件序号不连续是这种分类所致，不是丢失。完整连续性由私有SSE及核对记录证明。

本轮原始SSE有Transmission、ChannelOutcome、SignalArrival、Reception、Fusion和CycleCommit，另有NodePosition。ChannelOutcome为发送时计算传播条件，SignalArrival为实际到达事件，不能混为一个时刻。LocalDelivery是Reception的disposition字段。第一次一发多收样本见`mechanism_sample_5m.json`。

核验某个原文件：按索引取`relative_private_path`，读取字节后计算SHA-256，与索引比较。完整源码补丁、原始目录快照和浏览器配置留在私有目录；浏览器配置不进入Git及交付压缩包。

采集工具读部署服务，不能用来伪造离线响应。`export_runs.py`只对两组新核心Run导出，`export_supplement.py`负责对照/重跑，`audit_collection.py`独立核对。它们运行所需私有路径不随Git迁移，不能把找不到本地大文件写成已经再次核验。
