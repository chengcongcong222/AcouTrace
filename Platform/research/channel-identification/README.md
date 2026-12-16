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

## 资源发布与核对

在 Platform 的 ns-3.47 构建环境执行。设置 PLATFORM_NS3_PREFIX 后可覆盖默认的 $HOME/.local/ns3/3.47。

```sh
bash scripts/build.sh
python scripts/publish.py
python -m unittest discover -s tests
```

发布仅进入本专题 assets 目录。第一次创建在临时目录验证通过后原子重命名。重复运行验证已发布版本，拒绝覆盖。参考与估计使用平台 ExternalCir v1，不改变既有时变资源。检查旧 Blue 可在已安装后端依赖的 Python 环境执行 python scripts/blue.py /path/to/recorded-channels。

## 指定链路与混合场景

在安装好上述依赖的独立检出目录可用 `bash scripts/reproduce.sh` 复算 G2、G4、G5 仿真部分。命令从已归档的五频到达文件开始，重新写入专题下衍生结果与图，不下载数据，不启动 Web 服务。请使用 Python 3.12、C++23、Ninja、ns-3.47，并设置 CJK_FONT。跨机器做浮点复算时，若依赖导致源表字节不一致，发布校验会失败。请保留差异，使用未改动检出的冻结表验证发布，勿改哈希。

仅重放已发布的静态信道时，完成构建后执行以下命令。

```sh
python scripts/run_study.py
python scripts/audit_reuse.py
python scripts/reuse_figures.py
python scripts/console.py --capture
```

交互操作在具备 Tk 或 Qt 后端的桌面上运行 `unset MPLBACKEND && python scripts/console.py`。依次选择发布、绑定、运行。关闭窗口会清除临时会话。命令行的逐包结果保存在 results/reuse。截图模式通过真实按钮事件调用同一组动作并核对六份结果。界面为专项本地工具，与日常平台工作台分开。

原始 SODAC 未取得，G1 与 G3 仍受阻。后续入口见 [来源](reference/sources.md)。本目录不存在已验证的海试收发配对，禁止把 6 kHz 信道直接代入本试验 25 kHz 的冻结配置。
