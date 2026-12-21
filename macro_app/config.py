from __future__ import annotations

import json
import math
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
    "planner_model": "qwen2.5:7b",
    "vision_model": "qwen2.5vl:7b",
    "plan_retries": 2,

    # --- input ---
    "use_directinput": False,
    "stop_hotkey": "f8",
    "countdown_seconds": 5,
    "randomness_enabled": True,
    "randomness_min": 0.10,
    "randomness_max": 0.20,

    # --- finding things on screen ---
    "image_confidence": 0.85,
    "color_min_area": 400,
    "poll_interval": 0.3,
    "click_timeout": 5,
    "default_timeout": 600,
    "ocr_gpu": False,

    # --- vision fallback ---
    "vision_enabled": True,
    "vision_auto_save": True,
    "vision_coord_space": "pixels",
    "vision_max_side": 1280,
    "vision_min_interval": 1.5,
}


def validate_randomness(minimum, maximum) -> tuple[float, float]:
    try:
        low, high = float(minimum), float(maximum)
    except (ValueError, TypeError):
        raise ValueError("Enter numeric minimum and maximum delays.") from None
    if not (math.isfinite(low) and math.isfinite(high)):
        raise ValueError("Delays must be finite numbers.")
    if not 0 <= low <= high <= 10:
        raise ValueError("Use delays from 0 to 10 seconds, with minimum <= maximum.")
    return low, high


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
