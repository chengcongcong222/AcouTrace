# 数据表与统计口径

## 文件与行数

| 文件（每组各一份） | 5 m | 15 m | 来源 |
|---|---:|---:|---|
| `cycle_metrics_*.csv` | 30 | 30 | 完整Transmission、Reception、Fusion、CycleCommit事件 |
| `fusion_results_*.csv` | 29 | 30 | 正式融合结果及fusion_sources |
| `scene_nodes_*.csv` | 6 | 8 | 正式冻结定义，含固定N0 |
| `trajectory_*.csv` | 12 | 16 | 冻结轨迹控制点，非人工插值 |
| `trajectory_runtime_*.csv` | 见`scene_metadata.json` | 同左 | 所有NodePosition事件的真实时刻和坐标 |
| `ssp_*.csv` | 2 | 4 | 已发布声场输入的SSP采样 |
| `bathymetry_*.csv` | 2 | 2 | 恒定水深边界端点 |

`frozen_definition_*.json`保持正式运行定义原始字节，文件SHA与后台`definition_sha256`一致。`run_context_*.json`保存可读配置、资源与操作身份；`run_result_*.json`保留正式结果DTO；`communication_events_*.jsonl`保存除NodePosition之外的全部原始Trace事件，未删失败记录。

`scene_metadata.json`单独保存目标参考位置、坐标系、环境、轨迹统计。目标深度未建模，`target_z_m=null`；不得补为某个节点深度。二维目标真值用于生成观测，不能当成定位器已知输入。Z轴向上，水下Z为负，页面“深度”取其正值。

## 周期表

- `cycle_no`：正式`cycle_id+1`，供报告按第1—30周期展示；`cycle_start_s/end_s`来自连续CycleCommit边界，纳秒转换为秒。
- `planned_duration_s`：正式冻结的业务/调度周期。5 m为20 s，15 m为30 s。
- `tx_count`：开始时间落在`[周期起点,周期终点)`的物理发送数。同一次发送只计一次。
- `rx_attempt_count`：这些发送在所有接收节点产生的Reception记录；含旁听，不能作目标交付分母。
- `target_rx_attempt_count`：上述Reception中接收节点N0的记录数。
- `target_delivery_count`：N0记录中`disposition=LocalDelivery`的数量。Trace没有单独LocalDelivery事件类型，它是Reception的结果字段。
- `unique_source_count/source_node_ids`：本周期成功交付至N0的不同发送节点；不是融合使用来源数。
- `crc_failure_count`：N0接收记录的`waveform.crc_ok=false`数。
- `payload_error_bits/payload_compared_bits/payload_ber`：N0全部已记录接收（包括CRC失败帧）的载荷逐比特比较。BER=错误总比特/比较总比特；不能先对逐周期BER做无权平均。
- `completed_fusion_count`：该周期结束前、上一周期结束后完成的正式融合结果数；允许0，不强行给每个周期安排一条结果。
- `source_event_ids`：原始SSE的`sequence`，需与RunId联合使用，不是全局ID。包括关联的发送、接收、融合和周期提交。

这里的0来自已完整读取的事件和记录。无波形/无分母时留空，不把“没有证据”写成零误码。

## 融合表

`first_observation_sample_s`、`fusion_completed_s`、`fusion_window_s`分别取正式`started_at_ns`、`completed_at_ns`、`fusion_period_ns`。窗口包含传输及等待，不是定位算法CPU耗时。`related_cycle_no`是完成所属通信周期。

`observation_count`是采用的观测条数；`unique_source_count`是不同节点数；`observation_keys`为“节点:观测序号”，用于核对去重。5 m第6次融合在第7通信周期完成，使用9条观测、5个来源，窗口40 s；不应将其重编号为“第6通信周期的融合”。

`estimated_x_m/estimated_y_m`为实际估计值。`residual_rms_m`正式输出未提供，全部留空。没有基于真值另造残差或原始方位报文。

## 其他数据

- `published_scenario_*.json`、`published_experiment_*.json`：历史归档的创作输入，作为新演示副本的来源；原案例当前草稿可能不同。
- `environment_inputs_*.json`、`bellhop_build_*.json`、`bellhop_*.env/.bty/.prt`：输入、构建记录和原模型文件。ARR及声线大文件存私有证据目录，索引在`evidence/bellhop-file-index.json`。
- `cir-analysis.json`：实际Blue 1第1阵元、起点0 s、分析10 s、Chirp分析页的JSON导出。它没有通信RunId，不计算BER/CRC；0.2 s示例信号包络不能当作冲激响应。
- `single_factor_comparison.csv`：同一5 m物理配置，噪声PSD38与36的正式结果。资源ID、名字和草稿修订号不作为物理因素；其余冻结字段已比较相同。
- 后缀`5m_noise36`与`5m_frozen_rerun`的定义/结果分别属于对照和冻结重跑，不混入两组核心30周期表。

## 可用与不可推论

两组均为BFSK、自适应TDMA、直接发送、固定种子20261104、120 bit载荷。60 bit/s为发射标称数据速率，不是净业务吞吐率。`有效方位维数`页面字段表示有效观测点数，不能解释为线性代数秩或目标状态维度。既有噪声配置是历史演示基线，本轮复用并验证；重复运行不增加独立样本量。

5 m与15 m代表水深。SSP是WOA23海洋气候态替代资料，底质和恒定水深是工程设定，不含黄河实测淡水、泥沙、水流和河岸三维边界。
