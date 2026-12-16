# RC5 使用与回滚说明

## 日常使用

1. 在 Windows 桌面双击“NS3-BELLHOP 水声仿真平台”，等待系统就绪。主页 [127.0.0.1:4182](http://127.0.0.1:4182)，健康检查 [8012/ready](http://127.0.0.1:8012/ready)。已经运行时再次启动会复用当前服务。
2. [运行与结果](http://127.0.0.1:4182/runs)保留原历史。从[预置案例](http://127.0.0.1:4182/cases)打开旧案例，仍可使用原有 5 m 和 15 m 环境。只查数据时不要点“保存并运行”。
3. 在[信道辨识与重构](http://127.0.0.1:4182/workspace/channel-identification)打开“＋ 导入标准数据包”。演示使用内置样例，或单独上传 [bellhop.channel.zip](../../../../backend/src/ns3_factory_backend/identification/demos/bellhop.channel.zip)。核对训练和独立预测片段，选择“进入信道辨识”“开始辨识”。完成后检查冲激响应、频率响应和独立预测，再查看一致性评价，校验资格后发布。Green 是实测 CIR 的衍生回放，仅作分析，不作为 25 kHz 传播资源。
4. 在[实验工作台](http://127.0.0.1:4182/workspace/experiment)选择“已发布声场（名称未保留） · v1”，对应[演示基础场](primary/environment-selection.png) `ci-g6-5m-25k`。该资源来自原始到达文件，缺少可编辑的环境建设元数据，可用于链路演示。按 [60 m 轨迹](../evidence/ui/demo/native.csv) 或 [80 m 轨迹](../evidence/ui/demo/controlled.csv)新建独立场景。N10 为汇聚节点，N11 为指定发送端，六节点深度均为 2 m。协议和调制参数参考 [60 m 配置](../evidence/ui/demo/native.json)。本示例使用模式 B、BFSK 80 bit/s、25 kHz、4 kHz 带宽、自适应 TDMA 与直接路由，4 轮各 14 s。
5. 展开“通信仿真方式”里的“指定链路信道”，选择已发布的当前版本及 N11 → N10。60 m 选“严格同工况”。80 m 选“受控静态回放”，说明沿用 60 m 响应的目的并确认原时延和增益假设。仅在“检查相容性”通过后运行。载频不相容、缺少传播参考或能力不支持时应按提示更换资源或设置。
6. 在结果页核对实际方向、波形统计和融合记录。复现已保存运行请选“按原配置重新运行”。原始版本和种子随归档保留。正式库未预填临时演示任务。图中隔离 Run ID 和先前 18673 链接不能用于正式历史查询。

## 维护

正式版本目录固定在 WSL Ubuntu-24.04 下。日常启停请在该目录执行，也可通过 Windows 桌面启动。

```bash
cd /home/ccc/work/NS3_Factory/acoutrace-rc5-978d802
bash start-platform.sh status
```

正常停机前检查实验、文件传输、辨识队列、场景编辑和声场构建均空闲。使用 `bash start-platform.sh stop`。脚本默认等待约 5 秒，后端需要保存历史。若输出 STOP_TIMEOUT，等待日志出现 Application shutdown complete 和 Finished server process。用 `ss -ltnp` 与服务 PID 核实两个端口及进程均已退出后，再调用一次 stop 清理 PID 记录。此时再用 `bash start-platform.sh start` 或桌面入口。不要在退出过程中启动第二份服务。此处只停止应用，Windows 和 WSL 保持运行。

- 配置为 `Platform/.runtime/current-system.env`，保持 `PLATFORM_RUN_HISTORY=1` 与 `PLATFORM_DETECTION_V2_FUSION_NS=76000`。
- 日志位于 `Platform/.runtime/rc5/state/logs/`。三个专用 Worker 在 `Platform/.runtime/rc5/build/legacy/`。主 Worker 还包含原安装的四个外部算法，单独检出源码后以默认参数编译不足以还原本机运行包。
- 原库、BELLHOP、历史冻结定义和参考资源仍使用原路径。不要删除 c-file-workbench、retained-system 或提供 Git 对象的工作树。

## 回滚

1. 停止接收新写入，先保全切换后新增的运行与资源。按上面的步骤正常关闭新版。保留新版目录及日志。
2. 备份总目录为 `D:\CodexExperiments\AcouTrace-rollbacks\RC5-978d802-20261216`。`launcher\config.json` 是原 Windows 桌面配置。恢复至 `%LOCALAPPDATA%\NS3-BELLHOP\Launcher\config.json` 前先保存现在的配置。原图标和启动器脚本未改。
3. 旧版在 `/home/ccc/work/NS3_Factory/c-file-workbench`，原 `Platform/.runtime/current-system.env` 未改。若需还原精确资源集合，先核实新增基础场无后续引用，再移到单独暂存目录。不得直接覆盖历史数据库。若需恢复文件，使用 `final-cold` 下的 `verified.json` 复核 `stable.tar.gz` 和 `files.json`，解到空目录，再按清单核对路径、链接与各文件摘要。若已有新版本写入，先保存并对账。
4. 从旧版根目录执行 `bash start-platform.sh start`。检查 /ready、/system/info、算法列表、资源列表和历史条数。旧版标识为 `DETECTION-V31-20261209`。本次曾在新服务接管之前实际恢复旧版并核验全部历史，未进行破坏性覆盖恢复。
