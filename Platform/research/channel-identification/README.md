# 自主水声信道辨识与指定链路复用

[审阅入口](review/REVIEW.md) · [阶段状态](review/STATUS.md) · [试验约定](PLAN.md)

专项位于已有的 `Platform/research/`，与接收机研究并列。独立工作树基于 AcouTrace main。仅离线验证，不更改正式服务、原案例、历史证据或判据。所有脚本默认在此目录运行。大文件放在 `datasets/raw/`，不加入 Git。

公开海试、仿真参考和本项目硬件试验分开记录。没有硬件在环或本项目湖试结论。路径以本专题为基准，平台代码索引以 Platform 为基准。

## 已知参考复算

Python 3.12 虚拟环境安装 environment/requirements.txt 后运行以下命令。CJK_FONT 可指向任意支持中文的 TTF，归档采用 SimHei。无需下载海试数据。

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MPLBACKEND=Agg
python scripts/known.py
python -m unittest discover -s tests
python scripts/figures.py
```

可选 python scripts/known.py --bellhop /path/to/bellhopcxx2d 从五米环境重建到达文件。重建会更新工作副本下 results/known，请使用独立检出目录。默认直接读已提交的无损压缩 .arr，先按包内程序复算独立预检，再以另一个求解器执行仿真参考验证。原程序只在临时目录写图。
