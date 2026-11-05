# NS3-BELLHOP Platform

水声网络仿真平台，正式实现位于 [`Platform/`](Platform/)。运行内核使用 ns-3.47，支持 Bellhop 几何声场实验和 UWA 实录信道测试。

## 本机使用

```bash
./start-platform.sh start
./start-platform.sh status
```

已有部署使用其保存的启动配置；当前主入口为 <http://127.0.0.1:4182>，后台端口为 8012。不要为打开页面重复执行初始化或覆盖运行数据。

## 当前版本

- 模式 A/B 几何声场实验及成对对照；模式 C 实录信道分析、文件传输与结果对比。
- 自适应 TDMA 和现有服务端算法扩展接口。
- 运行结果、事件回放持久保存，支持单条及批量删除。
- 黄河五移动节点协同通信与方位融合-5m、黄河7移动节点协同通信与方位融合-15m 两个工程案例。
- 看板统一展示通信传输速率、通信误码率 BER、周期轮次时间与有效方位维数。

案例采用海洋水文替代和设定水深，名称不表示黄河实测声场。误码率来自真实波形比特比较；案例参数调试结果不等于第三方验收结论。

新部署的构建与依赖见 [Platform 使用说明](Platform/README.md)。代码仓库不包含本机运行数据库、编译产物、依赖缓存或大型原始 UWA 数据。

案例恢复：启动具备 Bellhop 依赖的平台后，运行 `python3 Platform/scripts/install_yellow_river_cases.py --output /path/to/installation-state`。安装器重新计算声场，保留安装进度，遇到已有且修改过的同名案例标识会拒绝覆盖。

当前修改与实际验证见 [2026-11-05 案例和看板记录](Platform/docs/acceptance/yellow-river-cases-20261105/README.md)。历史节点见 [系统版本记录](Platform/docs/acceptance/system-checkpoint-20261105.md)。
