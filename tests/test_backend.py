import json
from pathlib import Path
import struct
import tempfile
import unittest

from blender_edition.backend import read_scene, run


DEMO = Path(__file__).resolve().parents[1] / "examples" / "local_demo.json"


class BackendTest(unittest.TestCase):
    def test_example_is_valid(self):
        scene = read_scene(DEMO)
        self.assertEqual((scene["width"], scene["height"]), (1280, 720))
        self.assertEqual((scene["start"], scene["end"]), (1, 4))

    def test_invalid_frame_range(self):
        scene = read_scene(DEMO)
        scene["end"] = 0
        with tempfile.TemporaryDirectory() as temp:
            manifest = Path(temp) / "scene.json"
            manifest.write_text(json.dumps(scene), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "end must be at least start"):
                read_scene(manifest)

    def test_missing_project_is_reported_before_blender_starts(self):
        self.check_missing_asset({"project": "missing.blend"})

    def test_missing_collection_source_is_reported(self):
        self.check_missing_asset({"collections": [{"file": "missing.blend", "name": "Actors"}]})

    def check_missing_asset(self, updates):
        scene = read_scene(DEMO)
        scene.update(updates)
        with tempfile.TemporaryDirectory() as temp:
            manifest = Path(temp) / "scene.json"
            manifest.write_text(json.dumps(scene), encoding="utf-8")
            run_dir, report = run(manifest, "unused-blender", Path(temp) / "runs")
            self.assertEqual(report["status"], "failed")
            self.assertIn("missing.blend", report["error"])
            self.assertNotIn("exit_code", report)
            self.assertTrue((run_dir / "report.json").is_file())

    def test_missing_blender_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            run_dir, report = run(DEMO, Path(temp) / "missing-blender", temp)
            self.assertEqual(report["status"], "failed")
            self.assertIn("missing-blender", report["error"])
            self.assertTrue((run_dir / "blender.log").is_file())


class DemoValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        path = os.environ.get("ANIMEFORGE_DEMO_RUN")
        if not path:
            raise unittest.SkipTest("Set ANIMEFORGE_DEMO_RUN to the rendered demo directory")
        cls.directory = Path(path)
        cls.report = json.loads((cls.directory / "report.json").read_text(encoding="utf-8"))

    def test_timeline_and_animation(self):
        report = self.report
        self.assertEqual(report["status"], "ok")
        self.assertEqual((report["start"], report["end"], report["fps"]), (1, 4, 24))
        for name in ("Performer", "Camera"):
            self.assertLess(report["samples"]["1"][name][0], 0)
            self.assertGreater(report["samples"]["4"][name][0], 0)

    def test_render_artifacts(self):
        self.assertEqual(
            set(self.report["artifacts"]),
            {"scene.blend", "still.png", "shot.mp4"} |
            {f"frame_{frame:04}.png" for frame in range(1, 5)},
        )
        for name in self.report["artifacts"]:
            path = self.directory / name
            self.assertGreater(path.stat().st_size, 0)
            with path.open("rb") as stream:
                header = stream.read(24)
            if path.suffix == ".png":
                self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", header[16:24]), (1280, 720))
            elif path.suffix == ".mp4":
                self.assertEqual(header[4:8], b"ftyp")
        self.assertNotEqual(
            (self.directory / "frame_0001.png").read_bytes(),
            (self.directory / "frame_0004.png").read_bytes(),
        )
