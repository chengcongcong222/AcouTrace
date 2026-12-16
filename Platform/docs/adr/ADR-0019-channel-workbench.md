# ADR-0019 信道资源和有向使用条件

专题分支采纳，增量扩展 ADR-0018。第一层 FastAPI 在 authoring_root/identification 下独立保存不可变数据、任务结果、资产与临时事务，保留原 published、static-channels、run-definitions 和历史 SQLite。无旧表修改。单个服务进程拥有该目录，任务限流并在重启后标记中断。标准 ZIP 通过 application/zip 流式上传，四个 v1 契约逐一校验。按内容身份读数据集版本，候选与正式发布由服务依据实际证据生成，禁用覆盖删除。未知绝对增益、时延、未核准来源均可分析。前端 App.tsx 原资源导航进入四页工作台。辨识计算与通信业务无依赖。

第二层保留 static_channels.py 和 static_run_channel.hpp 的 v7 两个固定发布项，api.py 新路径按有向节点、物理属性、完整内容和能力预检。普通 authoring.tsx 画布后置链路和实验变量。仅新绑定使用 authored v8，复用 DirectedStaticOverlay 与 ns-3 时钟，单独模式 B、固定端、直接路由、Adaptive TDMA、BFSK 已验证采样条件。同环境固定几何偏差可显式选择受控回放，确认随输入变更失效。严禁跨频段或无效版本回退。其余层继续原判决、统计、归档与应用规则，实录模式 C 不接管本路径。

G7.1 标准导入，G7.2 训练与独立评价，G7.3 版本准入，G8.1 资源工作台，G8.2 原画布和 Worker，G9 隔离回归与候选。各项范围见专题 review/acceptance.csv。旧运行定义无需迁移，旧版软件不理解新草稿，发布和回滚必须配套前后端、Worker 和相应数据快照。
