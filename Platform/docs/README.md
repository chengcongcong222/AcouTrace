# AcouTrace 技术文档 / Technical documentation

[项目首页](../../README.zh-CN.md) · [Project home](../../README.md) · [介绍页](../../docs/about/zh-CN.html)

## 部署与操作 / Install and operate

- [平台使用说明 / Platform guide](../README.md)包含离线准备、现有服务启停和自检。
- [构建要求 / Build requirements](../BUILDING.md)列出工具链、构建流程和测试命令。
- [典型系统恢复 / Typical-system recovery](../release/typical-system/README.md)说明保存过的系统资产如何恢复。
- [发布包复现 / Release reproduction](release/release_reproduction.md)记录历史发布流程。

## 实验与开发 / Experiments and extensions

- [参考声场 / Reference acoustic field](environment/reference_shallow_water_v1.md)包含水文、地形、BELLHOP 配置和边界说明。
- [实录信道实验 / Recorded-channel tests](acceptance/c-file-workbench/README.md)包含信道分析、文件测试和运行证据。
- [浅水协同案例 / Shallow-water cooperative cases](acceptance/yellow-river-cases-20261105/README.md)包含安装入口、冻结配置和案例结果。
- [MAC 扩展 / MAC extensions](../algorithms/README.md)和[规划接口及实验约束](adr/ADR-0010-flow-scoped-channel-aware-planning.md)说明受控算法接入。
- [工程约束 / Engineering guide](../AGENTS.md)和[架构决策 / Architecture decisions](adr/)记录仿真合同。
- [软件及数据来源 / Software and data sources](distribution-sources.md)集中列出原始资源和许可入口。

## 历史验证 / Verification archives

- [当前验收主线 / Current acceptance baseline](acceptance/stable-v3.1-20261209.md)
- [系统版本与回退节点 / System checkpoints](acceptance/system-checkpoint-20261105.md)
- [验收证据索引 / Acceptance evidence index](acceptance/acceptance_evidence_index.md)
- [V3.0 复测归档](https://github.com/chengcongcong222/NS3-BELLHOP-Platform/tree/docs/detection-v3.0-20261209/Platform/docs/report-evidence/detection-v3.0-20261209)
- [V3.1 复测归档](https://github.com/chengcongcong222/NS3-BELLHOP-Platform/tree/docs/detection-v3.1-20261209/Platform/docs/report-evidence/detection-v3.1-20261209)与[受测源码](https://github.com/chengcongcong222/NS3-BELLHOP-Platform/commit/3dfbc0443690b5f62beec4b2e04a31fd80d906ec)
- [技术报告和说明书素材](https://github.com/chengcongcong222/NS3-BELLHOP-Platform/tree/docs/ch7-expert-evidence-20261126/Platform/docs/report-evidence/ch7-expert-20261126)

`frontend/review/` 保存界面演变和浏览器核验。交付证据的截图与资源标识随对应版本记录。
