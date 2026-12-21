"""The little always-on-top window."""
from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from . import planner, screen
from .config import save_config, validate_randomness
from .errors import AppError
from .finder import Finder
from .runner import Runner
from .storage import MacroStore, TargetStore


class App:
    def __init__(self, root: tk.Tk, cfg: dict):
        self.root, self.cfg = root, cfg
        self.ui_q: queue.Queue = queue.Queue()
        self.targets = TargetStore()
        self.macros = MacroStore()
        self.finder = Finder(cfg, self.targets, log=self.log)
        self.runner = Runner(cfg, self.finder, self.log)
        self.current_steps = None
        self.current_prompt = ""
        self.busy = False
        self._build()
        self._refresh_lists()
        self._start_hotkey()
        self.root.after(50, self._pump)
        self.log("Ready. Describe what you want, then press Plan + Run.")

    # ------------------------------------------------------------ thread-safe UI plumbing
    def _pump(self):
        try:
            while True:
                self.ui_q.get_nowait()()
        except queue.Empty:
            pass
        self.root.after(50, self._pump)

    def log(self, msg: str):
        print(msg)
        self.ui_q.put(lambda m=msg: self._append_log(m))

    def _append_log(self, msg: str):
        self.log_box.configure(state="normal")
        self.log_box.insert("end", msg + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    # ------------------------------------------------------------ layout
    def _build(self):
        r = self.root
        r.title("AI Macro")
        r.attributes("-topmost", True)
        r.geometry("620x930")
        pad = {"padx": 8, "pady": 4}

        ttk.Label(r, text="What should it do?").pack(anchor="w", **pad)
        self.prompt = tk.Text(r, height=4, wrap="word")
        self.prompt.pack(fill="x", **pad)
        self.prompt.insert(
            "1.0", "Hold W. When the green button shows up, click it, "
                   "then hold W for 5 seconds. Keep doing that.")

        bar = ttk.Frame(r)
        bar.pack(fill="x", **pad)
        self.run_btn = ttk.Button(bar, text="Plan + Run", command=lambda: self._go(True))
        self.run_btn.pack(side="left")
        self.preview_btn = ttk.Button(bar, text="Preview only", command=lambda: self._go(False))
        self.preview_btn.pack(side="left", padx=6)
        stop_text = f"STOP ({self.cfg['stop_hotkey'].upper()})"
        tk.Button(bar, text=stop_text, fg="white", bg="#c0392b", activebackground="#e74c3c",
                  command=self.stop).pack(side="right")

        ttk.Label(r, text="Plan").pack(anchor="w", **pad)
        self.plan_box = tk.Text(r, height=9, wrap="word", state="disabled")
        self.plan_box.pack(fill="x", **pad)

        save_row = ttk.Frame(r)
        save_row.pack(fill="x", **pad)
        ttk.Label(save_row, text="Save this plan as:").pack(side="left")
        self.macro_name = ttk.Entry(save_row, width=24)
        self.macro_name.pack(side="left", padx=6)
        ttk.Button(save_row, text="Save macro", command=self._save_macro).pack(side="left")

        tabs = ttk.Notebook(r)
        tabs.pack(fill="x", **pad)
        self._build_macros_tab(tabs)
        self._build_targets_tab(tabs)
        self._build_settings_tab(tabs)

        ttk.Label(r, text="Log").pack(anchor="w", **pad)
        self.log_box = tk.Text(r, height=10, wrap="word", state="disabled")
        self.log_box.pack(fill="both", expand=True, **pad)

    def _build_macros_tab(self, tabs):
        f = ttk.Frame(tabs)
        tabs.add(f, text="Saved macros")
        self.macro_list = tk.Listbox(f, height=5, exportselection=False)
        self.macro_list.pack(side="left", fill="both", expand=True, padx=6, pady=6)
        col = ttk.Frame(f)
        col.pack(side="left", padx=6)
        ttk.Button(col, text="Run", command=self._run_saved).pack(fill="x", pady=2)
        ttk.Button(col, text="Load", command=self._load_saved).pack(fill="x", pady=2)
        ttk.Button(col, text="Delete", command=self._delete_saved).pack(fill="x", pady=2)

    def _build_targets_tab(self, tabs):
        f = ttk.Frame(tabs)
        tabs.add(f, text="Teach it things")
        top = ttk.Frame(f)
        top.pack(fill="x", padx=6, pady=6)
        ttk.Label(top, text="Name:").pack(side="left")
        self.teach_name = ttk.Entry(top, width=22)
        self.teach_name.pack(side="left", padx=6)
        ttk.Button(top, text="Teach (drag a box)", command=self._teach).pack(side="left")
        ttk.Label(f, text="Colour words (\"green button\") work without teaching. "
                          "(auto) = remembered by the vision model.",
                  wraplength=540).pack(anchor="w", padx=6)
        row = ttk.Frame(f)
        row.pack(fill="x", padx=6, pady=6)
        self.target_list = tk.Listbox(row, height=4, exportselection=False)
        self.target_list.pack(side="left", fill="both", expand=True)
        ttk.Button(row, text="Forget", command=self._delete_target).pack(side="left", padx=6)

    def _build_settings_tab(self, tabs):
        f = ttk.Frame(tabs)
        tabs.add(f, text="Settings")
        self.var_di = tk.BooleanVar(value=self.cfg["use_directinput"])
        self.var_vision = tk.BooleanVar(value=self.cfg["vision_enabled"])
        self.var_autosave = tk.BooleanVar(value=self.cfg["vision_auto_save"])
        ttk.Checkbutton(f, text="Game mode (DirectInput, Windows only)",
                        variable=self.var_di).grid(row=0, column=0, columnspan=2, sticky="w", padx=6, pady=2)
        ttk.Checkbutton(f, text="Use vision model for things I haven't taught",
                        variable=self.var_vision).grid(row=1, column=0, columnspan=2, sticky="w", padx=6, pady=2)
        ttk.Checkbutton(f, text="Remember what vision finds",
                        variable=self.var_autosave).grid(row=2, column=0, columnspan=2, sticky="w", padx=6, pady=2)
        self.var_planner = tk.StringVar(value=self.cfg["planner_model"])
        self.var_vmodel = tk.StringVar(value=self.cfg["vision_model"])
        self.var_count = tk.StringVar(value=str(self.cfg["countdown_seconds"]))
        for i, (label, var) in enumerate([("Planner model", self.var_planner),
                                          ("Vision model", self.var_vmodel),
                                          ("Countdown (s)", self.var_count)], start=3):
            ttk.Label(f, text=label).grid(row=i, column=0, sticky="w", padx=6, pady=2)
            ttk.Entry(f, textvariable=var, width=26).grid(row=i, column=1, sticky="w", pady=2)
        self.var_random = tk.BooleanVar(value=self.cfg.get("randomness_enabled", True))
        self.var_random_min = tk.StringVar(value=str(self.cfg.get("randomness_min", 0.10)))
        self.var_random_max = tk.StringVar(value=str(self.cfg.get("randomness_max", 0.20)))

        ttk.Separator(f, orient="horizontal").grid(
            row=6, column=0, columnspan=2, sticky="ew", padx=6, pady=5)
        ttk.Checkbutton(f, text="Enable input timing randomness",
                        variable=self.var_random).grid(
            row=7, column=0, columnspan=2, sticky="w", padx=6, pady=2)
        for i, (label, var) in enumerate([
            ("Minimum extra delay (s)", self.var_random_min),
            ("Maximum extra delay (s)", self.var_random_max),
        ], start=8):
            ttk.Label(f, text=label).grid(row=i, column=0, sticky="w", padx=6, pady=2)
            ttk.Spinbox(f, textvariable=var, from_=0.0, to=10.0, increment=0.01,
                        format="%.2f", width=12).grid(row=i, column=1, sticky="w", pady=2)
        ttk.Label(f, text="Extra delay between inputs. Changes apply to the next run.",
                  wraplength=540).grid(row=10, column=0, columnspan=2,
                                       sticky="w", padx=6, pady=2)
        ttk.Button(f, text="Save settings", command=self._save_settings).grid(
            row=11, column=0, columnspan=2, sticky="w", padx=6, pady=6)

    # ------------------------------------------------------------ settings
    def _save_settings(self):
        try:
            low, high = validate_randomness(self.var_random_min.get(), self.var_random_max.get())
        except ValueError as e:
            messagebox.showerror("Invalid input timing", str(e))
            return

        self.cfg["randomness_enabled"] = self.var_random.get()
        self.cfg["randomness_min"] = low
        self.cfg["randomness_max"] = high
        self.cfg["use_directinput"] = self.var_di.get()
        self.cfg["vision_enabled"] = self.var_vision.get()
        self.cfg["vision_auto_save"] = self.var_autosave.get()
        self.cfg["planner_model"] = self.var_planner.get().strip() or self.cfg["planner_model"]
        self.cfg["vision_model"] = self.var_vmodel.get().strip() or self.cfg["vision_model"]
        try:
            self.cfg["countdown_seconds"] = max(0, int(self.var_count.get()))
        except ValueError:
            pass
        save_config(self.cfg)
        self.log("Settings saved.")

    # ------------------------------------------------------------ running
    def _set_busy(self, busy: bool):
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.run_btn.configure(state=state)
        self.preview_btn.configure(state=state)

    def _start_worker(self, fn):
        if self.busy:
            self.log("Already running. Press STOP first.")
            return
        self.runner.stop.clear()
        self._set_busy(True)

        def wrapper():
            try:
                fn()
            except AppError as e:
                self.log(f"Problem: {e}")
            except Exception as e:
                self.log(f"Unexpected error: {e!r}")
            finally:
                self.ui_q.put(lambda: self._set_busy(False))

        threading.Thread(target=wrapper, daemon=True).start()

    def stop(self):
        self.runner.stop.set()
        self.log("Stopping...")

    def _go(self, run: bool):
        prompt = self.prompt.get("1.0", "end").strip()
        if not prompt:
            return

        def work():
            self.log("Planning...")
            steps = planner.plan(self.cfg, prompt, self.targets.names())
            self.current_steps, self.current_prompt = steps, prompt
            self.ui_q.put(lambda: self._show_plan(steps))
            if self.runner.stop.is_set():
                self.log("Cancelled.")
            elif run:
                self._countdown_and_run(steps)
            else:
                self.log("Plan ready. Press Plan + Run to run it.")

        self._start_worker(work)

    def _countdown_and_run(self, steps: list):
        for i in range(int(self.cfg["countdown_seconds"]), 0, -1):
            if self.runner.stop.is_set():
                self.log("Cancelled.")
                return
            self.log(f"Starting in {i}...  (click the window you want to control)")
            time.sleep(1)
        if self.runner.stop.is_set():
            self.log("Cancelled.")
            return
        self.runner.run(steps)

    def _show_plan(self, steps: list):
        self.plan_box.configure(state="normal")
        self.plan_box.delete("1.0", "end")
        self.plan_box.insert("1.0", planner.outline(steps))
        self.plan_box.configure(state="disabled")

    # ------------------------------------------------------------ macros
    def _selected(self, listbox):
        sel = listbox.curselection()
        return listbox.get(sel[0]) if sel else None

    def _save_macro(self):
        name = self.macro_name.get().strip()
        if not self.current_steps:
            messagebox.showinfo("Nothing to save", "Make a plan first (Preview only or Plan + Run).")
            return
        if not name:
            messagebox.showinfo("Name needed", "Type a name for the macro first.")
            return
        self.macros.save(name, self.current_prompt, self.current_steps)
        self._refresh_lists()
        self.log(f"Saved macro '{name}'.")

    def _load_saved(self):
        name = self._selected(self.macro_list)
        if not name:
            return
        data = self.macros.load(name)
        self.current_steps, self.current_prompt = data["steps"], data.get("prompt", "")
        self.prompt.delete("1.0", "end")
        self.prompt.insert("1.0", self.current_prompt)
        self.macro_name.delete(0, "end")
        self.macro_name.insert(0, name)
        self._show_plan(self.current_steps)

    def _run_saved(self):
        name = self._selected(self.macro_list)
        if not name:
            return
        data = self.macros.load(name)
        steps = data["steps"]
        self.current_steps, self.current_prompt = steps, data.get("prompt", "")
        self._show_plan(steps)
        self._start_worker(lambda: self._countdown_and_run(steps))

    def _delete_saved(self):
        name = self._selected(self.macro_list)
        if name and messagebox.askyesno("Delete macro", f"Delete '{name}'?"):
            self.macros.delete(name)
            self._refresh_lists()

    # ------------------------------------------------------------ targets
    def _refresh_lists(self):
        self.macro_list.delete(0, "end")
        for n in self.macros.names():
            self.macro_list.insert("end", n)
        self.target_list.delete(0, "end")
        for n in self.targets.names():
            tag = "  (auto)" if self.targets.items[n].get("learned") else ""
            self.target_list.insert("end", n + tag)

    def _delete_target(self):
        label = self._selected(self.target_list)
        if label:
            self.targets.remove(label.replace("  (auto)", ""))
            self._refresh_lists()

    def _teach(self):
        name = self.teach_name.get().strip()
        if not name:
            messagebox.showinfo("Name needed", "Type a name first, like 'accept button'.")
            return
        self.root.withdraw()
        self.root.after(300, lambda: self._teach_overlay(name))

    def _teach_overlay(self, name: str):
        ov = tk.Toplevel(self.root)
        ov.attributes("-fullscreen", True)
        ov.attributes("-topmost", True)
        ov.attributes("-alpha", 0.3)
        cv = tk.Canvas(ov, bg="black", highlightthickness=0, cursor="crosshair")
        cv.pack(fill="both", expand=True)
        cv.create_text(ov.winfo_screenwidth() // 2, 60, fill="white", font=("Arial", 20),
                       text=f"Drag a box around '{name}'.   Esc cancels.")
        st: dict = {}

        def press(e):
            st.update(x0=e.x_root, y0=e.y_root,
                      rect=cv.create_rectangle(e.x, e.y, e.x, e.y, outline="red", width=2))
            st["cx"], st["cy"] = e.x, e.y

        def drag(e):
            if "rect" in st:
                cv.coords(st["rect"], st["cx"], st["cy"], e.x, e.y)

        def release(e):
            if "x0" not in st:
                return
            box = (min(st["x0"], e.x_root), min(st["y0"], e.y_root),
                   max(st["x0"], e.x_root), max(st["y0"], e.y_root))
            ov.destroy()
            self.root.after(250, lambda: self._finish_teach(name, box))

        def cancel(_e=None):
            ov.destroy()
            self.root.deiconify()

        cv.bind("<ButtonPress-1>", press)
        cv.bind("<B1-Motion>", drag)
        cv.bind("<ButtonRelease-1>", release)
        ov.bind("<Escape>", cancel)
        ov.focus_force()

    def _finish_teach(self, name: str, box: tuple):
        try:
            img = screen.grab()
            k = img.width / self.root.winfo_screenwidth()
            crop = img.crop(tuple(int(v * k) for v in box))
            if crop.width < 4 or crop.height < 4:
                self.log("That box was too small. Try again.")
            else:
                self.targets.add_image(name, crop, learned=False)
                self.log(f"Learned '{name}'.")
                self._refresh_lists()
        finally:
            self.root.deiconify()

    # ------------------------------------------------------------ global stop key
    def _start_hotkey(self):
        try:
            from pynput import keyboard
            name = str(self.cfg["stop_hotkey"]).lower()
            key = getattr(keyboard.Key, name, None) or keyboard.KeyCode.from_char(name)

            def on_press(k):
                if k == key:
                    self.runner.stop.set()

            listener = keyboard.Listener(on_press=on_press)
            listener.daemon = True
            listener.start()
        except Exception as e:
            self.log(f"(Global stop key unavailable: {e}. The STOP button still works.)")
