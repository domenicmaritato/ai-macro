from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
TARGETS_DIR = DATA_DIR / "targets"
MACROS_DIR = DATA_DIR / "macros"
DEBUG_DIR = DATA_DIR / "debug"
CONFIG_FILE = DATA_DIR / "config.json"

DEFAULTS = {
    # --- local AI (Ollama) ---
    "ollama_url": "http://localhost:11434",
    "planner_model": "qwen2.5:7b",       # turns your sentence into steps
    "vision_model": "qwen2.5vl:7b",      # finds things by description (fallback)
    "plan_retries": 2,                   # re-ask the model this many times if its JSON is bad

    # --- input ---
    "use_directinput": False,            # Windows games: use pydirectinput instead of pyautogui
    "stop_hotkey": "f8",                 # global stop key (needs pynput)
    "countdown_seconds": 5,              # time to click into the target window before it starts

    # --- finding things on screen ---
    "image_confidence": 0.85,            # 0..1, how closely a taught image must match
    "color_min_area": 400,               # smallest blob (pixels) that counts as "the green button"
    "poll_interval": 0.3,                # seconds between screen checks while waiting
    "click_timeout": 5,                  # how long a click waits for its target to appear
    "default_timeout": 600,              # how long wait_for / hold_until wait by default
    "ocr_gpu": False,

    # --- vision fallback ---
    "vision_enabled": True,
    "vision_auto_save": True,            # remember what vision found as a fast image template
    "vision_coord_space": "pixels",      # or "relative_1000" if clicks land in the wrong place
    "vision_max_side": 1280,             # screenshots are shrunk to this before the model sees them
    "vision_min_interval": 1.5,          # don't ask the vision model more often than this
}


def ensure_dirs() -> None:
    for d in (DATA_DIR, TARGETS_DIR, MACROS_DIR, DEBUG_DIR):
        d.mkdir(parents=True, exist_ok=True)


def load_config() -> dict:
    ensure_dirs()
    cfg = dict(DEFAULTS)
    if CONFIG_FILE.exists():
        try:
            cfg.update(json.loads(CONFIG_FILE.read_text("utf-8")))
        except json.JSONDecodeError:
            pass
    else:
        save_config(cfg)
    return cfg


def save_config(cfg: dict) -> None:
    ensure_dirs()
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2), "utf-8")
