#!/usr/bin/env python3
"""
Settings GUI for Wallpaper Changer.
Standalone tkinter app - reads/writes the same config.json the tray app uses.
Launched from the tray menu as a separate process.
"""

import json
import logging
import os
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

from config_manager import ConfigManager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class SettingsWindow:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Wallpaper Changer - Settings")
        self.root.geometry("560x730")
        self.root.minsize(520, 690)

        self.config = ConfigManager()

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill='both', expand=True, padx=10, pady=(10, 0))

        self.source_tab = ttk.Frame(notebook)
        self.rotation_tab = ttk.Frame(notebook)
        self.history_tab = ttk.Frame(notebook)

        notebook.add(self.source_tab, text='Source')
        notebook.add(self.rotation_tab, text='Rotation & Quality')
        notebook.add(self.history_tab, text='History')

        self._build_source_tab()
        self._build_rotation_tab()
        self._build_history_tab()

        # Bottom bar: status + save
        bottom = ttk.Frame(self.root)
        bottom.pack(fill='x', padx=10, pady=10)

        self.status_var = tk.StringVar(value="")
        ttk.Label(bottom, textvariable=self.status_var, foreground='green').pack(side='left')

        ttk.Button(bottom, text="Save", command=self._on_save).pack(side='right')
        ttk.Button(bottom, text="Close", command=self.root.destroy).pack(side='right', padx=(0, 8))

    # ---------------- Source tab ----------------

    PROVIDERS = {
        'mix': "Mix - rotate between all sources below (recommended)",
        'wikimedia': "Wikimedia Commons - curated featured landscape photos, no key",
        'wallhaven': "Wallhaven - large wallpaper library, no key",
        'unsplash': "Unsplash - real photography, needs free access key",
    }

    def _build_source_tab(self):
        frame = self.source_tab

        ttk.Label(frame, text="Image source:").pack(anchor='w', padx=10, pady=(10, 4))
        self.provider_var = tk.StringVar(value=self.config.get('source.provider', 'wallhaven'))
        for key, label in self.PROVIDERS.items():
            ttk.Radiobutton(frame, text=label, value=key, variable=self.provider_var).pack(
                anchor='w', padx=20
            )

        self.photos_only_var = tk.BooleanVar(value=self.config.get('source.wallhaven.photos_only', True))
        ttk.Checkbutton(
            frame, text="Wallhaven: photos only (skip digital art, anime, renders)",
            variable=self.photos_only_var
        ).pack(anchor='w', padx=20, pady=(6, 0))
        ttk.Label(
            frame, text="Mix uses Unsplash only when a key is entered below.",
            foreground='gray'
        ).pack(anchor='w', padx=20)

        ttk.Separator(frame, orient='horizontal').pack(fill='x', padx=10, pady=10)

        ttk.Label(frame, text="Search terms for Wallhaven/Unsplash (one picked at random each rotation):").pack(
            anchor='w', padx=10, pady=(0, 4)
        )
        list_frame = ttk.Frame(frame)
        list_frame.pack(fill='both', expand=True, padx=10)

        self.query_listbox = tk.Listbox(list_frame, height=6)
        self.query_listbox.pack(side='left', fill='both', expand=True)
        scrollbar = ttk.Scrollbar(list_frame, command=self.query_listbox.yview)
        scrollbar.pack(side='right', fill='y')
        self.query_listbox.config(yscrollcommand=scrollbar.set)

        for q in self.config.get('source.queries', []):
            self.query_listbox.insert('end', q)

        add_frame = ttk.Frame(frame)
        add_frame.pack(fill='x', padx=10, pady=8)
        self.new_query_var = tk.StringVar()
        entry = ttk.Entry(add_frame, textvariable=self.new_query_var)
        entry.pack(side='left', fill='x', expand=True)
        entry.bind('<Return>', lambda e: self._add_query())
        ttk.Button(add_frame, text="Add", command=self._add_query).pack(side='left', padx=(6, 0))
        ttk.Button(add_frame, text="Remove Selected", command=self._remove_query).pack(
            side='left', padx=(6, 0)
        )
        ttk.Label(
            frame, text="e.g. landscape, mountains, space, autumn forest, ocean",
            foreground='gray'
        ).pack(anchor='w', padx=10)

        ttk.Separator(frame, orient='horizontal').pack(fill='x', padx=10, pady=10)

        keys = ttk.Frame(frame)
        keys.pack(fill='x', padx=10, pady=(0, 10))
        keys.columnconfigure(1, weight=1)

        ttk.Label(keys, text="Unsplash access key:").grid(row=0, column=0, sticky='w', pady=2)
        self.unsplash_key_var = tk.StringVar(value=self.config.get('source.unsplash.access_key', ''))
        ttk.Entry(keys, textvariable=self.unsplash_key_var, show='*').grid(
            row=0, column=1, sticky='ew', padx=(8, 0), pady=2
        )
        ttk.Label(keys, text="Wallhaven API key (optional):").grid(row=1, column=0, sticky='w', pady=2)
        self.wallhaven_key_var = tk.StringVar(value=self.config.get('source.wallhaven.api_key', ''))
        ttk.Entry(keys, textvariable=self.wallhaven_key_var, show='*').grid(
            row=1, column=1, sticky='ew', padx=(8, 0), pady=2
        )
        ttk.Label(keys, text="Wallpaper Worker URL:").grid(row=2, column=0, sticky='w', pady=(10, 2))
        self.worker_url_var = tk.StringVar(value=self.config.get('source.worker.url', ''))
        ttk.Entry(keys, textvariable=self.worker_url_var).grid(
            row=2, column=1, sticky='ew', padx=(8, 0), pady=(10, 2)
        )
        ttk.Label(keys, text="Worker app token:").grid(row=3, column=0, sticky='w', pady=2)
        self.worker_token_var = tk.StringVar(value=self.config.get('source.worker.token', ''))
        ttk.Entry(keys, textvariable=self.worker_token_var, show='*').grid(
            row=3, column=1, sticky='ew', padx=(8, 0), pady=2
        )
        ttk.Label(
            frame,
            text=(
                "Unsplash: create a free app at unsplash.com/developers and paste its "
                "Access Key. Wallhaven works without a key; one is only needed for "
                "non-SFW results. With a Worker URL set, images come from the Worker "
                "(which holds its own keys) and the keys above are only used if the "
                "Worker can't be reached."
            ),
            foreground='gray', wraplength=480, justify='left'
        ).pack(anchor='w', padx=10, pady=(0, 10))

    def _add_query(self):
        q = self.new_query_var.get().strip()
        if not q:
            return
        existing = [x.lower() for x in self.query_listbox.get(0, 'end')]
        if q.lower() in existing:
            messagebox.showinfo("Already added", f"'{q}' is already in the list.")
            return
        self.query_listbox.insert('end', q)
        self.new_query_var.set('')

    def _remove_query(self):
        for index in reversed(self.query_listbox.curselection()):
            self.query_listbox.delete(index)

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
        self.filter_nsfw_var = tk.BooleanVar(value=self.config.get('source.filter_nsfw', True))
        ttk.Checkbutton(
            frame, text="Safe-for-work images only", variable=self.filter_nsfw_var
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

        columns = ('time', 'title', 'source')
        self.history_tree = ttk.Treeview(frame, columns=columns, show='headings', height=14)
        self.history_tree.heading('time', text='When')
        self.history_tree.heading('title', text='Title')
        self.history_tree.heading('source', text='Source')
        self.history_tree.column('time', width=120, anchor='w')
        self.history_tree.column('title', width=220, anchor='w')
        self.history_tree.column('source', width=140, anchor='w')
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
        # Validate and collect search terms
        queries = list(self.query_listbox.get(0, 'end'))
        provider = self.provider_var.get()
        if not queries and provider != 'wikimedia':
            messagebox.showerror("Invalid", "You need at least one search term.")
            return
        worker_url = self.worker_url_var.get().strip().rstrip('/')
        worker_token = self.worker_token_var.get().strip()
        if worker_url and not worker_url.startswith(('https://', 'http://')):
            messagebox.showerror("Invalid", "The Worker URL should start with https://")
            return
        if worker_url and not worker_token:
            messagebox.showerror("Missing token", "Enter the Worker app token too (see the Source tab).")
            return
        if provider == 'unsplash' and not worker_url and not self.unsplash_key_var.get().strip():
            messagebox.showerror("Missing key", "Unsplash needs an access key (see the Source tab).")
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

        self.config.set('source.provider', provider)
        self.config.set('source.queries', queries)
        self.config.set('source.unsplash.access_key', self.unsplash_key_var.get().strip())
        self.config.set('source.wallhaven.api_key', self.wallhaven_key_var.get().strip())
        self.config.set('source.wallhaven.photos_only', bool(self.photos_only_var.get()))
        self.config.set('source.worker.url', worker_url)
        self.config.set('source.worker.token', worker_token)
        self.config.set('source.filter_nsfw', bool(self.filter_nsfw_var.get()))
        self.config.set('wallpaper.rotation_interval_hours', interval)
        self.config.set('wallpaper.min_resolution', [min_width, min_height])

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
