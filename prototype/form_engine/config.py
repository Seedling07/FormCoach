"""Load coach-approved squat thresholds from JSON.

The JSON may contain a subset of SQUAT_THRESHOLDS keys; omitted keys keep
their defaults. Unknown keys or non-numeric values are rejected.
"""

from __future__ import annotations

import json
from pathlib import Path

from .rules import SQUAT_FULL_THRESHOLDS, SQUAT_THRESHOLDS


def load_thresholds(path: str | Path | None = None, profile: str = "parallel") -> dict:
    if profile not in {"parallel", "full"}:
        raise ValueError(f"unknown squat profile: {profile}")
    cfg = dict(SQUAT_FULL_THRESHOLDS if profile == "full" else SQUAT_THRESHOLDS)
    if path:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("thresholds JSON must be an object")
        for key, value in data.items():
            if key not in cfg:
                raise ValueError(f"unknown threshold: {key}")
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise ValueError(f"{key} must be a number")
            cfg[key] = float(value)
    if not (
        cfg["depth_warn_min"]
        <= cfg["depth_pass_min"]
        <= cfg["depth_pass_max"]
        <= cfg["depth_warn_max"]
    ):
        raise ValueError("depth thresholds must satisfy warn_min <= pass_min <= pass_max <= warn_max")
    if cfg["tempo_warn_lo"] > cfg["tempo_pass_lo"] or cfg["tempo_pass_lo"] > cfg["tempo_pass_hi"] or cfg["tempo_pass_hi"] > cfg["tempo_warn_hi"]:
        raise ValueError("tempo thresholds must be ordered warn_lo <= pass_lo <= pass_hi <= warn_hi")
    return cfg
