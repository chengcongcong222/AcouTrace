# 数据与官方工具

- P. van Walree 等，[SODAC 数据集](https://doi.org/10.21227/3aa6-4k33)，2025，CC BY 4.0。[论文](https://doi.org/10.1109/IEEEDATA.2025.3577998) 图 3、表 V 给出轮次与信号日程。项目没有本地原始 WAV。2026-12-15 读取到 IEEE 的 LOGIN TO ACCESS DATASET FILES，按用户要求暂缓。手工取得 RX-LF.zip、TX-waveforms.zip 后，仅提取 manifest.csv 中 8 个 WAV 到 datasets/raw/。先执行 python scripts/inventory.py。来源站点标示的 96 kHz、24 bit 和 90 kHz 等先验不填入实测文件头字段。
- Z. Li 等，[UWA Green](https://uwa-channels.github.io/channels/green/)，[用户指南](https://uwa-channels.github.io/docs/) 指向 [Zenodo v1.0](https://doi.org/10.5281/zenodo.21287414)，CC BY 4.0。green.mat 必须核对官方字节数、MD5 与 HDF5。270 m、中心 6 kHz、带宽 4.5 kHz、单水听器、十分钟间隔的 64 个记录。无官方索引与接收时间映射，全部 Green 条目与原始轮次关系未知。
- [官方估计器](https://github.com/uwa-channels/estimate/tree/41e4f6c2ff2416353e7e5c7830ff192dfe6cae82) MIT，已检出核实。examples/sfi_smart_ocean.m 的 SHA256 为 259165f01329d1b87b88e67162b5681f0ff61ae9b170a57a6bd69341e6096bab，src/est.m 为 9e96bee9cae55ae59efa889f83c8995cc71fe9dececec90d6530aee2a86625e9。示例从第 1 轮 R1 的 21 至 41 秒读取，生成 72000 个探测比特，LMS 跟踪，200 ms 滤波器。Green 用 60 s 探测，不能将 16 s 示例与 Green 任意序号逐点算误差。
- git ls-remote HEAD 记录 [Python 回放](https://github.com/uwa-channels/python/tree/1cbb4e34bcc82a77c33bfe1c768f3a1d54046c0d) 和 [MATLAB 回放](https://github.com/uwa-channels/matlab/tree/e219ea23a96fd4e37b35742a75ccc4a468d325f2)。未运行，未作为误差基准。

### Green 衍生统计署名

Zhengnan Li、Mandar Chitre、Diego Cuji、James Preisig、Andrew Singer、Milica Stojanovic、Paul van Walree，[Underwater Acoustic Channel Repository](https://doi.org/10.5281/zenodo.21287414)，Zenodo，2026，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本专题按发布的 green.mat 计算每次发射的时均归一化时延功率谱统计并绘图，保留原数据署名，不代表数据提供者认可本专项结论。
