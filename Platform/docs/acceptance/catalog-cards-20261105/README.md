# 环境与案例卡片布局调整 · 2026-11-05

已更新现有主入口 http://127.0.0.1:4182 。本次仅部署前端，8012 后台进程未重启。

## 修改

- 环境库、案例库共用卡片布局：桌面卡片最大宽度 560 px，按可用宽度排列，窄屏自动收缩。
- 参数改为标签在上、数值在下，消除详情页 `Field` 左右分栏挤压卡片数值的问题；数值与单位保持同行。
- 统一标题、状态、参数分区与底部打开按钮；页面说明放在标题下方。
- 删除用户指定的“原始设计为 5 m 恒定水深……”案例说明。
- 清理被替代的两套卡片 CSS。未修改资源、实验参数或仿真逻辑。

涉及 `frontend/src/features/{pages,workbench}.tsx`、`frontend/src/components/catalogCards.css`、`frontend/src/main.tsx`、`frontend/src/workflow.css`、`frontend/src/features/workbenchLibrary.css`。

## 验证

- Vitest：workbench、workbenchLibrary、resources 三组，共 18 项通过。
- TypeScript / Vite 生产构建通过；仍有既有单包大小提示。
- Chromium 自动化实际访问主入口，分别检查两页的 2553、1920、1440、1024、768、390、320 px 窗口，共 14 组布局。
- 页面和内容区无横向溢出，字段上下排列，速率及周期单位未折行，底部按钮位于卡片内；指定文案已移除。
- 实际点击两页打开按钮，正确进入相应环境与实验编辑页；无 JavaScript 异常，无写入请求。
- 部署前后 `/runs`、`/results`、`/environments`、`/authoring/drafts` 响应一致，现有 6 条运行均保留。

这是浏览器自动化验证，不是人工验收。原始检查见 [browser-layout.json](browser-layout.json)，部署核对见 [deployment.json](deployment.json)。

截图：[环境卡片](environments-card.png)、[案例卡片](cases-card.png)、[2553 px 环境页](environments-2553.png)、[2553 px 案例页](cases-2553.png)、[390 px 案例页](cases-390.png)。

## 部署身份

- 源码基于 `ed1a4ddf99e121ab7ce1aa2ba9fec21d96b99453` 的当前工作区，本轮未提交或推送。
- 前端静态快照：`Platform/.runtime/catalog-cards-20261105/frontend`。
- JS：`index-U4Qgux1v.js`；CSS：`index-CHK06C0j.css`。
- 使用原启动流程 `restart-frontend` 切换；两个本地主入口配置均指向相同快照。
- 后台保持 `RUN-HISTORY-CLEANUP-20261104` 版本，其系统信息仍是后台启动时的身份；本次前端身份以实际 HTTP 返回资源及上述部署核对为准。
