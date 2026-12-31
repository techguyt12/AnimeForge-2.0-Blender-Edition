"""Run a local Blender job and retain its diagnostics."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def read_scene(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Scene must be a JSON object")
    for key, low, high in (
        ("start", 0, 1048574), ("end", 0, 1048574),
        ("fps", 12, 60), ("width", 320, 3840), ("height", 180, 2160),
    ):
        value = data.get(key)
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"{key} must be an integer from {low} to {high}")
    if data["end"] < data["start"]:
        raise ValueError("end must be at least start")
    modes = data.get("render")
    if not isinstance(modes, list) or not modes or any(
        mode not in ("still", "frames", "video") for mode in modes
    ):
        raise ValueError("render must list still, frames and/or video")
    if len(set(modes)) != len(modes):
        raise ValueError("render modes must be unique")
    for key in ("collections", "actions", "objects"):
        if not isinstance(data.get(key, []), list):
            raise ValueError(f"{key} must be an array")
    return data


def asset_path(scene_path, value):
    if not isinstance(value, str) or Path(value).suffix.lower() != ".blend":
        raise ValueError("Expected a .blend file path")
    path = (scene_path.parent / value).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Blender asset does not exist: {path}")
    return str(path)


def run(scene_path, blender, output_root):
    scene_path = Path(scene_path).resolve()
    output_root = Path(output_root).resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    run_dir = Path(tempfile.mkdtemp(prefix="shot-", dir=output_root))
    log_path = run_dir / "blender.log"
    report = {"status": "failed", "scene": str(scene_path)}
    try:
        data = read_scene(scene_path)
        project = data.get("project")
        if project is not None:
            project = asset_path(scene_path, project)
        for kind in ("collections", "actions"):
            for entry in data.get(kind, []):
                if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not entry["name"]:
                    raise ValueError(f"Entries in {kind} need a .blend file and a name")
                entry["file"] = asset_path(scene_path, entry.get("file"))
        job = run_dir / "job.json"
        job.write_text(json.dumps(data), encoding="utf-8")
        script = Path(__file__).with_name("blender_scripts") / "build_scene.py"
        command = [str(blender), "--background", "--factory-startup", "--disable-autoexec"]
        if project:
            command.append(project)
        command.extend(["--python-exit-code", "2", "--python", str(script), "--", str(job)])
        with log_path.open("wb") as log:
            try:
                result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=False)
            except OSError as error:
                raise RuntimeError(f"Could not start Blender ({blender}): {error}") from error
        report["exit_code"] = result.returncode
        if result.returncode:
            tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-18:]
            raise RuntimeError("Blender failed:\n" + "\n".join(tail))
        summary = json.loads((run_dir / "blender-result.json").read_text(encoding="utf-8"))
        for name in summary["artifacts"]:
            artifact = run_dir / name
            if not artifact.is_file() or not artifact.stat().st_size:
                raise RuntimeError(f"Missing or empty Blender output: {name}")
        report.update(summary, status="ok")
    except (OSError, ValueError, RuntimeError) as error:
        report["error"] = str(error)
    (run_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return run_dir, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("--blender", default=os.environ.get("BLENDER_EXE") or shutil.which("blender"))
    parser.add_argument("--output", type=Path, default=Path("renders"))
    args = parser.parse_args()
    if not args.blender:
        parser.error("Use --blender or BLENDER_EXE to specify the Blender executable")
    directory, report = run(args.scene, args.blender, args.output)
    print(directory / "report.json")
    if report["status"] != "ok":
        print(report["error"], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
