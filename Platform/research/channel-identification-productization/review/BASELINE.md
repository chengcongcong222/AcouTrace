# G7.0 开工记录 · 2026-12-16

git@github.com:chengcongcong222/AcouTrace.git，冻结 638ea764aefec5ede1aae761ec6a068925e3cbcf。git status -sb、git remote -v、git worktree list、git rev-parse HEAD、git rev-list --left-right --count origin/main...HEAD 核对。无本地 main，远端 main 65405f204f71ad8b05eb4bedfe7feb691925767a 落后 13 个提交。新工作树 /home/ccc/work/NS3_Factory/acoutrace-channel-workbench 干净，分支 feature/channel-identification-workbench。原研究工作树和服务保持原样。WSL 根卷逻辑可用 923 GiB，宿主 C 约 5.4 GB，不复制 1.09 GB Green 原件。
施工包 SHA256 ac07f5662322a531fd7953b244d988ef432146ba73f40a88b364100bcb06bf20。四份契约位于 backend/src/ns3_factory_backend/identification/contracts，原型仅作布局参考。执行矩阵见 acceptance.csv。

## 基线与复核

Platform 下，CMake Ninja 开启 PLATFORM_ENABLE_NS3、BUILD_TESTING，前缀 ~/.local/ns3/3.47，构建目录 /tmp/g7build。ctest -R 使用 evidence/ctest.log 六个目标，全部通过。后端 0.1.0，Python 3.12，FastAPI 0.141.1，指定构建产物及参考环境，python -m pytest -q backend/tests/{static_channels,planning_authoring,product_chain_e2e,run_definition_context}_test.py 通过 73 项。前端 0.0.0，Node 24.20.0，npm test -- --maxWorkers=2 通过 306 项。脚本最后汇总日志的 tail 参数错误不影响已落盘测试结果。

事先固定 G2 20 dB seed 20261215，α=0.005 乘训练能量，8192 点 FFT。Green 记录 0 快照 18，真实回放 36 kHz，9 kHz 求解、2 Hz 频点间隔，4–8 kHz 评价。带内、抽头及独立预测 NMSE 与对应归档单例各差不超过 0.05 dB。同工况仿真仅对已核实来源开放，要求带内及独立预测各 ≤ −20 dB、完整响应和原生加载。缺物理依据者仅分析。

按 G6 configs/design.json 的 612161、37.61 dB、80 bit/s、4×14 s、N1→N0 复核无绑定、参考、反演、26 dB 局部损耗。未覆盖方向按发送序号和收发节点比对传播、到达、接收时刻、判决与波形统计。对照 G6 的逐帧和融合记录，累计条数与独立来源分列。原 60 bit/s 案例另测。
