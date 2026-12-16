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
