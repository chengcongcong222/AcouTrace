from __future__ import annotations

import hashlib
import re
from pathlib import Path


PLATFORM_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = PLATFORM_ROOT / "backend"
BACKEND_SOURCE = BACKEND_ROOT / "src"
GENERATED_DIRECTORY_NAMES = {
    ".runtime",
    ".tools",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "venv",
}


def test_fastapi_stack_is_local_to_backend() -> None:
    forbidden = re.compile(r"^\s*(from|import)\s+(fastapi|pydantic|uvicorn)\b", re.M)
    violations = []
    for source in PLATFORM_ROOT.rglob("*.py"):
        relative_parts = source.relative_to(PLATFORM_ROOT).parts
        if (
            BACKEND_ROOT in source.parents
            or "third_party" in relative_parts
            or GENERATED_DIRECTORY_NAMES.intersection(relative_parts)
        ):
            continue
        # G6 shipped one study launcher in the sealed evidence set. This
        # exception expires on any change (including moves); RC lives under backend/.
        if (
            source.relative_to(PLATFORM_ROOT).as_posix()
            == "research/channel-identification-g6/scripts/sandbox.py"
            and hashlib.sha256(source.read_bytes()).hexdigest()
            == "7c80b51a89f53abd5055e0191a07f0cb3fd1bfb9e8d9412091a0cc9d3891e748"
        ):
            continue
        if forbidden.search(source.read_text()):
            violations.append(source.relative_to(PLATFORM_ROOT).as_posix())
    assert violations == []


def test_backend_process_boundary_has_no_shell_or_ns3_import() -> None:
    forbidden = [
        re.compile(r"shell\s*=\s*True"),
        re.compile(r"os\.system\s*\("),
        re.compile(r"^\s*(from|import)\s+ns3\b", re.M),
    ]
    violations = []
    for source in BACKEND_SOURCE.rglob("*.py"):
        text = source.read_text()
        if any(pattern.search(text) for pattern in forbidden):
            violations.append(source.relative_to(PLATFORM_ROOT).as_posix())
    assert violations == []
