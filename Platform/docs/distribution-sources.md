# 软件及数据来源 / Software and data sources

实验引用应记录 AcouTrace 的完整发布标签或提交 SHA、冻结运行配置，以及实际使用的声场和信道版本。

| 依赖或资料 | 用途及来源 |
|---|---|
| ns-3.47 | 离散事件时钟与调度。安装与运行时条件见[构建要求](../BUILDING.md)和[运行时分发说明](../release/NS3_RUNTIME_NOTICE.md)。[ns-3](https://www.nsnam.org/) |
| BELLHOP | 离线计算声学到达。参数和参考资产见[环境来源记录](environment/reference_shallow_water_v1.md)。[Acoustics Toolbox](https://oalib-acoustics.org/) |
| WOA23 | 参考海洋温盐气候态数据。[NOAA/NCEI](https://www.ncei.noaa.gov/access/world-ocean-atlas-2023/) |
| GEBCO | 海底地形。参考声场使用的版本和数据处理见[环境来源记录](environment/reference_shallow_water_v1.md)。[GEBCO](https://www.gebco.net/) |
| UWA Channel Library | 适用配置中的实录冲激响应及其噪声模型。出处和使用条件见[适配说明](../adapters/README.md)及[随附许可说明](../adapters/UWA-LICENSE.txt)。[Underwater Acoustic Channel Library](https://uwa-channels.github.io/) |
| Node.js、nlohmann/json | 按仓库附带的[Node.js 许可](../third_party/nodejs/LICENSE)和[nlohmann/json 许可](../third_party/nlohmann_json/LICENSE.MIT)查阅各自条款。Python 和 npm 依赖版本见[构建要求](../BUILDING.md)。 |

引用期刊、模型或原始数据时，采用来源方给出的作者和版本。仓库现有第三方许可和数据说明适用于各自材料。AcouTrace 本体的发布许可、正式作者名单和软件 DOI 由维护者确认后登记。
