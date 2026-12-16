# 候选版界面与科研图件

Chromium 140.0.7339.16 在 127.0.0.1:18673 实际操作。原始截图采用 1 倍设备像素比，逐图尺寸与视口核对一致。页面路径、查询参数和任务上下文见 [逐张记录](../evidence/rc/pages.ndjson)，构建见 [system.json](../evidence/rc/system.json)。截图保留操作时的版本状态。历史复测随后归档 v1 并发布 v2。

| 图件 | 内容 | 像素 | 入口或 Run ID |
|---|---|---|---|
| [UI01](../evidence/rc/UI01.png) | 数据管理入口 | 1920 × 1080 | `/workspace/channel-identification` |
| [UI02](../evidence/rc/UI02.png) | 导入训练波形 | 1920 × 1080 | `/workspace/channel-identification` |
| [UI03](../evidence/rc/UI03.png) | 留出区间预览 | 1920 × 1080 | `/workspace/channel-identification` |
| [UI04](../evidence/rc/UI04.png) | 信道辨识任务 | 1920 × 1080 | `/workspace/channel-identification` |
| [UI05-pdp](../evidence/rc/UI05-pdp.png) | 时延功率谱 | 1920 × 1080 | `/workspace/channel-identification` |
| [UI05](../evidence/rc/UI05.png) | 幅频响应 | 1920 × 1080 | `/workspace/channel-identification` |
| [UI05-phase](../evidence/rc/UI05-phase.png) | 相频响应 | 1920 × 1080 | `/workspace/channel-identification` |
| [UI06](../evidence/rc/UI06.png) | 独立下扫频预测 | 1920 × 1080 | `/workspace/channel-identification` |
| [UI07](../evidence/rc/UI07.png) | 三项一致性与评价 | 1920 × 1080 | `/workspace/channel-identification` |
| [UI08](../evidence/rc/UI08.png) | 发布仿真信道 | 1920 × 1080 | `/workspace/channel-identification` |
| [UI15](../evidence/rc/UI15.png) | Green分析资源 | 1920 × 1080 | `/workspace/channel-identification` |
| [UI11](../evidence/rc/UI11.png) | 6kHz跨频带阻断 | 1920 × 1080 | `/workspace/experiment` |
| [UI09](../evidence/rc/UI09.png) | 60m严格装配 | 1920 × 1080 | `/workspace/experiment` |
| [UI12](../evidence/rc/UI12.png) | 运行监控 | 1920 × 1080 | `/runs/run-02b14d5f14824698b3b2c19196805c12` |
| [UI13-overview](../evidence/rc/UI13-overview.png) | 结果概览 | 1920 × 1080 | `/runs/run-02b14d5f14824698b3b2c19196805c12` |
| [UI13](../evidence/rc/UI13.png) | 目标链路波形统计 | 1920 × 1080 | `/runs/run-02b14d5f14824698b3b2c19196805c12` |
| [UI13-fusion](../evidence/rc/UI13-fusion.png) | 探测与融合 | 1920 × 1080 | `/runs/run-02b14d5f14824698b3b2c19196805c12` |
| [UI14](../evidence/rc/UI14.png) | 原配置重跑溯源 | 1920 × 1080 | `/runs/run-38e436d76a3044639e1223850031c04e` |
| [UI10](../evidence/rc/UI10.png) | 80m受控回放确认 | 1920 × 1080 | `/workspace/experiment` |
| [replay-result](../evidence/rc/replay-result.png) | 受控回放结果 | 1920 × 1080 | `/runs/run-207180c0155a425fb1ef68ba10274ca4` |

## 可复核图件

以下 PNG 均为 5953 像素宽，元数据为 900 DPI，约 168 mm。浏览器直接导出独立预测图。其余两图由 [figures.py](../tests/figures.py) 从四路对照原始统计生成。

- 留出预测　[SVG](../evidence/rc/prediction.svg)　[PNG](../evidence/rc/prediction.png)　[CSV](../evidence/rc/prediction.csv)
- 交付和误比特　[SVG](../evidence/rc/delivery.svg)　[PNG](../evidence/rc/delivery.png)　[CSV](../evidence/rc/groups.csv)
- 融合窗口与来源　[SVG](../evidence/rc/fusion-windows.svg)　[PNG](../evidence/rc/fusion-windows.png)　[CSV](../evidence/rc/cycles.csv)
