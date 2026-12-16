# 部署前核对与回滚

**当前仅在 18673 验证。** 本文件列出获得合并与切换批准后的操作顺序。部署涉及运行中的 4182 和 8012。切换前不关闭它们，不在旧工作树执行清理、变基或覆盖安装。

## 已经核对的基线

- 真实源目录为 `/home/ccc/work/NS3_Factory/c-file-workbench/Platform`，`.runtime/current-system.env` 继续加载 `.runtime/acceptance-v31/deployment/system.env`。实际构建根是 `.runtime/channel-analysis-20261021/build`。二者不能用单一 Git HEAD 代替。入口进程及所有在用路径以 [primary.json](evidence/primary.json) 为准。
- 正式工作区与环境库在 `/home/ccc/work/NS3-BELLHOP-Platform-algorithm-integration-v2/Platform/.runtime/retained-system/data` 下。原资产、数据库与脚本都留在原位。生产副本须保留路径引用关系，尤其检查历史冻结定义是否引用绝对路径。
- 在用版本[在线回滚快照](evidence/online-backup.json)位于 `D:\CodexExperiments\AcouTrace-rollbacks\DETECTION-V31-20261216-170046`。`files.json` 记录成员，`stable.tar.gz` 为实际快照，`verified.json` 记录摘要和复核。覆盖配置链、运行数据、二进制、前后端、工具和工作树改动。15,327 项逐项验证，归档前后清单一致，40 条运行，SQLite 完整性通过。它记录采集时刻的运行状态，不代替停机时最终备份或系统镜像。
- 同目录 `candidate-374dad2` 保存[候选数据冷备](evidence/candidate-cold.json)，119 个文件、5 条运行。候选停服时归档并核对清单，直接从包内数据库读取检查完整性，再启动原隔离工作区复查。程序依据 Git 提交和[产物摘要](evidence/build.txt)管理。备份不随演示包分发。

## 获批后的步骤

1. 核对远端 main 与获批 SHA。若主线前进，先对新合并树重新审查。当前 main 是候选祖先，可以按批准范围快进。用新发布目录检出固定版本，旧系统保持可启动。受测代码为 `374dad2e2c6802835719e14f474f66f01411ee36`，资料提交未改应用。不要把旧树的 61 项改动再整体套用一遍。
2. 按[构建说明](../review/RELEASE.md)在独立目录准备 ns-3.47、通用 Worker 及配套工具、Python 3.12、Node 24。保留 BELLHOP、参考环境、算法及静态信道目录 `Platform/research/channel-identification/assets` 和后端 `identification/{contracts,demos}`。保持后端源码相对路径。前端以 `VITE_API_BASE_URL=http://127.0.0.1:8012` 构建，核对 8012 目标的摘要。不要将 18673 测试产物直接用作正式前端。
3. 在新版本自己的后端 venv 中按 `backend/requirements.lock` 和 `backend/identification-requirements.lock` 安装。海洋数据依赖锁含 NumPy 2.2.6，辨识环境使用 NumPy 2.5.5。后者搭配 SciPy 1.18.1、netCDF4 1.7.2、cftime 1.6.4.post1 通过本轮回归。从 `backend/ocean-requirements.lock` 单独取带哈希的 netCDF4 和 cftime 两条固定记录安装，保留前述 NumPy，核对导入、pip check 及海洋数据测试。禁止复制测试用的本机依赖软链接。候选采用已有科学计算依赖，回归额外挂入只读海洋库。正式安装的独立 venv 需再次验证。
4. 新配置保留 `PLATFORM_BEARING_EVIDENCE_WORKER`、`PLATFORM_DETECTION_V2_WORKER`、`PLATFORM_DETECTION_V31_WORKER` 对应二进制与 `PLATFORM_DETECTION_V2_FUSION_NS=76000`。按清单逐一核对 SHA。原 `platform_demo.sh` 通过 `PLATFORM_DEMO_BUILD_DIR` 推导通用程序、发布器、轨迹工具及 Python 路径，需要整体指向新版构建。同步核对适配器、`PLATFORM_BACKEND_SOURCE_ROOT`、`PLATFORM_FRONTEND_DIST_ROOT`、工作区和发布身份。不要在主服务全局启用候选诊断采集开关。现有桌面入口依赖本机 profile，脚本已纳入版本，未重装用户快捷方式。
5. 进入维护窗口，确认无运行、辨识和发布写入，阻止新增写入。通过原启动入口正常停止应用，确认旧进程退出和端口空闲。重新核对源目录、配置和路径与快照记录相符。在候选 `Platform` 目录以 Python 3.12 执行下方冷备命令。脚本只做归档，目标须为新目录。任一校验失败则暂停切换，恢复原服务。

```bash
python3 research/channel-identification-productization/release/checks/snapshot.py \
  "/mnt/d/CodexExperiments/AcouTrace-rollbacks/before-switch-$(date +%Y%m%d-%H%M%S)" --cold
```

6. 先用新数据副本及新配置检查历史加载。若演示需要该基础场，在空暂存目录将 `25000.arr.gz` 解压为 `25000.arr`，以 `platform_environment_asset_publisher 25000.arr 暂存环境目录 ci-g6-5m-25k` 发布。校验 manifest、field.bin 与 [build.txt](evidence/build.txt)，仅追加缺少的资源，同名异值即停止。不要替换原有 5 m 或 15 m 环境。不要导入候选测试库覆盖生产工作区。
7. 启动新版原端口入口，核对 `/system/info`、前端资源与 Worker 身份，核对冷备时的历史条数、原预置案例、独立探测和新功能。桌面入口通过新 profile 打开。发布前先在副本执行写入验证，正式库验收以只读检查为先。记录版本和资产清单后再放开写入。

## 回滚触发与操作

程序或依赖缺失、工作区无法读取、冻结 Worker 不符、历史或结果差异、关键功能阻断时停止新版。保全新版数据与日志，恢复旧启动配置、程序和原数据目录。若必须从备份恢复，先校验 SHA，在空暂存目录解包并按清单核对路径、链接和数据库，不直接向系统根目录展开。通过旧启动入口恢复两个端口，逐项检查身份、历史数量、原环境及代表运行。若切换后已产生新增记录，单独保全并对账后再决定迁移方式。
