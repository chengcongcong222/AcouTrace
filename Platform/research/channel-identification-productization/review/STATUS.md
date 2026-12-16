# G7 至 G9 实施状态

**收尾验证完成，待 RC4 审批。** [374dad2 发布前复核](../release/README.md)包含主服务差异对照、两个 60 bit/s 案例、30 轮独立探测重放、4 轮新建探测、两种装配与重启检查。下表保留前次门禁，A09 继续延期。

2026-12-16，分支 `feature/channel-identification-workbench`。受测源为 `cd9d58049f2320738018fd26a6c8d358df02898a`。最后的资料提交仅补充记录、验收脚本、图件与审阅文档。

| 阶段 | 提交 | 状态 | 证据及范围 |
|---|---|---|---|
| G7.0 | 0c3738f | PASS | [基线及冻结容差](BASELINE.md) |
| G7.1 | 735cd5f | A01–A08 PASS，A09 BLOCKED | [导入](../evidence/import.log) · [原始数据缺口](../adapters/README.md) |
| G7.2 | bb55622 | A10–A16 PASS | [求解与训练隔离](../evidence/solve.log) |
| G7.3 | 313ac49、cd9d580 | A17–A23 PASS | [发布与可变长度读回](../evidence/regression/channel2.log) |
| G8.1 | 49af23d | A24 PASS | [实际页面](SCREENSHOTS.md) |
| G8.2 | 76c4e61、cd9d580 | A25–A36 PASS | [运行对照](../evidence/rc/groups.csv) · [拒绝记录](../evidence/rc/negative.json) |
| G9 | e95b731、cd9d580 | A37–A44 PASS | [回归与限制](REVIEW.md) · [冷恢复](../evidence/rc/restore.json) |
| RC4 | 待批准 | NOT_RUN | 保持隔离，等待独立审阅及用户批准 |
| RC5 | 未部署 | NOT_RUN | 未合并 main，未切换 4182 或 8012 |

[逐项记录](acceptance.csv) 共 44 条，43 项 PASS，1 项 BLOCKED。A09 缺少 SODAC 原始收发文件。A37 的选配回归未全部具备运行条件，详见审阅记录。本轮验收不延伸至实物设备或任意信道的传播资格。

### 发布前收尾 · 2026-12-16

以 e21c2d3 为独立审查基线。对照部署工作树和 3dfbc04，原 61 个已跟踪修改与受测提交一致。保留四个未纳入 Git 的桌面启动文件。加入独立探测 Worker 的候选配置，微调图轴、任务状态、表单滚动、键盘控制及 NMSE 表达。未改变传播、接收和融合判据。审批关口仍为 RC4。
