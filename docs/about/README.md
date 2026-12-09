# AcouTrace 静态介绍页

[在线介绍](https://chengcongcong222.github.io/AcouTrace/) · [English 离线页](index.html) · [中文离线页](zh-CN.html) · [技术文档总览](../../Platform/docs/README.md) · [GitHub 信息](repository-metadata.md)

两页共用本地 CSS 和图像，可直接用浏览器打开。需要通过 HTTP 预览时，从仓库根目录执行：

```sh
python3 -m http.server 8768 --bind 127.0.0.1
```

浏览 [http://127.0.0.1:8768/docs/about/](http://127.0.0.1:8768/docs/about/) 即可。平台仍通过根目录的启动脚本使用其原有配置。

## GitHub Pages

线上站点从 `main` 分支的 `/docs` 目录发布。 `/docs/index.html` 会打开英文介绍页，页首可切换中文。发布状态和来源在仓库的 **Settings → Pages** 中查看。

上线后，页面中的快速入门和技术资料链接指向 GitHub 仓库。本地离线查阅技术资料可从本文件上方的「技术文档总览」进入。

## 配图来源

- 架构图与首屏示意取自 AcouTrace 品牌实施包。首屏图用于展示流程。
- 几何声场截图来自归档 V3.1 的 T05 回放 `v3-t05-1952109179`。原运行和正式统计见 [V3.1 证据目录](https://github.com/chengcongcong222/NS3-BELLHOP-Platform/tree/docs/detection-v3.1-20261209/Platform/docs/report-evidence/detection-v3.1-20261209)。
- 实录信道截图来自同一部署的 Blue 1 信道分析页面。示例响应属于公开信道资料，出处见 [UWA Channel Library](https://uwa-channels.github.io/)。
