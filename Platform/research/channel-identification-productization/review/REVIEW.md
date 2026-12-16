# 信道辨识与重构 · 审阅入口
[开工与冻结口径](BASELINE.md) · [状态](STATUS.md) · [实测矩阵](acceptance.csv) · [架构决定](../../../docs/adr/ADR-0019-channel-workbench.md)

G7.1 · 27 项导入和异常用例通过，见 evidence/import.log、packages.txt 和 adapters/README.md。A09 原始 WAV 延期。

G7.2 · 5 项计算测试通过。evidence/solve.log 记录输入、质量摘要和冻结单例误差。Green 另以 36 kHz 通带还原后比较。

G7.3 · 3 项组合测试通过，见 evidence/asset.log。发布按服务生成的评价摘要复核，Green 9→8 kHz 派生保留原版本，旧 v7 目录独立。

G8.1 · Chromium 真实导入两包、辨识、刷新、导出和发布通过，布局测量见 evidence/browser-g81.json。最终截图随候选复测。
