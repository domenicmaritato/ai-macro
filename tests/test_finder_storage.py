import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from macro_app import finder
from macro_app.config import DEFAULTS
from macro_app.storage import MacroStore, TargetStore, normalize


def screenshot_with_noise_patch():
    """800x600 grey screen with a random-looking patch (a stand-in for an icon)."""
    rng = np.random.default_rng(1)
    arr = np.full((600, 800, 3), 60, np.uint8)
    arr[200:260, 300:380] = rng.integers(0, 255, (60, 80, 3), dtype=np.uint8)
    return Image.fromarray(arr)


class HelperTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("  The   Green  Button "), "green button")

    def test_color_word(self):
        self.assertEqual(finder.color_in("the green button"), "green")
        self.assertIsNone(finder.color_in("greenhouse icon"))

    def test_find_color_each(self):
        colors = {"green": (0, 200, 0), "red": (220, 0, 0), "blue": (0, 0, 220),
                  "yellow": (240, 220, 0)}
        for name, rgb in colors.items():
            with self.subTest(color=name):
                arr = np.full((300, 400, 3), 40, np.uint8)
                arr[100:140, 150:250] = rgb
                box = finder.find_color(Image.fromarray(arr), name, 400)
                self.assertEqual(box, (150, 100, 250, 140))

    def test_color_absent_or_too_small(self):
        arr = np.full((300, 400, 3), 40, np.uint8)
        self.assertIsNone(finder.find_color(Image.fromarray(arr), "green", 400))
        arr[10:15, 10:15] = (0, 200, 0)
        self.assertIsNone(finder.find_color(Image.fromarray(arr), "green", 400))

    def test_template(self):
        img = screenshot_with_noise_patch()
        tpl = np.array(img.crop((300, 200, 380, 260)).convert("RGB"))[:, :, ::-1].copy()
        self.assertEqual(finder.find_template(img, tpl, 0.9), (300, 200, 380, 260))
        blank = Image.fromarray(np.full((600, 800, 3), 60, np.uint8))
        self.assertIsNone(finder.find_template(blank, tpl, 0.9))

    def test_parse_bbox(self):
        self.assertEqual(finder.parse_bbox('```json\n[{"bbox_2d": [10, 20, 30.5, 40]}]```'),
                         (10.0, 20.0, 30.5, 40.0))
        self.assertIsNone(finder.parse_bbox("[]"))

    def test_text_match(self):
        pts = lambda x0, y0, x1, y1: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
        results = [(pts(0, 0, 50, 20), "Cancel", 0.9), (pts(100, 100, 180, 130), "Accept", 0.9)]
        self.assertEqual(finder.best_text_match(results, "accept"), (100, 100, 180, 130))
        self.assertIsNone(finder.best_text_match(results, "Delete everything"))


class StorageTests(unittest.TestCase):
    def test_macros_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            ms = MacroStore(d)
            ms.save("My Macro!", "do things", [{"action": "wait", "seconds": 1.0}])
            self.assertEqual(ms.names(), ["My Macro!"])
            self.assertEqual(ms.load("My Macro!")["prompt"], "do things")
            ms.delete("My Macro!")
            self.assertEqual(ms.names(), [])

    def test_targets_add_remove(self):
        with tempfile.TemporaryDirectory() as d:
            ts = TargetStore(Path(d) / "t", Path(d) / "t.json")
            ts.add_image("The Gear", Image.new("RGB", (10, 10), "red"))
            self.assertEqual(ts.names(), ["gear"])
            self.assertEqual(ts.load_image("gear").shape, (10, 10, 3))
            self.assertEqual(TargetStore(Path(d) / "t", Path(d) / "t.json").names(), ["gear"])
            ts.remove("gear")
            self.assertEqual(ts.names(), [])


class FinderFlowTests(unittest.TestCase):
    """Vision finds something once, remembers it, then image matching takes over."""

    def test_vision_then_remembered(self):
        img = screenshot_with_noise_patch()
        cfg = dict(DEFAULTS, vision_min_interval=0, vision_max_side=400)  # forces a 2x downscale
        calls = []

        def fake_chat(cfg_, model, messages, json_mode=False, timeout=0):
            calls.append(model)
            return '[{"bbox_2d": [150, 100, 190, 130], "label": "gear"}]'  # half-size coords

        with tempfile.TemporaryDirectory() as d, \
                patch("macro_app.finder.screen.scale_for", return_value=1.0), \
                patch("macro_app.finder.ollama.chat", fake_chat):
            ts = TargetStore(Path(d) / "t", Path(d) / "t.json")
            f = finder.Finder(cfg, ts, log=lambda m: None)
            m = f.find("settings gear icon", img=img)
            self.assertEqual((m.source, m.x, m.y), ("vision", 340, 230))
            self.assertTrue(ts.items["settings gear icon"]["learned"])
            m2 = f.find("settings gear icon", img=img)
            self.assertEqual((m2.source, m2.x, m2.y), ("image", 340, 230))
            self.assertEqual(len(calls), 1)   # second find never touched the model

    def test_color_and_scale(self):
        arr = np.full((600, 800, 3), 40, np.uint8)
        arr[100:140, 200:300] = (0, 200, 0)
        with patch("macro_app.finder.screen.scale_for", return_value=2.0):
            f = finder.Finder(dict(DEFAULTS), TargetStore.__new__(TargetStore), log=lambda m: None)
            f.targets.items = {}
            m = f.find("the green button", img=Image.fromarray(arr))
        self.assertEqual((m.source, m.x, m.y), ("color:green", 125, 60))   # pixel centre / 2

    def test_vision_rejects_huge_boxes(self):
        img = screenshot_with_noise_patch()
        with patch("macro_app.finder.ollama.chat", lambda *a, **k: "[0, 0, 800, 600]"):
            f = finder.Finder(dict(DEFAULTS, vision_max_side=2000), None, log=lambda m: None)
            self.assertIsNone(f._ask_vision("whole screen", img))


if __name__ == "__main__":
    unittest.main()
