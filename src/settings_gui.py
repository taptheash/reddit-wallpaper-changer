#!/usr/bin/env python3
"""
Settings GUI for Reddit Wallpaper Changer.
Standalone tkinter app - reads/writes the same config.json the tray app uses.
Launched from the tray menu as a separate process.
"""

import json
import logging
import os
import subprocess
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

from config_manager import ConfigManager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class SettingsWindow:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Wallpaper Changer - Settings")
        self.root.geometry("520x480")
        self.root.minsize(480, 420)

        self.config = ConfigManager()

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill='both', expand=True, padx=10, pady=(10, 0))

        self.subreddits_tab = ttk.Frame(notebook)
        self.rotation_tab = ttk.Frame(notebook)
        self.history_tab = ttk.Frame(notebook)

        notebook.add(self.subreddits_tab, text='Subreddits')
        notebook.add(self.rotation_tab, text='Rotation & Quality')
        notebook.add(self.history_tab, text='History')

        self._build_subreddits_tab()
        self._build_rotation_tab()
        self._build_history_tab()

        # Bottom bar: status + save
        bottom = ttk.Frame(self.root)
        bottom.pack(fill='x', padx=10, pady=10)

        self.status_var = tk.StringVar(value="")
        ttk.Label(bottom, textvariable=self.status_var, foreground='green').pack(side='left')

        ttk.Button(bottom, text="Save", command=self._on_save).pack(side='right')
        ttk.Button(bottom, text="Close", command=self.root.destroy).pack(side='right', padx=(0, 8))

    # ---------------- Subreddits tab ----------------

    def _build_subreddits_tab(self):
        frame = self.subreddits_tab

        ttk.Label(frame, text="Subreddits to pull wallpapers from:").pack(
            anchor='w', padx=10, pady=(10, 4)
        )

        list_frame = ttk.Frame(frame)
        list_frame.pack(fill='both', expand=True, padx=10)

        self.subreddit_listbox = tk.Listbox(list_frame, height=8)
        self.subreddit_listbox.pack(side='left', fill='both', expand=True)

        scrollbar = ttk.Scrollbar(list_frame, command=self.subreddit_listbox.yview)
        scrollbar.pack(side='right', fill='y')
        self.subreddit_listbox.config(yscrollcommand=scrollbar.set)

        for sub in self.config.get('reddit.subreddits', []):
            self.subreddit_listbox.insert('end', sub)

        add_frame = ttk.Frame(frame)
        add_frame.pack(fill='x', padx=10, pady=8)

        self.new_subreddit_var = tk.StringVar()
        entry = ttk.Entry(add_frame, textvariable=self.new_subreddit_var)
        entry.pack(side='left', fill='x', expand=True)
        entry.bind('<Return>', lambda e: self._add_subreddit())

        ttk.Button(add_frame, text="Add", command=self._add_subreddit).pack(side='left', padx=(6, 0))
        ttk.Button(add_frame, text="Remove Selected", command=self._remove_subreddit).pack(
            side='left', padx=(6, 0)
        )

        ttk.Label(
            frame,
            text="Enter the subreddit name without r/ (e.g. EarthPorn)",
            foreground='gray'
        ).pack(anchor='w', padx=10, pady=(0, 10))

        ttk.Separator(frame, orient='horizontal').pack(fill='x', padx=10, pady=(4, 10))

        ttk.Label(frame, text="RSS auth token (recommended - avoids rate limiting):").pack(
            anchor='w', padx=10
        )
        self.rss_auth_var = tk.StringVar(value=self.config.get('reddit.rss_auth', ''))
        ttk.Entry(frame, textvariable=self.rss_auth_var, show='*').pack(
            fill='x', padx=10, pady=(4, 4)
        )
        ttk.Label(
            frame,
            text=(
                "Reddit rate-limits anonymous RSS requests to about 1/minute. "
                "Get a personal token from reddit.com/prefs/feeds (paste the part "
                "after the ? - looks like 'user=xxxx&feed=yyyy'). Leave blank to "
                "use unauthenticated requests, which may hit occasional 429 errors."
            ),
            foreground='gray',
            wraplength=460,
            justify='left'
        ).pack(anchor='w', padx=10, pady=(0, 10))

    def _add_subreddit(self):
        name = self.new_subreddit_var.get().strip().lstrip('r/').strip()
        if not name:
            return
        existing = self.subreddit_listbox.get(0, 'end')
        if name.lower() in [s.lower() for s in existing]:
            messagebox.showinfo("Already added", f"r/{name} is already in the list.")
            return
        self.subreddit_listbox.insert('end', name)
        self.new_subreddit_var.set('')

    def _remove_subreddit(self):
        selection = self.subreddit_listbox.curselection()
        if not selection:
            return
        for index in reversed(selection):
            self.subreddit_listbox.delete(index)

    # ---------------- Rotation & Quality tab ----------------

    def _build_rotation_tab(self):
        frame = self.rotation_tab
        for i in range(2):
            frame.columnconfigure(i, weight=1)

        pad = {'padx': 10, 'pady': 8}

        row = 0
        ttk.Label(frame, text="Rotation interval (hours):").grid(row=row, column=0, sticky='w', **pad)
        self.interval_var = tk.StringVar(
            value=str(self.config.get('wallpaper.rotation_interval_hours', 6))
        )
        ttk.Entry(frame, textvariable=self.interval_var, width=10).grid(
            row=row, column=1, sticky='w', **pad
        )

        row += 1
        ttk.Label(frame, text="Minimum resolution:").grid(row=row, column=0, sticky='w', **pad)
        res_frame = ttk.Frame(frame)
        res_frame.grid(row=row, column=1, sticky='w', **pad)

        min_res = self.config.get('wallpaper.min_resolution', [1920, 1080])
        self.min_width_var = tk.StringVar(value=str(min_res[0]))
        self.min_height_var = tk.StringVar(value=str(min_res[1]))

        ttk.Entry(res_frame, textvariable=self.min_width_var, width=6).pack(side='left')
        ttk.Label(res_frame, text=" x ").pack(side='left')
        ttk.Entry(res_frame, textvariable=self.min_height_var, width=6).pack(side='left')

        row += 1
        self.filter_nsfw_var = tk.BooleanVar(value=self.config.get('reddit.filter_nsfw', True))
        ttk.Checkbutton(
            frame, text="Filter out NSFW posts", variable=self.filter_nsfw_var
        ).grid(row=row, column=0, columnspan=2, sticky='w', **pad)

        row += 1
        ttk.Label(
            frame,
            text="Changes here take effect within a minute - no restart needed.",
            foreground='gray',
            wraplength=420,
            justify='left'
        ).grid(row=row, column=0, columnspan=2, sticky='w', padx=10, pady=(20, 8))

    # ---------------- History tab ----------------

    def _build_history_tab(self):
        frame = self.history_tab

        top = ttk.Frame(frame)
        top.pack(fill='x', padx=10, pady=(10, 4))
        ttk.Label(top, text="Recently set wallpapers:").pack(side='left')
        ttk.Button(top, text="Refresh", command=self._load_history).pack(side='right')

        columns = ('time', 'title', 'subreddit')
        self.history_tree = ttk.Treeview(frame, columns=columns, show='headings', height=14)
        self.history_tree.heading('time', text='When')
        self.history_tree.heading('title', text='Title')
        self.history_tree.heading('subreddit', text='Subreddit')
        self.history_tree.column('time', width=120, anchor='w')
        self.history_tree.column('title', width=240, anchor='w')
        self.history_tree.column('subreddit', width=100, anchor='w')
        self.history_tree.pack(fill='both', expand=True, padx=10)

        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill='x', padx=10, pady=8)
        ttk.Button(btn_frame, text="Open Image", command=self._open_selected_image).pack(side='left')
        ttk.Button(btn_frame, text="Delete Selected", command=self._delete_selected_history).pack(
            side='left', padx=(6, 0)
        )

        self._history_data = []
        self._load_history()

    def _load_history(self):
        state_file = self.config.cache_dir / 'state.json'
        self._history_data = []

        if not state_file.exists():
            self._render_history()
            return

        try:
            with open(state_file, 'r') as f:
                state = json.load(f)
        except Exception as e:
            logger.error(f"Failed to read state.json: {e}")
            self._render_history()
            return

        self._history_data = state.get('history', [])
        self._render_history()

    def _render_history(self):
        self.history_tree.delete(*self.history_tree.get_children())

        for entry in self._history_data:
            try:
                ts = datetime.fromisoformat(entry['timestamp']).strftime('%m/%d %I:%M %p')
            except Exception:
                ts = entry.get('timestamp', '')
            self.history_tree.insert(
                '', 'end',
                values=(ts, entry.get('title', '')[:50], entry.get('subreddit', ''))
            )

    def _save_history(self):
        """Write the (possibly edited) history list back into state.json,
        preserving any other state fields the tray app owns."""
        state_file = self.config.cache_dir / 'state.json'
        try:
            if state_file.exists():
                with open(state_file, 'r') as f:
                    state = json.load(f)
            else:
                state = {}

            state['history'] = self._history_data

            with open(state_file, 'w') as f:
                json.dump(state, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save history: {e}")
            messagebox.showerror("Error", f"Could not save history: {e}")

    def _delete_selected_history(self):
        selection = self.history_tree.selection()
        if not selection:
            messagebox.showinfo("No selection", "Select one or more entries first.")
            return

        count = len(selection)
        noun = "entry" if count == 1 else "entries"
        if not messagebox.askyesno(
            "Delete entries",
            f"Remove {count} {noun} from history?\n\n"
            "This only removes the log entry - it does not delete the image file."
        ):
            return

        indices = sorted((self.history_tree.index(i) for i in selection), reverse=True)
        for idx in indices:
            del self._history_data[idx]

        self._save_history()
        self._render_history()

    def _open_selected_image(self):
        selection = self.history_tree.selection()
        if not selection:
            messagebox.showinfo("No selection", "Select an entry first.")
            return

        index = self.history_tree.index(selection[0])
        entry = self._history_data[index]
        path = entry.get('path')

        if not path or not os.path.exists(path):
            messagebox.showwarning("Not found", "That cached image no longer exists on disk.")
            return

        try:
            os.startfile(path)
        except Exception as e:
            logger.error(f"Failed to open image: {e}")
            messagebox.showerror("Error", f"Could not open image: {e}")

    # ---------------- Save ----------------

    def _on_save(self):
        # Validate and collect subreddits
        subreddits = list(self.subreddit_listbox.get(0, 'end'))
        if not subreddits:
            messagebox.showerror("Invalid", "You need at least one subreddit.")
            return

        # Validate interval
        try:
            interval = float(self.interval_var.get())
            if interval <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid", "Rotation interval must be a positive number.")
            return

        # Validate resolution
        try:
            min_width = int(self.min_width_var.get())
            min_height = int(self.min_height_var.get())
            if min_width <= 0 or min_height <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid", "Resolution values must be positive whole numbers.")
            return

        self.config.set('reddit.subreddits', subreddits)
        self.config.set('wallpaper.rotation_interval_hours', interval)
        self.config.set('wallpaper.min_resolution', [min_width, min_height])
        self.config.set('reddit.filter_nsfw', bool(self.filter_nsfw_var.get()))
        self.config.set('reddit.rss_auth', self.rss_auth_var.get().strip())

        self.status_var.set("Saved!")
        self.root.after(2000, lambda: self.status_var.set(""))


def main():
    root = tk.Tk()
    try:
        style = ttk.Style()
        if 'vista' in style.theme_names():
            style.theme_use('vista')
    except Exception:
        pass

    SettingsWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
