# 进度与复核

## G0 DONE

2026-12-15。仓库 https://github.com/chengcongcong222/AcouTrace ，远端 HEAD 指向 main，基线 65405f204f71ad8b05eb4bedfe7feb691925767a。工作树 /home/ccc/work/NS3_Factory/channel-identification-sodac，分支 research/channel-identification-sodac。原 c-file-workbench 有未提交工作，未切换、未暂存。无主服务变更。

执行 git status --short --branch、git remote -v、git rev-parse --show-toplevel、git rev-parse HEAD、git ls-remote --symref origin HEAD refs/heads/main refs/heads/research/channel-identification-sodac。独立本地 clone 从已核实提交新建分支。配置与 CTest 见 environment/baseline.txt。下一关需 IEEE 原始收发数据和 Green 校验。

## G1 BLOCKED

G0 已推送 bc31a9da9d2bf10ba5174b79a700eecc44d0bf0d。初次 SSH 22 端口关闭，沿用本机原仓库 SSH 443 配置后成功。已核实许可、官方代码与 Green 发布信息。执行 python scripts/inventory.py，原始 WAV 缺 8 份，0 个确证配对。仅缓存一份 Green，下载完整前不认定通过。授权暂缓 IEEE 登录项。G2 独立，配置于本提交预注册。

## G2 DONE

G1 已推送 99f14ac8c8eade0f59f9f59f680d32bbb876806c。执行 python scripts/known.py --bellhop "$BH"、python -m unittest discover -s tests、python scripts/figures.py。三项测试通过。初次试拼 .env 缺海底行，BELLHOP 返回 Receiver ranges must be positive，未产生数据。改为按原输入只缩减深度轴并显式提供平底 .bty，五个频率计算成功。G3 仍缺原始 WAV。

## G3 BLOCKED

G2 已推送 fb25e6991f6676d3034faf0d64e369b0970726e0。执行 python scripts/pair_lf.py 01 和 14，均按预期以 2 退出。未运行官方实测估计，未产生海试候选。合成的符号反转、16/15 采样率和已知偏移仅用于单测。用户要求暂跳过，继续 G4、G5 的已知参考部分。

## G4 PARTIAL

G3 已推送 52e606cafbc1e3a7a14c503f9e53e7b38f839b01。执行 bash scripts/build.sh、python scripts/publish.py、python -m unittest discover -s tests，共 6 项通过。原有 Blue 在后端 Python 下通过 scripts/blue.py 复核，科学计算解释器缺 FastAPI。第一次验证发现 128 抽头经浮点秒转换后输出 129 格，额外一格幅度 1.168×10⁻¹⁹。改为保留整个输出，与零补齐原信号比较，未删末格或改解码。仿真资产通过，实测发布仍缺 G3。G5 参数先冻结。

## G5 PARTIAL

G4 已推送 ae41e1baf0bb6c3edbcfc955eba9c53708722089。执行 bash scripts/reproduce.sh，含 9 项专项测试、原生发布、ns-3 单链路/混合链路、独立复算与图件。6 个配置分别重跑一次，每对输出逐字节相同。含旁听共 78 条接收尝试，3 次融合已独立核对。程序输出见 results/reuse。最初浏览器启动受本地套接字限制，未取得主平台浏览器截图。改用可实际执行同一组任务的专项桌面客户端，在离屏画布操作并截图，见 results/console。未部署。公开实测链路依赖 G1、G3，尚未进入复用环节。

## 分阶段推送与独立复核

G5 已推送 e40765ae52ce20a20e122cec3b14a55fb5239e29。初次 SSH 443 连接中断，普通重试成功。G0 至 G5 可用 git log --format='%H %s' -- review/STATUS.md 查询。运行 python scripts/training_check.py，仅用已归档示例的上扫频训练采样复核原正则化系数，保持原有结果与资源版本不变。

## G1 参考部分完成，原始配对仍为 BLOCKED

从 Zenodo 官方发布取回一份 green.mat。首轮整文件请求约 800 秒后超时，改用 16 MiB 分段。一次 HTTP 短读缺 24,204 字节，已完成的 38 段留用，续传只补余段。后续一次断连自动重试。最终字节数和 MD5 与官方一致。执行 python3 scripts/fetch_green.py、python scripts/inventory.py、python scripts/green_stats.py、python scripts/inventory.py、python scripts/green_figure.py。64 组全量扫描及第 0 组临时原生导入核对通过。未向主服务发布，未保存临时导入副本。

原始 WAV 缺 8 份，0 个确证配对。G0、G2 DONE，G1、G3 BLOCKED，G4、G5 PARTIAL。以用户后续补入原始文件为恢复点。无需重跑已验证的静态仿真。复核用 python -m unittest discover -s tests -v 与 python scripts/check_evidence.py，判定与运行记录见 REVIEW.md。各阶段提交可按本文件历史追溯。

最终独立复跑已通过。Green 数值扫描与临时读回重复一次，bash scripts/reproduce.sh 从预检到截图再次执行，13 项单测全部通过。摘要清单 118 个文件前后均一致，包含 7 对 SVG 与 900 dpi PNG、3 张原生截图。命令输出节选见 [复现记录](reproduction.log)。日志中的短读为模拟 HTTP 测试，字体回退仅涉及截图标题字重。

## G6 预登记

以 5523cc9 冻结旧成果。核实本地及远端一致。G6 使用并列专题，原始记录和原核验脚本不变。专题配置先提交，四项任务分别验算。服务仅隔离测试。SODAC、硬件标定和实时硬件在环继续暂停。

## G6.1

回放 DONE。沿用 1abe163 预登记，运行 python scripts/green.py、python scripts/plot_base.py 与 unittest，18 条留出验证和 2 项测试完成。无实采 TX/RX 配对。

## G6.2

DONE。4 份对照表和 6 项累计测试完成。未压缩正式资产。

## G6.3a

平台接入候选源码，冻结后在隔离目录进行全链操作与未通过项检查。

## G6.3b

DONE。源码 4d6ccd0，真实 Chromium 完成两种资源发布和反演版本绑定。重启隔离服务后重跑定义、事件和解调数据一致。

## G6.4

DONE。预登记 1abe163，执行源码 4d6ccd0。24 次运行、96 轮、2,400 次接收、35,039 条事件。10 项离线验证通过。正式平台证据保存在并列的 G6 目录，主入口及 main 未改。SODAC 原始收发、硬件标定及实时硬件在环待输入。
