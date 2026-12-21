# AI Macro

A Python macro program that uses AI to turn plain English instructions into keyboard and mouse actions. I built this using Ollama so everything runs locally without needing an API key or an internet connection after setup.

For example, you can type:

> Hold W until the green button appears, click it, then hold W for 5 seconds and repeat.

The AI generates a list of instructions, and the program executes them. You can preview the instructions before running them or save them as a macro to use later.

# Recommended Specs

RTX 4060 Ti
16 GB of VRAM

## Demo

https://github.com/user-attachments/assets/0e0d2f43-84f1-4185-9e0b-f88cedd3dd18

## Features

- Generate macros using plain English
- Automate keyboard and mouse inputs
- Find objects on the screen using image matching, colors, OCR, or AI vision
- Save and reuse macros without running the AI again
- Repeat actions a certain number of times or indefinitely
- DirectInput support for games that don't recognize normal keyboard inputs
- Runs locally using Ollama

## Installation

### Requirements

- Python 3.10 or newer
- [Ollama](https://ollama.com)
- VS Code (optional)

### Setup

Install the main AI model:

```bash
ollama pull qwen2.5:7b
```

If you want to use AI vision for finding objects on the screen, install this model too:

```bash
ollama pull qwen2.5vl:7b
```

The vision model is optional and works best with around 8 GB of VRAM.

Open the project folder in VS Code and create a virtual environment:

```bash
python -m venv .venv
```

Activate it on Windows:

```bash
.venv\Scripts\activate
```

Or on Mac/Linux:

```bash
source .venv/bin/activate
```

Install the dependencies:

```bash
pip install -r requirements.txt
```

For optional OCR support:

```bash
pip install -r requirements-optional.txt
```

On Linux, you may also need to install Tkinter and use an X11 session:

```bash
sudo apt install python3-tk
```

On Mac, make sure your terminal or VS Code has Accessibility, Screen Recording, and Input Monitoring permissions.

## Running the Program

```bash
python main.py
```

You can also press F5 in VS Code.

## How to Use

1. Enter a description of the macro you want to create.
2. Click Preview only to check the generated instructions or Plan + Run to start it.
3. Switch to the window you want to automate during the countdown.
4. Press F8, click STOP, or move your mouse into a screen corner to stop the macro.
5. If the macro works, give it a name and save it for later.

## Screen Detection

The program uses a few different methods to find things on the screen.

| Method | How it works |
|---|---|
| Image matching | Matches an image saved through the Teach tab |
| OCR | Finds specific text on the screen |
| Color detection | Finds objects based on their color |
| AI vision | Uses a local vision model to find objects based on a description |

The program tries these methods in order. Objects found using AI vision are saved as images so they can be found faster the next time.

## Supported Actions

- Typing text
- Pressing and holding keys
- Keyboard shortcuts
- Left, right, and double clicking
- Scrolling
- Waiting for a set amount of time
- Waiting for an object to appear or disappear
- Repeating actions

## Settings

Settings can be changed through the Settings tab or directly in `data/config.json`.

- `vision_coord_space` - Coordinate format used by the vision model.
- `color_min_area` - Minimum size of a detected color.
- `image_confidence` - How closely an image needs to match.
- `stop_hotkey` - Key used to stop a macro (F8 by default).
- Game mode - Uses DirectInput instead of normal keyboard inputs on Windows.

Some games do not allow macros or automation, so check their rules before using it.

## Troubleshooting

If Ollama isn't connecting, make sure it's running:

```bash
ollama serve
```

If a model is missing, install it using `ollama pull` followed by the model name.

If the AI generates incorrect instructions, try simplifying your prompt or switching to another model such as `llama3.1:8b`.

If screen detection isn't working, you can test it separately:

```bash
python test_find.py "green button"
```

This saves a debug image to `data/debug/last_find.png` showing what the program detected.

Currently, screen detection only searches the primary monitor.

## Running Tests

```bash
python -m unittest discover -s tests -t .
```

## Project Structure

```
ai-macro/
├── main.py
├── test_find.py
├── requirements.txt
├── requirements-optional.txt
├── macro_app/
│   ├── planner.py
│   ├── runner.py
│   ├── finder.py
│   ├── inputs.py
│   ├── gui.py
│   ├── storage.py
│   ├── config.py
│   ├── ollama.py
│   ├── screen.py
│   └── errors.py
├── data/
└── tests/
```

## Built With

- Python
- Tkinter
- Ollama
- PyAutoGUI
- PyDirectInput
