"""The window model: validation, YAML round trip."""

import tempfile
import unittest
from pathlib import Path

from godox_control.gui.model import LightState, load, load_file, save


class ModelTests(unittest.TestCase):
    def test_default_state_is_valid(self):
        state = LightState()
        self.assertEqual(state.brightness, 100.0)
        self.assertEqual(state.cct, 5600)
        self.assertEqual(state.effect, 0)
        self.assertEqual(state.fan, 0)

    def test_validation(self):
        with self.assertRaises(ValueError):
            LightState(brightness=101)
        with self.assertRaises(ValueError):
            LightState(cct=1000)
        with self.assertRaises(ValueError):
            LightState(effect=12)
        with self.assertRaises(ValueError):
            LightState(fan=5)

    def test_round_trip(self):
        state = LightState(brightness=42.5, cct=4800, effect=3, fan=2)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "light.yaml"
            save(state, path)
            loaded = load_file(path)
        self.assertEqual(loaded.brightness, 42.5)
        self.assertEqual(loaded.cct, 4800)
        self.assertEqual(loaded.effect, 3)
        self.assertEqual(loaded.fan, 2)

    def test_load_missing_file_defaults(self):
        state = load("")
        self.assertEqual(state.brightness, 100.0)


if __name__ == "__main__":
    unittest.main()
