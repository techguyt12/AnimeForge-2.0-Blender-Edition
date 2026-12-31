import unittest

from stickmotion.story_room import MIN_SCORE, fingerprint
from stickmotion.story_critic import STATES
from stickmotion.performance import MOODS


class CompatibilitySmokeTest(unittest.TestCase):
    def test_port_imports(self):
        self.assertEqual(MIN_SCORE, 95)
        self.assertIn("sad", MOODS)
        self.assertTrue(STATES)
        self.assertEqual(fingerprint({"a": 1}), fingerprint({"a": 1}))


if __name__ == "__main__":
    unittest.main()
