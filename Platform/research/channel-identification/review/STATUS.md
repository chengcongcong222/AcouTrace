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
