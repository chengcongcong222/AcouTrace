# 信道辨识与重构

[审阅入口](review/REVIEW.md) · [验收矩阵](review/acceptance.csv) · [样例和许可](adapters/README.md) · [部署与恢复](review/RELEASE.md)

在“信道辨识与重构”导入标准包，查看训练与留出记录，选择辨识参数，复核一致性与独立预测，再命名发布。BELLHOP 示范包出自冻结仿真。Green 包使用实测信道响应驱动回放，可发布分析资源。合成测试包只用于验证格式。

进入实验工作台后选择版本及收发端。受检配置为指定 5 m 声场、25 kHz、模式 B、BFSK、80 bit/s、直接发送、自适应 TDMA、固定有向链路，时窗最多 60 s。严格同工况按原几何。受控回放保留原传播响应，需记录几何差异和目的。提交运行时校验全部绑定，重跑读取原冻结定义。原 60 bit/s 案例单独回归。

脚本从 Platform 目录执行。各次验证使用新的隔离目录和输出目录。查看已提交的逐帧记录无需启动服务，在带 NumPy、SciPy 的 Python 环境执行下列命令即可在临时副本中复核。

```bash
R=research/channel-identification-productization
export SHOTS="$(mktemp -d)"
cp -r "$R/evidence/rc/raw" "$R/evidence/rc/index.csv" "$SHOTS/"
python3 "$R/tests/audit_rc.py"
```

进一步核验抽头摘要、复频响、直接卷积、时隙和归档一致性，可在上一步得到的临时副本中执行下列命令。运行绘图脚本需安装 Matplotlib、Pillow，并按本机字体位置设置 CJK_FONT。校验脚本不调用仿真器，原始证据不会被覆盖。

```bash
cp -r "$R/evidence/rc/products" "$SHOTS/"
python3 "$R/tests/check_archive.py"
python3 "$R/tests/figures.py"
for f in summary.csv groups.csv receptions.csv cycles.csv accepted.csv fusion.csv timing.csv independent.csv verified.json; do
  cmp "$R/evidence/rc/$f" "$SHOTS/$f" || exit 1
done
```

执行 `python3 research/channel-identification-productization/tests/inventory.py` 可检查文件清单、链接、验收记录及截图尺寸。受测版本与资料提交分别记录在 [审阅说明](review/REVIEW.md) 和 Git 历史中。[独立副本复算日志](evidence/regression/offline.log) 记录了九个逐项比对结果。
