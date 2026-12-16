# 截图、实验数据与科研图索引

[逐张 URL 与视口](evidence/ui/pages.ndjson) · [受测服务](evidence/ui/system.json) · [原始归档](evidence/ui/raw/) · [逐文件校验](manifest.csv)

## 本轮界面

全部由 Chromium 140.0.7339.16 在隔离候选 374dad2 真实交互采集。原始像素保留，未放大或添加标注。页面链接提供截图时的上下文，资源 v1 在历史兼容测试中随后归档。

| 操作 | 图件 |
|---|---|
| 数据管理 | [UI01 入口](evidence/ui/UI01.png) · [UI02 训练数据](evidence/ui/UI02.png) · [UI03 留出区间](evidence/ui/UI03.png) |
| 辨识与图轴 | [UI04 冲激响应](evidence/ui/UI04.png) · [UI05 时延功率谱](evidence/ui/UI05-pdp.png) · [幅频](evidence/ui/UI05.png) · [相频](evidence/ui/UI05-phase.png) · [UI06 独立下扫频预测](evidence/ui/UI06.png) |
| 评价与发布 | [UI07 一致性](evidence/ui/UI07.png) · [UI08 静态传播资源](evidence/ui/UI08.png) · [UI15 Green 分析资源](evidence/ui/UI15.png) |
| 链路装配 | [UI09 严格同工况](evidence/ui/UI09.png) · [UI10 受控回放](evidence/ui/UI10.png) · [UI11 载频失配阻断](evidence/ui/UI11.png) |
| 运行 | [UI12 监控](evidence/ui/UI12.png) · [UI13 概览](evidence/ui/UI13-overview.png) · [目标接收](evidence/ui/UI13.png) · [融合](evidence/ui/UI13-fusion.png) |
| 历史与探测 | [UI14 原配置重跑](evidence/ui/UI14.png) · [受控回放](evidence/ui/replay-result.png) · [UI16 单轮独立探测](evidence/ui/UI16.png) |

## 原始数据与科研图

[运行清单](evidence/ui/runs.csv)给出 Run ID 与定义摘要，可关联[节点](evidence/ui/nodes.csv)、[接收](evidence/ui/receptions.csv)、[融合](evidence/ui/fusion.csv)与同名 JSON 压缩归档。[核对脚本](checks/records.py)只读这些归档，重写四个派生 CSV。使用 `target=1` 统计目标接收，`selected=1` 只统计被覆盖方向。不能把旁听加入业务交付分母。

| 出处 | 图题与取数 | 矢量 | 印刷 |
|---|---|---|---|
| 本次 374dad2 | [下扫频留出预测](evidence/ui/prediction.csv) | [SVG](evidence/ui/prediction.svg) | [PNG](evidence/ui/prediction.png) |
| 既有 e21c2d3 | [交付与误比特](../evidence/rc/groups.csv) | [SVG](../evidence/rc/delivery.svg) | [PNG](../evidence/rc/delivery.png) |
| 既有 e21c2d3 | [附加损耗与融合窗口](../evidence/rc/cycles.csv) | [SVG](../evidence/rc/fusion-windows.svg) | [PNG](../evidence/rc/fusion-windows.png) |

三幅印刷图宽 5953 像素，900 DPI 对应约 168 mm。第一幅由[界面脚本](../tests/resources.cjs)操作实际导出。后两幅保留原四组对照和[重绘脚本](../tests/figures.py)，原[运行索引](../evidence/rc/index.csv)对应 [400 次接收与 14 次融合](../evidence/rc/verified.json)。附加 26 dB 条件下发生 5 个目标载荷错误比特、16 次交付与 2 次融合，该组仅说明链路损耗影响。勿与本轮 500 次接收、20 次融合或 V3.1 独立探测合计。

本轮使用的两套数据包见[演示输入](../../../backend/src/ns3_factory_backend/identification/demos/)，任务产物见[发布记录](evidence/ui/products/)。Green 是 [CC BY 4.0 的实测 CIR 衍生回放](../adapters/README.md)，不代表由海试原始 TX/RX 直接辨识。
