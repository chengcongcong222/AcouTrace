# AcouTrace 水声网络仿真平台

[在线介绍页](https://chengcongcong222.github.io/AcouTrace/about/zh-CN.html) · [English](README.md) · [快速入门](#快速入门) · [技术文档](#技术文档)

AcouTrace 融合海洋环境驱动的声学传播建模、实录信道驱动的通信实验与 ns-3 离散事件网络仿真，为水声通信、网络协议及协同感知定位研究提供可配置、可追溯的实验环境。

![AcouTrace 系统架构](docs/assets/architecture.svg)

## 核心能力

- **环境驱动声场。** 利用 WOA 水文资料和 GEBCO 海底地形数据离线构建 BELLHOP 声场资产，网络仿真执行时查询相应传播信息。
- **实录信道实验。** 支持实测信道冲激响应的导入、分析、回放与通信测试，在相容的数据和配置条件下开展多信道独立对照。
- **移动水声网络。** 基于 ns-3.47 统一推进仿真事件，模拟节点运动、传播、半双工收发及广播接收过程。一次发送对应一次物理发送事件，各接收节点分别执行接收过程和判决。
- **通信与协议研究。** 提供受支持的报文级、波形级执行方式以及 TDMA、自适应调度与受控原生算法扩展接口。
- **科研实验管理。** 组织场景、信道资源、实验配置、收发事件、运行结果与证据，支持相应配置的复现与回放。

环境建模与实录回放服务于不同实验任务；公共水文资料构建的声场属于模型环境，实录信道回放依据其声明的链路、时钟、载频及标定条件执行。具体支持范围见技术文档。

## 快速入门

正式实现位于 [`Platform/`](Platform/)。已有部署沿用保存的启动配置：

```bash
./start-platform.sh start
./start-platform.sh status
```

使用启动程序报告的访问地址。已有安装不重复初始化，不覆盖现存实验数据。新部署请查阅[使用说明](Platform/README.md)与[构建要求](Platform/BUILDING.md)，按实际依赖安装 ns-3.47 并配置所需声场及信道资源。参考场景构建、数据来源和验证记录见[环境说明](Platform/docs/environment/reference_shallow_water_v1.md)。

恢复可编辑浅水工程案例，请按[案例安装与结果记录](Platform/docs/acceptance/yellow-river-cases-20261105/README.md)操作。

## 技术文档

[文档总览](Platform/docs/README.md)连接安装、实验工作流、历史验证和取证记录。
[V3.1 验收主线](Platform/docs/acceptance/stable-v3.1-20261209.md)提供受测源码、运行证据和复现入口。

| 内容 | 文档入口 |
|---|---|
| 安装与操作 | [平台使用说明](Platform/README.md) |
| 系统构建 | [构建要求](Platform/BUILDING.md) |
| 系统架构与开发约束 | [工程指南](Platform/AGENTS.md) |
| 声场数据与来源 | [参考浅水环境](Platform/docs/environment/reference_shallow_water_v1.md) |
| MAC 算法接入 | [算法接入指南](Platform/algorithms/README.md) |
| 实录信道测试 | [实录信道实验说明](Platform/docs/acceptance/c-file-workbench/README.md) |
| 发布与复现 | [发布指南](Platform/docs/release/release_reproduction.md) |
| 系统版本与验证 | [系统版本记录](Platform/docs/acceptance/system-checkpoint-20261105.md) |

## 数据与软件来源

平台基于 [ns-3](https://www.nsnam.org/)、[BELLHOP/Acoustics Toolbox](https://oalib-acoustics.org/)、[NOAA/NCEI WOA23](https://www.ncei.noaa.gov/access/world-ocean-atlas-2023/)、[GEBCO](https://www.gebco.net/) 等公开软件和科学数据资源，并支持依据 [Underwater Acoustic Channel Library](https://uwa-channels.github.io/) 的数据与回放工具开展实录信道实验。实验应记录使用的数据版本和条件。随仓库提供的参考资产、离线依赖与适用条款见[软件及数据来源](Platform/docs/distribution-sources.md)。

## 科研引用

引用 AcouTrace 时，请标明软件仓库、实际使用的 release 或 commit，以及相应实验配置和环境资产。使用到的原始数据集、传播模型及仿真引擎应按相应规范引用。现有软件版本用 release 标签或完整提交 SHA 指明。仓库中的阶段性验证记录可用于关联实验配置。

AcouTrace 早期以 **NS3-BELLHOP-Platform** 名义开发；历史文档及软件身份继续保留，便于既有结果复现。
