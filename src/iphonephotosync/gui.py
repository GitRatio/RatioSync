"""Basic Tkinter UI for destination, sync, and USB watching."""

from __future__ import annotations

import asyncio
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from iphonephotosync.config import load_config, save_config
from iphonephotosync.sync import sync_to
from iphonephotosync.watch import watch_and_sync


class App(ttk.Frame):
    def __init__(self, master: tk.Tk) -> None:
        super().__init__(master, padding=12)
        self.master = master
        self.pack(fill=tk.BOTH, expand=True)

        self._cfg = load_config()
        self._busy = False
        self._watch_stop: asyncio.Event | None = None
        self._watch_thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

        self.dest_var = tk.StringVar(
            value=str(self._cfg.destination) if self._cfg.destination else ""
        )
        self.status_var = tk.StringVar(value="Idle")

        self._build()

    def _build(self) -> None:
        row = ttk.Frame(self)
        row.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(row, text="Destination").pack(side=tk.LEFT)
        entry = ttk.Entry(row, textvariable=self.dest_var)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=8)
        ttk.Button(row, text="Browse…", command=self._browse).pack(side=tk.LEFT)
        ttk.Button(row, text="Save", command=self._save_dest).pack(side=tk.LEFT, padx=(6, 0))

        buttons = ttk.Frame(self)
        buttons.pack(fill=tk.X, pady=(0, 8))
        self.sync_btn = ttk.Button(buttons, text="Sync now", command=self._sync_now)
        self.sync_btn.pack(side=tk.LEFT)
        self.watch_btn = ttk.Button(
            buttons, text="Start watching", command=self._toggle_watch
        )
        self.watch_btn.pack(side=tk.LEFT, padx=6)
        ttk.Button(buttons, text="Open folder", command=self._open_folder).pack(
            side=tk.LEFT
        )
        ttk.Button(buttons, text="USB setup", command=self._setup_usb).pack(
            side=tk.LEFT, padx=6
        )

        ttk.Label(self, textvariable=self.status_var).pack(anchor=tk.W, pady=(0, 4))

        self.progress = ttk.Progressbar(self, mode="determinate", maximum=100)
        self.progress.pack(fill=tk.X, pady=(0, 8))

        self.log = scrolledtext.ScrolledText(self, height=18, wrap=tk.WORD, state=tk.DISABLED)
        self.log.pack(fill=tk.BOTH, expand=True)

        self._check_standalone_hint()

    def _check_standalone_hint(self) -> None:
        from iphonephotosync.windows_usbmux import classic_amds_service_installed

        if classic_amds_service_installed():
            self._append("USB: classic Apple Mobile Device Support detected (no iTunes needed).")
        else:
            self._append(
                "USB: run USB setup once to install Apple Mobile Device Support "
                "(standalone — iTunes not required)."
            )

    def _setup_usb(self) -> None:
        if self._busy:
            return

        def worker() -> None:
            from iphonephotosync.windows_usbmux import install_classic_amds

            self._set_busy(True)
            self._set_status("Installing Apple USB support…")
            self._append("Installing classic Apple Mobile Device Support (UAC prompt)…")
            try:
                ok, message = install_classic_amds()
                self._append(message)
                self._set_status("USB setup OK" if ok else "USB setup failed")
                if not ok:
                    self.master.after(
                        0, lambda: messagebox.showerror("USB setup", message)
                    )
            except Exception as exc:
                self._append(f"Setup error: {exc}")
                self._set_status("USB setup failed")
            finally:
                self._set_busy(False)

        threading.Thread(target=worker, daemon=True).start()

    def _browse(self) -> None:
        initial = self.dest_var.get() or str(Path.home())
        chosen = filedialog.askdirectory(initialdir=initial, mustexist=False)
        if chosen:
            self.dest_var.set(chosen)

    def _save_dest(self) -> None:
        path = self.dest_var.get().strip()
        if not path:
            messagebox.showerror("Destination", "Choose a destination folder first.")
            return
        self._cfg.destination = Path(path).expanduser().resolve()
        self._cfg.destination.mkdir(parents=True, exist_ok=True)
        save_config(self._cfg)
        self.dest_var.set(str(self._cfg.destination))
        self._append(f"Saved destination: {self._cfg.destination}")

    def _open_folder(self) -> None:
        path = self.dest_var.get().strip()
        if not path:
            messagebox.showerror("Destination", "No destination set.")
            return
        dest = Path(path)
        dest.mkdir(parents=True, exist_ok=True)
        try:
            # Windows
            import os

            os.startfile(dest)  # type: ignore[attr-defined]
        except Exception:
            messagebox.showinfo("Open folder", str(dest))

    def _destination(self) -> Path | None:
        path = self.dest_var.get().strip()
        if not path:
            messagebox.showerror("Destination", "Choose a destination folder first.")
            return None
        dest = Path(path).expanduser().resolve()
        dest.mkdir(parents=True, exist_ok=True)
        self._cfg.destination = dest
        save_config(self._cfg)
        return dest

    def _append(self, message: str) -> None:
        def write() -> None:
            self.log.configure(state=tk.NORMAL)
            self.log.insert(tk.END, message + "\n")
            self.log.see(tk.END)
            self.log.configure(state=tk.DISABLED)

        self.master.after(0, write)

    def _set_status(self, text: str) -> None:
        self.master.after(0, lambda: self.status_var.set(text))

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy

        def apply() -> None:
            # Keep watch toggle available to stop; disable sync while syncing/watching.
            if self._watch_thread is not None:
                self.sync_btn.configure(state=tk.DISABLED)
            else:
                self.sync_btn.configure(state=tk.DISABLED if busy else tk.NORMAL)

        self.master.after(0, apply)

    def _set_progress(self, current: int, total: int) -> None:
        def apply() -> None:
            if total <= 0:
                self.progress.configure(mode="indeterminate")
                try:
                    self.progress.start(12)
                except tk.TclError:
                    pass
                return
            self.progress.stop()
            self.progress.configure(mode="determinate", maximum=max(total, 1))
            self.progress["value"] = min(current, total)

        self.master.after(0, apply)

    def _sync_now(self) -> None:
        if self._busy or self._watch_thread is not None:
            return
        dest = self._destination()
        if dest is None:
            return

        def worker() -> None:
            self._set_busy(True)
            self._set_status("Syncing…")
            self._append("Indexing both sides — existing destination files are never deleted.")

            def on_structured(phase: str, current: int, total: int, message: str) -> None:
                self._append(message)
                self._set_status(message[:80])
                if phase in {"scan", "copy"}:
                    self._set_progress(current, total if total > 0 else 0)
                elif phase == "done":
                    self._set_progress(total if total > 0 else current, max(total, 1))

            try:
                result = asyncio.run(sync_to(dest, on_structured=on_structured))
                self._append(
                    f"Finished: copied={result.copied} skipped={result.skipped} "
                    f"failed={result.failed}"
                )
                self._set_status(
                    f"Done — copied {result.copied}, skipped {result.skipped}"
                )
            except Exception as exc:
                self._append(f"Error: {exc}")
                self._set_status("Error")
                self.master.after(
                    0, lambda: messagebox.showerror("Sync failed", str(exc))
                )
            finally:
                self._set_busy(False)

        threading.Thread(target=worker, daemon=True).start()

    def _toggle_watch(self) -> None:
        if self._watch_thread is not None:
            self._stop_watch()
            return

        dest = self._destination()
        if dest is None:
            return

        self._cfg.watch = True
        save_config(self._cfg)
        self._watch_stop = asyncio.Event()
        stop_event = self._watch_stop

        def worker() -> None:
            self._set_status("Watching for iPhone…")
            self.master.after(0, lambda: self.watch_btn.configure(text="Stop watching"))
            self.master.after(0, lambda: self.sync_btn.configure(state=tk.DISABLED))

            loop = asyncio.new_event_loop()
            self._loop = loop
            asyncio.set_event_loop(loop)

            def on_progress(msg: str) -> None:
                self._append(msg)
                self._set_status(msg)

            try:
                loop.run_until_complete(
                    watch_and_sync(
                        dest,
                        on_progress=on_progress,
                        stop_event=stop_event,
                    )
                )
            except Exception as exc:
                self._append(f"Watch error: {exc}")
            finally:
                loop.close()
                self._loop = None
                self._watch_thread = None
                self._watch_stop = None
                self.master.after(
                    0, lambda: self.watch_btn.configure(text="Start watching")
                )
                self.master.after(0, lambda: self.sync_btn.configure(state=tk.NORMAL))
                self._set_status("Idle")
                self._append("Watching stopped.")

        self._watch_thread = threading.Thread(target=worker, daemon=True)
        self._watch_thread.start()

    def _stop_watch(self) -> None:
        if self._watch_stop is not None and self._loop is not None:
            self._loop.call_soon_threadsafe(self._watch_stop.set)
        self._cfg.watch = False
        save_config(self._cfg)
        self._append("Stopping watcher…")


def run_gui() -> None:
    root = tk.Tk()
    root.title("iSyncLocal")
    root.geometry("760x520")
    try:
        ttk.Style().theme_use("vista")
    except tk.TclError:
        pass
    App(root)
    root.mainloop()
