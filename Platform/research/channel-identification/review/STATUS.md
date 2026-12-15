# 进度与复核

## G0 DONE

2026-12-15。仓库 https://github.com/chengcongcong222/AcouTrace ，远端 HEAD 指向 main，基线 65405f204f71ad8b05eb4bedfe7feb691925767a。工作树 /home/ccc/work/NS3_Factory/channel-identification-sodac，分支 research/channel-identification-sodac。原 c-file-workbench 有未提交工作，未切换、未暂存。无主服务变更。

执行 git status --short --branch、git remote -v、git rev-parse --show-toplevel、git rev-parse HEAD、git ls-remote --symref origin HEAD refs/heads/main refs/heads/research/channel-identification-sodac。独立本地 clone 从已核实提交新建分支。配置与 CTest 见 environment/baseline.txt。下一关需 IEEE 原始收发数据和 Green 校验。

## G1 BLOCKED

G0 已推送 bc31a9da9d2bf10ba5174b79a700eecc44d0bf0d。初次 SSH 22 端口关闭，沿用本机原仓库 SSH 443 配置后成功。已核实许可、官方代码与 Green 发布信息。执行 python scripts/inventory.py，原始 WAV 缺 8 份，0 个确证配对。仅缓存一份 Green，下载完整前不认定通过。授权暂缓 IEEE 登录项。G2 独立，配置于本提交预注册。
