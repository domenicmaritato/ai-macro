"""Debug helper: where does the finder think a target is right now?

    python test_find.py "green button"
    python test_find.py "text:Accept"
    python test_find.py "settings gear icon"

Takes a screenshot, draws a red box where it found the target and saves it to
data/debug/last_find.png. Use this to tune colours, confidence, or vision settings.
"""
import argparse
import time

from PIL import ImageDraw

from macro_app import screen
from macro_app.config import DEBUG_DIR, load_config
from macro_app.errors import AppError
from macro_app.finder import Finder
from macro_app.storage import TargetStore


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--delay", type=float, default=3,
                    help="seconds to wait so you can switch windows (default 3)")
    ap.add_argument("--no-vision", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    if args.no_vision:
        cfg["vision_enabled"] = False
    cfg["vision_min_interval"] = 0
    finder = Finder(cfg, TargetStore())

    print(f"Looking in {args.delay:g}s... switch to the window you want to check.")
    time.sleep(args.delay)
    img = screen.grab()
    started = time.time()
    try:
        match = finder.find(args.target, img=img)
    except AppError as e:
        print(f"Problem: {e}")
        return
    took = time.time() - started

    if not match:
        print(f"Not found ({took:.2f}s).")
    else:
        print(f"Found via {match.source} at click position ({match.x}, {match.y}) in {took:.2f}s")
        ImageDraw.Draw(img).rectangle(match.box, outline="red", width=4)
    DEBUG_DIR.mkdir(parents=True, exist_ok=True)
    out = DEBUG_DIR / "last_find.png"
    img.save(out)
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
