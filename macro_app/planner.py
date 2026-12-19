"""Turns a plain-English request into a validated list of steps using the local model."""
from __future__ import annotations

import json
import re

from . import ollama
from .errors import PlanError

MAX_DEPTH = 5

KEY_ALIASES = {
    "control": "ctrl", "return": "enter", "escape": "esc", "spacebar": "space",
    "arrowup": "up", "arrowdown": "down", "arrowleft": "left", "arrowright": "right",
    "del": "delete", "windows": "win",
}
ACTION_ALIASES = {
    "key": "press", "keypress": "press", "tap": "press", "sleep": "wait", "delay": "wait",
    "pause": "wait", "loop": "repeat", "hold_key": "hold", "write": "type",
    "keys": "hotkey", "shortcut": "hotkey",
}
FOREVER_WORDS = {"forever", "infinite", "inf", "always", "loop", "endless", "infinity"}

_KEYS = "unset"


def _known_keys():
    """pyautogui's list of valid key names, or None if it can't be loaded (headless/tests)."""
    global _KEYS
    if _KEYS == "unset":
        try:
            import pyautogui
            _KEYS = set(pyautogui.KEYBOARD_KEYS)
        except Exception:
            _KEYS = None
    return _KEYS


# ---------------------------------------------------------------- validation

def _key(value, action):
    if value == " ":
        return "space"
    if not isinstance(value, str) or not value.strip():
        raise PlanError(f"'{action}' needs a key name like 'w' or 'enter'")
    k = KEY_ALIASES.get(value.strip().lower(), value.strip().lower())
    known = _known_keys()
    if known is not None and k not in known:
        raise PlanError(f"'{value}' isn't a key name I know. Use names like "
                        "'w', 'enter', 'space', 'f5', 'ctrl'")
    return k


def _num(step, field, minimum=0.0, required=True, default=None):
    v = step.get(field, default)
    if v is None:
        if required:
            raise PlanError(f"'{step['action']}' needs '{field}'")
        return None
    if isinstance(v, bool):
        raise PlanError(f"'{field}' must be a number")
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise PlanError(f"'{field}' must be a number, got {v!r}")
    if v < minimum:
        raise PlanError(f"'{field}' must be at least {minimum:g}")
    return v


def _target(step):
    t = step.get("target")
    if not isinstance(t, str) or not t.strip():
        raise PlanError(f"'{step['action']}' needs a 'target' like \"green button\"")
    return t.strip()


def _int_or_default(v, default):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def normalize_step(step, depth=0):
    """Check one step and return a clean copy. Raises PlanError with a fixable message."""
    if not isinstance(step, dict):
        raise PlanError("each step must be a JSON object")
    action = str(step.get("action", "")).strip().lower()
    action = ACTION_ALIASES.get(action, action)
    step = {**step, "action": action}
    out = {"action": action}

    if action == "type":
        text = step.get("text")
        if text is None or isinstance(text, (dict, list)):
            raise PlanError("'type' needs 'text'")
        out["text"] = str(text)
        out["interval"] = _num(step, "interval", required=False, default=0.02)
    elif action == "press":
        out["key"] = _key(step.get("key"), action)
        out["presses"] = max(1, _int_or_default(step.get("presses"), 1))
    elif action == "hotkey":
        keys = step.get("keys")
        if not isinstance(keys, list) or not keys:
            raise PlanError("'hotkey' needs 'keys' as a list, e.g. [\"ctrl\", \"s\"]")
        out["keys"] = [_key(k, action) for k in keys]
    elif action == "wait":
        out["seconds"] = _num(step, "seconds")
    elif action == "click":
        out["target"] = _target(step)
        button = str(step.get("button", "left")).lower()
        if button not in ("left", "right", "middle"):
            raise PlanError("'button' must be left, right or middle")
        out["button"] = button
        out["clicks"] = max(1, _int_or_default(step.get("clicks"), 1))
        out["timeout"] = _num(step, "timeout", minimum=0.1, required=False)
    elif action in ("wait_for", "wait_until_gone"):
        out["target"] = _target(step)
        out["timeout"] = _num(step, "timeout", minimum=0.1, required=False)
    elif action == "hold":
        out["key"] = _key(step.get("key"), action)
        out["seconds"] = _num(step, "seconds")
    elif action == "hold_until":
        out["key"] = _key(step.get("key"), action)
        out["target"] = _target(step)
        out["timeout"] = _num(step, "timeout", minimum=0.1, required=False)
    elif action == "scroll":
        out["amount"] = int(_num(step, "amount", minimum=-100000))
    elif action == "repeat":
        if depth + 1 > MAX_DEPTH:
            raise PlanError("repeats are nested too deeply")
        times = step.get("times")
        if isinstance(times, str) and times.strip().lower() in FOREVER_WORDS:
            out["times"] = "forever"
        else:
            if times is None or isinstance(times, bool):
                raise PlanError("'repeat' needs 'times' (a number or \"forever\")")
            try:
                n = int(float(times))
            except (TypeError, ValueError):
                raise PlanError(f"'times' must be a number or \"forever\", got {times!r}")
            if not 1 <= n <= 1_000_000:
                raise PlanError("'times' must be between 1 and 1000000")
            out["times"] = n
        inner = step.get("steps")
        if not isinstance(inner, list) or not inner:
            raise PlanError("'repeat' needs a non-empty 'steps' list")
        out["steps"] = [normalize_step(s, depth + 1) for s in inner]
    else:
        raise PlanError(f"unknown action {action!r}. Allowed: type, press, hotkey, wait, "
                        "click, wait_for, wait_until_gone, hold, hold_until, scroll, repeat")

    return {k: v for k, v in out.items() if v is not None}


def parse_steps(raw: str) -> list:
    """Parse the model's reply into a validated list of steps."""
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise PlanError(f"that wasn't valid JSON ({e})")
    if isinstance(data, dict):
        if "steps" in data:
            data = data["steps"]
        elif "action" in data:
            data = [data]
        else:
            raise PlanError('expected an object like {"steps": [...]}')
    if not isinstance(data, list) or not data:
        raise PlanError("there were no steps")
    return [normalize_step(s) for s in data]


# ---------------------------------------------------------------- display

def describe(s: dict) -> str:
    a = s["action"]
    if a == "type":
        return f'Type "{s["text"]}"'
    if a == "press":
        n = f' x{s["presses"]}' if s.get("presses", 1) > 1 else ""
        return f'Press {s["key"]}{n}'
    if a == "hotkey":
        return "Press " + "+".join(s["keys"])
    if a == "wait":
        return f'Wait {s["seconds"]:g}s'
    if a == "click":
        extra = ""
        if s.get("button", "left") != "left":
            extra += f' ({s["button"]}-click)'
        if s.get("clicks", 1) > 1:
            extra += f' x{s["clicks"]}'
        return f"Click '{s['target']}'{extra}"
    if a == "wait_for":
        return f"Wait until '{s['target']}' shows up"
    if a == "wait_until_gone":
        return f"Wait until '{s['target']}' goes away"
    if a == "hold":
        return f'Hold {s["key"]} for {s["seconds"]:g}s'
    if a == "hold_until":
        return f"Hold {s['key']} until '{s['target']}' shows up"
    if a == "scroll":
        return f'Scroll {s["amount"]}'
    return a


def outline(steps: list, indent: int = 0) -> str:
    """Human-readable version of a plan, one line per step."""
    pad = "    " * indent
    lines = []
    for s in steps:
        if s["action"] == "repeat":
            n = "forever" if s["times"] == "forever" else f'{s["times"]} times'
            lines.append(f"{pad}Repeat {n}:")
            lines.append(outline(s["steps"], indent + 1))
        else:
            lines.append(f"{pad}- {describe(s)}")
    return "\n".join(lines)


# ---------------------------------------------------------------- the model call

SYSTEM_PROMPT = """You turn a plain-English request into a list of computer-control steps.
Reply with ONLY a JSON object: {"steps": [ ... ]}

Allowed steps (use exactly these action names):
{"action":"type","text":"hello"}                                    type text
{"action":"press","key":"enter","presses":1}                        tap one key
{"action":"hotkey","keys":["ctrl","s"]}                             key combination
{"action":"wait","seconds":2}                                       pause
{"action":"click","target":"green button"}                          click something on screen
{"action":"wait_for","target":"green button","timeout":600}         wait until something appears
{"action":"wait_until_gone","target":"loading bar"}                 wait until it disappears
{"action":"hold","key":"w","seconds":5}                             hold a key down for a while
{"action":"hold_until","key":"w","target":"green button"}           hold a key until something appears
{"action":"scroll","amount":-300}                                   scroll (negative = down)
{"action":"repeat","times":10,"steps":[ ... ]}                      repeat steps; times is a number or "forever"

Rules:
- A target is a short noun phrase. A coloured thing: "green button". Words shown on screen: "text:Accept". Anything else: a short description like "settings gear icon". If the request uses a name from the known list, use it exactly.
- Key names are lowercase: w a s d enter space esc tab shift ctrl alt f1..f12 up down left right.
- "keep doing that", "forever", "until I stop" mean "times": "forever".
- "every N seconds" means a wait of N seconds inside the repeat.
- Only include what was asked for. Do not invent extra steps.

Known taught targets: <<KNOWN>>

Examples:

Request: Press F5 every 10 seconds, 20 times.
{"steps":[{"action":"repeat","times":20,"steps":[{"action":"press","key":"f5"},{"action":"wait","seconds":10}]}]}

Request: Hold W. When the green button shows up, click it, then hold W for 5 seconds. Keep doing that.
{"steps":[{"action":"repeat","times":"forever","steps":[{"action":"hold_until","key":"w","target":"green button"},{"action":"click","target":"green button"},{"action":"hold","key":"w","seconds":5}]}]}

Request: Type "hello" and press enter, 5 times, one second apart.
{"steps":[{"action":"repeat","times":5,"steps":[{"action":"type","text":"hello"},{"action":"press","key":"enter"},{"action":"wait","seconds":1}]}]}

Request: Click the button that says Accept whenever it appears.
{"steps":[{"action":"repeat","times":"forever","steps":[{"action":"wait_for","target":"text:Accept"},{"action":"click","target":"text:Accept"},{"action":"wait","seconds":1}]}]}
"""


def plan(cfg: dict, prompt: str, known_targets=()) -> list:
    """Ask the local model for a plan; if it's invalid, show it the error and retry."""
    known = ", ".join(known_targets) if known_targets else "none"
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT.replace("<<KNOWN>>", known)},
        {"role": "user", "content": f"Request: {prompt}"},
    ]
    last_error = None
    for _ in range(int(cfg.get("plan_retries", 2)) + 1):
        raw = ollama.chat(cfg, cfg["planner_model"], messages, json_mode=True)
        try:
            return parse_steps(raw)
        except PlanError as e:
            last_error = e
            messages.append({"role": "assistant", "content": raw})
            messages.append({"role": "user", "content":
                             f"That was not usable: {e}. Reply again with corrected JSON only."})
    raise PlanError(f"The model couldn't make a valid plan ({last_error}). "
                    "Try rewording the request a bit simpler.")
