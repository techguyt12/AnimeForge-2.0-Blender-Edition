"""Safe, deterministic shot manifest validation without Blender imports."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json


@dataclass(frozen=True)
class Shot:
    id: str
    start: int
    end: int
    blend_file: str


@dataclass(frozen=True)
class Production:
    title: str
    fps: int
    width: int
    height: int
    shots: tuple[Shot, ...]


def load_manifest(path: str | Path) -> Production:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Manifest must be an object")
    fps, width, height = (data.get(x) for x in ("fps", "width", "height"))
    if type(fps) is not int or not 12 <= fps <= 60:
        raise ValueError("fps must be an integer from 12 to 60")
    if type(width) is not int or type(height) is not int or not (320 <= width <= 3840 and 180 <= height <= 2160):
        raise ValueError("Unsupported resolution")
    entries = data.get("shots")
    if not isinstance(entries, list) or not entries:
        raise ValueError("At least one shot is required")
    shots = []
    previous_end = 0
    ids = set()
    for row in entries:
        if not isinstance(row, dict):
            raise ValueError("Shot must be an object")
        shot_id, start, end, blend_file = (row.get(k) for k in ("id", "start", "end", "blend_file"))
        if not isinstance(shot_id, str) or not shot_id.strip() or shot_id in ids:
            raise ValueError("Shot IDs must be non-empty and unique")
        if type(start) is not int or type(end) is not int or start != previous_end or end <= start:
            raise ValueError("Shots must be contiguous and positive duration")
        if not isinstance(blend_file, str) or not blend_file.lower().endswith(".blend"):
            raise ValueError("Each shot needs an existing .blend asset path")
        if Path(blend_file).is_absolute() or ".." in Path(blend_file).parts:
            raise ValueError("Use relative Blender project paths")
        ids.add(shot_id)
        previous_end = end
        shots.append(Shot(shot_id, start, end, blend_file))
    title = data.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("A title is required")
    return Production(title, fps, width, height, tuple(shots))
