# 主入口部署记录 · 2026-10-21

状态：已部署，主服务持续运行。用户授权本次更新，并要求后续修改验证后及时部署。
没有 Git 提交或推送，没有合并分支。

## 当前入口与身份

- 前端：http://127.0.0.1:4182
- 新页面：http://127.0.0.1:4182/workspace/channel-test
- 后端：http://127.0.0.1:8012
- 发布标识：`C-FILE-WORKBENCH-20261021`
- 源码：`feature/c-file-workbench`，基线 `ed1a4dd` 加未提交文件测试实现；
  `/system/info` 明确标注 `working-tree@…+c-file-20261021`，没有冒充新提交 SHA。
- 前端：`index-Jqhm9OEy.js`，构建时显式绑定原 8012 后端。
- Worker SHA-256：`43f6ce0261d0e89d887a51a95d72e238f19e5c2c5c969015a73d8856687b1190`。

部署目录：
`/home/ccc/work/NS3_Factory/c-file-workbench/Platform/.runtime/c-file-20261021`。
使用后端源码快照、前端产物和固定 Worker，没有让运行服务直接加载正在编辑的源码。
实际 Worker 在首版验收代码上补入了原主服务的 4 个扩展算法包；
5 项算法的 ID、版本、参数定义和包哈希与旧程序完全一致。

原 `dual-workbench/start-platform.sh` 和新 `c-file-workbench/start-platform.sh`
均指向同一份部署配置、同一组端口和进程文件，不代表两套服务。

## 数据保全及重启影响

停止前确认 4 条 Run 均已完成，无排队组、活动 Worker 或 Bellhop 构建进程。
先经 API 导出这 4 条旧式内存运行的配置、结果、事件及可用验收证据，共 25 个文件；
再备份原资源、草稿、算法及启动配置。没有重复此前“只备份磁盘却遗漏内存结果”的操作。

备份位于部署目录：

- `pre-restart-api/`：原内存运行导出；
- `api-backup-sha256.json`：导出校验值；
- `pre-restart-data-algorithms.tgz`：原数据及算法；
- `previous-system.env`：旧主入口配置；
- `deployment-integrity.json`：新程序校验值和部署前后数据核对。

数据归档 SHA-256：
`48450c1ee3862d31d7fbfe8458b291c908a32a947de4379312e2d1fa4c971e2e`。
部署后逐文件核对原数据及算法的 150 个文件，均未改变。

**旧 4 条运行不会自动回到运行列表。**旧版独立运行目录是进程内存状态；
本次保全为可核查的 API 导出，不是把它们导入新运行目录或伪装成已恢复。
新文件实验使用持久化组归档。未删除用户数据，也未自动重跑旧实验。

## 部署验证

1. 补入原算法包后，CTest 127/127 通过。
2. 使用实际部署的 Python、后端快照及 Worker，文件传输专项 9/9 通过。
   首次快照测试发现缺少默认验收基线文件，已补齐基线及参考资源后重新通过；
   问题在停机切换前解决。
3. 沿用原科学计算 venv，确认 numpy/netCDF4/cftime 可导入。
4. 主入口 `/health`、`/ready` 均通过；`/system/info` 为本次发布标识。
5. 资源读取正常：2 个环境、2 个场景、2 个实验；新页面可读到 1 个已安装 CIR
   和 1 个噪声实现。没有把未安装的全库数据宣称为已提供。
6. 环境能力接口报告 WOA 依赖可用、Bellhop 可用；未在本次部署检查中另行下载 WOA。
7. Chromium CDP 只读打开实际 4182 新页面，成功渲染并显示现有 Blue 资源，
   无 JS 异常、无后端错误响应、无页面级横向溢出。不是人工验收签字。
8. 浏览器检查进程已关闭，没有新增长期产品服务。

原始证据均在部署目录：`deployment-ctest.log`、`deployed-python-tests.xml`、
`browser-main-check.json`、`main-file-workbench.png`、`deployment-integrity.json`。
原始用户导出及部署产物位于忽略目录，不加入 Git。

## 后续与回退

后续修改遵循 `Platform/AGENTS.md` 第 18 节：验证、确认空闲、备份、原入口切换、
健康和浏览器核验。不能强制终止正在运行的实验，不能热覆盖活动程序。

需要回退时，先确认新版没有活动任务并导出需要保留的内存结果，正常停止；
用 `PLATFORM_LOCAL_PROFILE` 显式指向本部署目录的 `previous-system.env`，
通过原 `dual-workbench/start-platform.sh start` 启动旧程序。
回退程序不等于恢复已退出进程的内存列表；不应覆盖现有数据为旧备份。

Blue 当前参数下的解码失败、全库安装和波形输入等原有限制不因本次部署而消失，
仍以 [功能范围与限制](README.md) 为准。
