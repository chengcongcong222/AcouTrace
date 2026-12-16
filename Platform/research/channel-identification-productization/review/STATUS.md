# 施工状态
- G7.0 基线 6 + 73 + 306 通过。G7.1 至 G9 见逐项矩阵，SODAC 原始数据延期。主服务未动。
- G7.1 · 27 项导入和异常用例通过，见 evidence/import.log、packages.txt 和 adapters/README.md。A09 原始 WAV 延期。
- G7.2 · 5 项计算测试通过。evidence/solve.log 记录输入、质量摘要和冻结单例误差。Green 另以 36 kHz 通带还原后比较。
- G7.3 · 3 项组合测试通过，见 evidence/asset.log。发布按服务生成的评价摘要复核，Green 9→8 kHz 派生保留原版本，旧 v7 目录独立。
- G8.1 · Chromium 真实导入两包、辨识、刷新、导出和发布通过，布局测量见 evidence/browser-g81.json。最终截图随候选复测。
- G8.2 · N11→N10 严格和受控回放、反向隔离、归档重跑均已执行。开发验证见 evidence/g82。42 次负向检查，四组 400 条接收独立复算与 G6 对应点一致。G9 将用单独的空工作区复测最终构建。
- G9 候选构建 · 增加持久工作区隔离、单进程锁和实机浏览器验收脚本。
