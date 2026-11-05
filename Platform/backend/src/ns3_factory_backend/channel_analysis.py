"""Bounded, read-only channel observation; no modem or simulation lifecycle."""
from __future__ import annotations

import asyncio
import json
import math
from pathlib import Path
import subprocess
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from .catalog import CatalogError
from .recorded_channels import inspect, _directory


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    asset_id: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$")
    version: Literal[1] = 1
    start_time_s: float = Field(default=0, ge=0)
    duration_s: float = Field(default=10, gt=0, le=120)
    probe: Literal["None", "Chirp", "Tone"] = "None"


class ChannelAnalysis:
    def __init__(self, root: Path, executable: Path):
        self.root = root
        self.executable = executable
        self.lock = asyncio.Lock()

    async def analyze(self, request: AnalysisRequest):
        if self.lock.locked():
            raise CatalogError("AnalysisBusy", "另一项信道分析正在计算，请稍后重试。")
        async with self.lock:
            # Thread cancellation must not release the guard while a native
            # process is still working. Starlette's non-abandoning worker does so.
            return await run_in_threadpool(self._calculate, request)

    def _calculate(self, request: AnalysisRequest):
        inspected = inspect(self.root, request.asset_id, request.version, verify=True)
        m = inspected["manifest"]
        if request.start_time_s + request.duration_s > m["duration_s"]:
            raise CatalogError("AnalysisCoverage", f"所选区间超出 {m['duration_s']:.3f} 秒的信道记录，请缩短分析时长。")
        if request.probe != "None":
            tail = (m["delay_taps"] + 2) / m["fs_delay"]
            if request.start_time_s + .3 + tail > m["duration_s"]:
                raise CatalogError("AnalysisCoverage", "此起点不足以覆盖示例信号及多径尾部，请提前起点。")
        if not self.executable.is_file():
            raise CatalogError("AnalysisUnavailable", "信道分析工具尚未部署；文件实验不受影响。")
        try:
            result = subprocess.run([str(self.executable), str(_directory(self.root, request.asset_id, request.version))],
                input=request.model_dump_json(), text=True, capture_output=True, timeout=45, check=False)
            if result.returncode or len(result.stdout) > 2_000_000:
                raise ValueError("native analysis failed")
            data = json.loads(result.stdout, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite output")))
            if data.get("schema") != "recorded-analysis-v1" or not data.get("time_s") or not data.get("delay_ms"):
                raise ValueError("invalid analysis output")
            if (len(data["time_s"]) > 96 or len(data["delay_ms"]) > 160 or
                    len(data["power_db"]) != len(data["time_s"]) or
                    any(len(row) != len(data["delay_ms"]) or any(not math.isfinite(v) for v in row) for row in data["power_db"])):
                raise ValueError("invalid analysis matrix")
        except subprocess.TimeoutExpired as error:
            raise CatalogError("AnalysisTimeout", "信道分析超时，请缩短区间后重试；原资源未修改。") from error
        except (OSError, ValueError, TypeError, KeyError) as error:
            raise CatalogError("AnalysisFailed", "信道分析未完成，请检查资源覆盖与分析工具；未使用替代数据。") from error
        return {**data, "request": request.model_dump(), "resource": inspected,
            "method": "native-snapshot-unpack-v1",
            "reference": "uwa-channels/python@dbf373ca7cd07ac4eb1b24a191d76bea18f73560",
            "scope": "选取快照的归一化信道分析；不是绝对传输损失、传播距离或通信成功率。",
            "probe_notice": "内置 0.2 秒平滑加窗信号，前后各留 0.05 秒；不加噪声、不解码。扫频使用可用带宽的 80%，有限时长仍有频谱旁瓣。"}
