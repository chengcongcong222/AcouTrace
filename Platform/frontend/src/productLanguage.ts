import type { AlgorithmDescriptor } from "./domain/algorithms";

const statusLabels: Record<string, string> = { Created: "已创建", Queued: "排队中", Running: "运行中", Completed: "已完成", Failed: "运行失败", Canceled: "已取消", Interrupted: "已中断", ArchiveFailed: "结果保存失败", PartialFailed: "部分完成", Pass: "通过", Fail: "未通过", Valid: "有效", NotEvaluated: "未评估", NotFullyEvaluated: "尚未完整评估", None: "未配置", Modeled: "模型计算", Measured: "实测", External: "外部数据" };
export const productLabel = (value: string) => statusLabels[value] ?? "状态未知";
export const physicalModeLabel = (value?: string | null) => value === "Channel1Abstract" ? "模式 A · 快速网络仿真" : value === "Channel2Waveform" ? "模式 B · 波形通信仿真" : value === "Channel3Recorded" ? "模式 C · 实录信道回放" : "通信仿真方式未记录";

const configurationLabels: Record<string, string> = {
  DirectToSink: "直接发送到接收节点", ShortestPathToSink: "最短路径", Direct: "直接发送", ShortestPath: "最短路径",
  Tdma: "手动时隙 TDMA", AdaptiveTdma: "自适应 TDMA", RegisteredMac: "已安装算法",
  None: "未配置", ModeledBpskAwgn: "BPSK / AWGN 理论模型", HalfDuplex: "半双工", FullDuplex: "全双工",
};
export const configurationLabel = (value: string) => configurationLabels[value] ?? "未记录";

// Presentation-only localization of known installed metadata. Never change the
// catalog, parameter keys, package identity or saved selection for copy edits.
const algorithmCopy: Record<string, Record<string, string>> = {
  "platform.adaptive-tdma@1.0.0": {
    "自动计算物理占用后追加的间隔，通常保持 0。": "在发送和传播时间之外增加的保护间隔，通常保持 0。",
    "按待发数据、发送时长和传播时延分配机会；多节点轮流发送。": "根据待发数据和传播时间安排各节点轮流发送。",
  },
  "example.flow-round-robin@1.0.0": {
    "按稳定流身份轮询已知待发包，无跨周期私有状态；教学基准，不宣称公平性或性能保证。": "按通信任务轮流安排发送（教学示例）。",
    "每流每轮包数": "每个通信任务每轮包数",
  },
};
export function algorithmDisplayText(algorithm: Pick<AlgorithmDescriptor, "id" | "version">, text: string) {
  return algorithmCopy[`${algorithm.id}@${algorithm.version}`]?.[text] ?? text;
}

const recoveryGuidance: Record<string, string> = {
  DraftConflict: "此草稿已在其它页面更新。请保留当前输入，重新打开最新草稿后保存。",
  AlgorithmUnavailable: "原算法版本当前不可用。请重新选择已安装算法，或恢复原版本后重试。",
  AlgorithmConfigurationInvalid: "算法参数不完整或超出允许范围，请检查所选算法的参数。",
  RunDefinitionUnavailable: "本次实验的原配置无法读取，请从实验工作台检查配置后重新运行。",
  AnalysisBusy: "已有信道分析正在进行，请等待完成后重试。",
  AnalysisTimeout: "信道分析超时，请缩短分析时长后重试。",
  AnalysisUnavailable: "信道分析暂不可用，请检查分析工具是否已安装。",
  AnalysisFailed: "信道分析未完成，请检查所选信道和分析时段后重试。",
  InvalidAcousticPlot: "声线图暂时无法读取，请检查声场计算是否完成。",
  BuildNotReady: "声场尚未计算完成，请完成计算后再发布。",
  ArchiveBudgetExceeded: "结果存储空间不足，请删除不需要的实验记录后重新保存。",
  RecordedChannelUnavailable: "所选实录信道无法读取，请重新选择或恢复该信道文件。",
  FileInputUnavailable: "待发送文件无法读取，请重新上传文件。",
};
export function errorGuidance(code: string, message: string): string | undefined {
  if (code === "RecordedProxyInvalid") {
    const link = message.match(/缺少物理接收链路 (N\d+ → N\d+)/);
    if (link) return `链路 ${link[1]} 未配置信道。请为该链路选择信道，旁听链路也需要配置。`;
    const noise = message.match(/(N\d+)连续噪声频率、带宽或覆盖不足/);
    if (noise) return `${noise[1]} 的噪声与信道频率、带宽或实验时长不匹配，请更换噪声或调整实验时段。`;
  }
  if (["RecordedProxyInvalid", "AnalysisCoverage", "FileExperimentInvalid", "SceneDomainViolation", "TrajectoryPlacementInvalid", "AlgorithmConfigurationInvalid"].includes(code)
      && /[\u3400-\u9fff]/.test(message) && !/\/home\/|\/tmp\/|Traceback|Worker::|RunExecutionDefinition/.test(message)) {
    return message.replaceAll("冻结配置", "原配置").replaceAll("显式", "")
      .replaceAll("未推断反向信道。", "反向链路需单独配置信道。");
  }
  return recoveryGuidance[code];
}
