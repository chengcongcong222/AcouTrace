# 精选原图与报告对应

这里只选择真实原图，不覆盖原PNG，不拼接四宫格，不生成示意图。报告编写人员可按版心裁剪；裁剪版应另存并保留原图索引。

## 图7-25四类界面

| 画面 | 5 m推荐原图 | 15 m备选 |
|---|---|---|
| 场景、UUV与目标 | [S09](../raw/S09_5m_scenario.png) | [S11](../raw/S11_15m_scenario.png) |
| 环境和声线 | [S05](../raw/S05_5m_bellhop-rays.png)；[计算参数](../raw/S04_5m_bellhop-settings.png) | [S05](../raw/S05_15m_bellhop-rays.png) |
| 运行监控 | [S19](../raw/S19_5m_runtime.png) | [S20](../raw/S20_15m_runtime.png) |
| 结果分析 | [目标BER](../raw/S22_5m_ber-crc.png)；[融合](../raw/S24_5m_fusion-first.png) | [目标BER](../raw/S23_15m_ber-crc.png)；[融合](../raw/S25_15m_fusion-first.png) |

选定某组后保持同一Run，不把5 m监控、15 mBER及单因素对照数据拼成同一实验。运行画面存在真实节点标签局部相近，不为截图移动节点或改变物理布设；出版用几何图请从CSV重新绘制。

## 图7-26、7-27

- 图7-26：`data/scene_nodes_*.csv`、`trajectory_*.csv`、`scene_metadata.json`为重绘依据；`trajectory_runtime_*.csv`可取真实事件时刻的位置。S09/S11确认界面对应，不从旧三角形示意图取点。
- 图7-27：两份`cycle_metrics_*.csv`各30行，分别与29/30条`fusion_results_*.csv`关联。5 m第6周期无融合，不能补0 s窗口；第7周期完成40 s窗口。
- 异常细节：[5 m跨周期融合](../raw/S26_5m_fusion-exception.png)、[第6—7周期](../raw/S26_5m_rounds-exceptions.png)、[15 m六来源融合](../raw/S27_15m_fusion-exception.png)、[第22—24周期](../raw/S27_15m_rounds-exceptions.png)。

## 图7-16—7-24保持机制图

| 图号 | 本库支持的真实材料 | 不足以支持的内容 |
|---|---|---|
| 7-16 | S01/S02、availability、程序身份 | 不仅凭页面证明全部架构层的实现 |
| 7-17 | S04/S05/S06、Bellhop与CIR元数据 | 不将实录CIR当任意几何声场 |
| 7-18 | SSP、Bellhop输入、ARR哈希、真实声线 | 没有TL热力图就不手工填造 |
| 7-19 | 一发多收原始事件样本和完整Trace | 发射次数不按接收节点数倍增 |
| 7-20 | 节点轨迹、NodePosition、CycleCommit | 非完整WorldSnapshot逐周期序列 |
| 7-21 | 第6—7周期执行与跨周期融合 | 无队列/PacketReady完整明细 |
| 7-22 | 实际算法配置、周期、发送执行记录 | 无正式计划对象归档；不证明NSPP-MAC联调 |
| 7-23 | 融合结果、来源及观测序号 | 无逐条恢复报文/原始方位值/残差 |
| 7-24 | 真实UI启动、RunId、冻结定义、历史与重跑 | 回放不作为仿真时钟 |

## 说明书补充页

入口S01，环境S03/S04，节点S10/S12，轨迹S08，算法S15/S31，物理设置S13/S14/S16，启动S18，事件S21，历史S28，回放/冻结重跑S29，单因素修改S30，非法参数提示S32。完整操作顺序见`manual/M01-M10-operations.md`。

CIR分析推荐[S07示例信号回放](../raw/S07_chirp-replay.png)，只用于“无需解码的信道分析”，不能配“文件成功传输”的图注。
