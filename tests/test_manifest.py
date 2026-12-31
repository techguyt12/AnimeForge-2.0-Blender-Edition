import json
from pathlib import Path
import tempfile
import unittest

from blender_edition.manifest import load_manifest


class ManifestTest(unittest.TestCase):
    def _load(self, data):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "shot.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            return load_manifest(path)

    def test_example(self):
        data = json.loads(Path("examples/first_shot.json").read_text(encoding="utf-8"))
        p = self._load(data)
        self.assertEqual((p.fps, p.width, p.height), (24, 1280, 720))
        self.assertEqual(p.shots[0].end, 360)

    def test_discontinuous_shots_rejected(self):
        d = {"title": "Test", "fps": 24, "width": 1280, "height": 720,
             "shots": [{"id": "1", "start": 5, "end": 20, "blend_file": "a.blend"}]}
        with self.assertRaises(ValueError):
            self._load(d)

    def test_absolute_model_path_rejected(self):
        d = {"title": "Test", "fps": 24, "width": 1280, "height": 720,
             "shots": [{"id": "1", "start": 0, "end": 20, "blend_file": "../a.blend"}]}
        with self.assertRaises(ValueError):
            self._load(d)


if __name__ == "__main__":
    unittest.main()
