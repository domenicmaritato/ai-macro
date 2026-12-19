"""AI Macro: describe a macro in plain English; a local model builds the steps."""
import sys


def _make_windows_dpi_aware():
    """Without this, screenshots and click coordinates disagree on scaled displays."""
    if sys.platform != "win32":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main():
    _make_windows_dpi_aware()
    import tkinter as tk

    from macro_app.config import load_config
    from macro_app.gui import App

    root = tk.Tk()
    App(root, load_config())
    root.mainloop()


if __name__ == "__main__":
    main()