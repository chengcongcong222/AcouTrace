# G9 隔离发布与恢复

从 Platform 目录执行。候选只使用 127.0.0.1:18673，独占标记文件，拒绝无标记的非空目录。禁止指定任何现有服务的数据目录。绑定的三端版本需共同保留。构建变量 B 为绝对路径。使用单进程、Python 3.12.3、Node 24、ns-3.47。

```bash
export G6_BUILD="$B" G6_HOME="$(mktemp -d)" PY="$B/backend/venv/bin/python"
cmake -S . -B "$B" -G Ninja -DPLATFORM_ENABLE_NS3=ON -DBUILD_TESTING=ON -DCMAKE_PREFIX_PATH="$HOME/.local/ns3/3.47"
cmake --build "$B" -j4
(cd frontend && npm ci && npm run build)
"$PY" -m pip install --require-hashes --no-deps --target "$B/science" -r backend/identification-requirements.lock
export PYTHONPATH="$PWD/backend/src:$B/science" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
"$PY" backend/tools/channel_candidate.py
```

同一组环境变量另开终端，指定 SHOTS 为空目录、G6_CHROME 为本机 Chromium、NODE_PATH 为 playwright-core 1.55.0 所在 node_modules。执行 bash research/channel-identification-productization/tests/verify.sh 。两个历史案例可另指定 RETAINED_DATA 为离线只读原数据根、PLATFORM_SIM_WORKER_PATH 为构建的 Worker 后运行 tests/frozen_cases.py。绝不写回原工作区。

新表述采用新增的 v8 定义及独立 identification 目录。无原位 SQL 迁移。发布前确认主服务空闲，冷备稳定版前后端、Worker、配置、环境和 workspace 整体，核对逐文件摘要。旧版不读取 v8。若原案例异常、版本不一致、绑定或历史错误，停止候选写入，另存新增数据，恢复原构建及配套备份，逐项核验版本、运行历史与两例回放。禁止混用不同版本的组件，禁止覆盖新版数据。实际合并和切换仍待批准。

## 指定候选的验收顺序

每轮从空白独占目录开始。服务端用上述同一构建。测试进程使用同一环境并另外设置下列变量，SHOTS 保存新的验收输出。若仅复核现有归档，请按专题 README 的离线步骤执行。RETAINED_DATA 使用有权读取的原案例数据根，缺少原始记录时不能用重建案例替换。

```bash
export R=research/channel-identification-productization SHOTS="$(mktemp -d)"
export PLATFORM_SIM_WORKER_PATH="$B/worker/platform_sim_worker"
bash "$R/tests/verify.sh"
"$PY" "$R/tests/frozen_cases.py"
"$PY" "$R/tests/publish_fault.py"
```

冷恢复时先只停止 18673 的候选进程，保留其目录和全部旧环境变量。演练脚本以独占锁、空目标及原件清单为前提。在副本中重新指向已验证的冻结路径，校验 SQLite，并引入受检 G6 运行。旧运行首次重跑必须因缺失配套轨迹拒绝。随后从原 G6 方案恢复固定轨迹。若在主系统恢复，需一并恢复原轨迹与环境，不能依靠定义文件单独重建。

```bash
export SOURCE_RC="$G6_HOME"
export G6_HOME="$(mktemp -d)/copy"
"$PY" "$R/tests/restore.py" prepare
# 在同环境启动副本，仅占用已经释放的 18673
"$PY" backend/tools/channel_candidate.py
# 在继承副本变量的另一终端执行
"$PY" "$R/tests/restore.py" probe
# 正常停止副本，恢复原候选路径并启动原候选
export G6_HOME="$SOURCE_RC"
"$PY" backend/tools/channel_candidate.py
# 在原候选环境使用验收输出目录，核验运行结果及 UI
node "$R/tests/reopen.cjs"
"$PY" "$R/tests/check_archive.py" --capture
```

[冷备清单](../evidence/rc/backup.json) 覆盖 142 个文件。原候选不回写副本的演练记录。恢复副本中 v7 的 1460 条事件及 v8 的 1558 条事件均与对应原定义一致。发布中断注入仅操作临时副本，子进程在原子改名前后退出。清理演练只处理当前构建的临时目录。历史主服务没有执行停机、迁移或演练。

审批时先重新核对远端 main 及候选头、配置和本次构建摘要。若 main 增加了不在候选中的提交，须用新的候选合并树重做兼容性测试。批准部署时先核对实际稳定版本的前后端、工作目录、Worker 以及环境与轨迹仓库，记录路径及 SHA，确认无活动任务后保留配套冷备。若回滚则用相配的旧程序和旧目录恢复服务，单独保全新版新增记录。回滚检查包括原服务身份、两个原有案例和历史查询。
