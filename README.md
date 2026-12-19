# AI Macro

Describe a macro in plain English. A **local** AI (Ollama, nothing sent to Claude/ChatGPT) turns it
into steps, and ordinary code carries them out with your keyboard and mouse.

> "Hold W. When the green button shows up, click it, then hold W for 5 seconds. Keep doing that."

The AI never touches your mouse or keyboard. It only writes a list of steps; the app checks that
list against a fixed set of allowed actions and then runs it. You see the plan before it starts.

## Setup (once)

1. **Python 3.10+** from python.org. On Linux also `sudo apt install python3-tk` (and use an X11 session).
2. **Ollama** from https://ollama.com, then in a terminal:
   ```
   ollama pull qwen2.5:7b        # reads your sentence and writes the steps
   ollama pull qwen2.5vl:7b      # optional: finds things by description (wants ~8 GB VRAM)
   ```
3. **Open this folder in VS Code** (File > Open Folder), then open a terminal (Ctrl+`) and run:
   ```
   python -m venv .venv
   # Windows:  .venv\Scripts\activate        Mac/Linux:  source .venv/bin/activate
   pip install -r requirements.txt
   ```
   If VS Code asks which interpreter to use, pick the one in `.venv`.
4. **Run it:** press **F5** (or `python main.py`).

Mac only: allow your terminal / VS Code under System Settings > Privacy & Security >
**Accessibility**, **Screen Recording** and **Input Monitoring**.

## Using it

1. Type what you want. Press **Preview only** to see the plan, or **Plan + Run**.
2. A countdown starts (default 5 s). **Click into the window you want to control.**
3. Stop any time with the red **STOP** button, the **F8** key, or by slamming the mouse into a screen corner.
4. Like a plan? Type a name and **Save macro**. Saved macros run instantly without the AI.

### How "the green button" is found

The first rule that applies wins:

| You say | How it's found | Speed |
|---|---|---|
| a name you taught (Teach tab: type a name, drag a box around it once) | image matching | instant |
| `text:Accept` / "the button that says Accept" | OCR (needs `pip install -r requirements-optional.txt`) | ~1-3 s |
| a colour word: red orange yellow green blue purple pink | colour blob | instant |
| anything else ("the settings gear") | local vision model; result is remembered as an image, so it's instant next time | 1-5 s first time |

Nothing ever needs to be uploaded or screenshotted by the user.

### Things you can ask for

type text, press keys, key combos (Ctrl+S), wait, click (left/right/double), scroll, wait until
something appears or disappears, hold a key for N seconds, hold a key *until* something appears,
and repeat any of that N times or forever.

## Settings worth knowing

Edit in the Settings tab, or `data/config.json` (created on first run):

- **Game mode (DirectInput)**: many games ignore normal key presses. Tick this on Windows. Some online games forbid automation, so check the rules.
- `vision_coord_space`: if vision-found clicks land in the wrong place, change `"pixels"` to `"relative_1000"`.
- `color_min_area`, `image_confidence`: raise if it finds false matches, lower if it misses.
- `stop_hotkey`: default `f8`.

## When something misbehaves

Run the finder on its own and look at the picture it saves:

```
python test_find.py "green button"      # saves data/debug/last_find.png with a red box
```

Run the tests: `python -m unittest discover -s tests -t .` (or use VS Code's Testing panel).

| Problem | Fix |
|---|---|
| "Can't reach Ollama" | Open the Ollama app or run `ollama serve` |
| "doesn't have the model" | `ollama pull <name shown>` |
| Model keeps producing bad plans | Reword shorter, or try `llama3.1:8b` in Settings |
| Keys do nothing in a game | Tick Game mode |
| Clicks land in the wrong spot | Windows display scaling is handled; on a multi-monitor setup only the primary screen is searched |
| Vision finds the wrong thing | Forget it in the Teach tab, then Teach it yourself |

## Layout

```
main.py              start here
test_find.py         debug a target
macro_app/
  planner.py         sentence -> validated steps (Ollama)
  runner.py          executes steps, always releases held keys
  finder.py          image / OCR / colour / vision lookup
  inputs.py          pyautogui / pydirectinput wrapper
  gui.py             the window
  storage.py         taught targets + saved macros (in data/)
tests/               unit tests (no screen or Ollama needed)
```
