# V3.1 验收主线 · 2026-12-09

当前稳定节点为 `checkpoint/acceptance-v3.1-20261209`。 `main` 保留 V3.1 受测实现和 AcouTrace 双语入口。需要重现验收运行时，使用取证资料记录的源码、冻结配置、资源和随机种子。

| 项目 | 位置 |
| --- | --- |
| 受测源码 | [`3dfbc0443690b5f62beec4b2e04a31fd80d906ec`](https://github.com/chengcongcong222/AcouTrace/commit/3dfbc0443690b5f62beec4b2e04a31fd80d906ec) |
| 正式运行及复算材料 | [V3.1 证据目录](https://github.com/chengcongcong222/AcouTrace/tree/docs/detection-v3.1-20261209/Platform/docs/report-evidence/detection-v3.1-20261209) |
| 单轮融合与 TDMA 调度 | [运行合同](../adr/ADR-0017-independent-bearing-tasks.md) |
| 安装与启动 | [平台指南](../../README.md) |

主线的运行代码与受测源码一致。主线补充了公开介绍页、文档导航，并更新两个资源目录测试替身的参数签名。部署继续使用已验证的 `DETECTION-V31-20261209` 快照。既有 V3.0、V3.1 和技术报告素材分支继续提供对应历史资料。
