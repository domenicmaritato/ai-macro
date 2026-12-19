import json
import unittest
from unittest.mock import patch

from macro_app import planner
from macro_app.config import DEFAULTS
from macro_app.errors import PlanError


class ParseTests(unittest.TestCase):
    def test_wrapped_object(self):
        raw = json.dumps({"steps": [{"action": "press", "key": "F5"}]})
        steps = planner.parse_steps(raw)
        self.assertEqual(steps[0]["key"], "f5")
        self.assertEqual(steps[0]["presses"], 1)

    def test_single_step_object_and_code_fence(self):
        raw = '```json\n{"action": "wait", "seconds": "2"}\n```'
        self.assertEqual(planner.parse_steps(raw), [{"action": "wait", "seconds": 2.0}])

    def test_aliases(self):
        raw = json.dumps({"steps": [{"action": "loop", "times": "Infinite", "steps": [
            {"action": "sleep", "seconds": 1}, {"action": "hotkey", "keys": ["Control", "s"]}]}]})
        step = planner.parse_steps(raw)[0]
        self.assertEqual(step["action"], "repeat")
        self.assertEqual(step["times"], "forever")
        self.assertEqual(step["steps"][0]["action"], "wait")
        self.assertEqual(step["steps"][1]["keys"], ["ctrl", "s"])

    def test_rejections(self):
        bad = [
            "not json",
            "[]",
            '{"steps": [{"action": "format_disk"}]}',
            '{"steps": [{"action": "click"}]}',
            '{"steps": [{"action": "wait", "seconds": -1}]}',
            '{"steps": [{"action": "repeat", "times": 0, "steps": [{"action": "wait", "seconds": 1}]}]}',
            '{"steps": [{"action": "repeat", "times": 3, "steps": []}]}',
            '{"steps": [{"action": "click", "target": "x", "button": "banana"}]}',
        ]
        for raw in bad:
            with self.subTest(raw=raw):
                with self.assertRaises(PlanError):
                    planner.parse_steps(raw)

    def test_nesting_limit(self):
        step = {"action": "wait", "seconds": 1}
        for _ in range(planner.MAX_DEPTH + 2):
            step = {"action": "repeat", "times": 2, "steps": [step]}
        with self.assertRaises(PlanError):
            planner.parse_steps(json.dumps({"steps": [step]}))

    def test_outline(self):
        steps = planner.parse_steps(json.dumps({"steps": [
            {"action": "repeat", "times": "forever", "steps": [
                {"action": "hold_until", "key": "w", "target": "green button"},
                {"action": "click", "target": "green button"},
                {"action": "hold", "key": "w", "seconds": 5}]}]}))
        text = planner.outline(steps)
        self.assertIn("Repeat forever:", text)
        self.assertIn("Hold w until 'green button' shows up", text)
        self.assertIn("Hold w for 5s", text)


class PlanRetryTests(unittest.TestCase):
    def test_retries_with_error_feedback(self):
        replies = ["garbage", '{"steps": [{"action": "press", "key": "enter"}]}']
        seen = []

        def fake_chat(cfg, model, messages, json_mode=False, timeout=0):
            seen.append(list(messages))
            return replies[len(seen) - 1]

        with patch("macro_app.planner.ollama.chat", fake_chat):
            steps = planner.plan(dict(DEFAULTS), "press enter", ["accept button"])
        self.assertEqual(steps[0]["key"], "enter")
        self.assertEqual(len(seen), 2)
        self.assertIn("not usable", seen[1][-1]["content"])
        self.assertIn("accept button", seen[0][0]["content"])

    def test_gives_up(self):
        with patch("macro_app.planner.ollama.chat", lambda *a, **k: "nope"):
            with self.assertRaises(PlanError):
                planner.plan(dict(DEFAULTS), "x")


if __name__ == "__main__":
    unittest.main()
