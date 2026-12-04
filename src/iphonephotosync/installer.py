"""User-local RatioSync installer. Apple prerequisites are obtained from Apple."""
from __future__ import annotations
import base64
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from iphonephotosync.brand import APP_NAME, APPLE_LICENSE, TAGLINE, VERSION
from iphonephotosync.theme import apply_theme, logo_image

def payload_dir() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2])) / "payload"

def install_files(source: Path, target: Path) -> Path:
    """Install known files atomically; leave user backups and settings untouched."""
    source, target = source.resolve(), target.expanduser().resolve()
    executable = source / "RatioSync.exe"
    if not executable.is_file():
        raise FileNotFoundError("RatioSync application payload is missing.")
    target.mkdir(parents=True, exist_ok=True)
    staged = target / "RatioSync.exe.installing"
    try:
        shutil.copy2(executable, staged)
        if (target / "RatioSync.exe").is_file():
            shutil.copy2(target / "RatioSync.exe", target / "RatioSync.exe.previous")
        staged.replace(target / "RatioSync.exe")
    finally:
        staged.unlink(missing_ok=True)
    for name in ("README.md", "LICENSE", "COPYING", "LICENSE-iSyncLocal", "BRANDING.md", "THIRD-PARTY-NOTICES.txt", "RatioSync-source.zip", "START-HERE.txt"):
        if (source / name).is_file():
            shutil.copy2(source / name, target / name)
    if (source / "licenses").is_dir():
        shutil.copytree(source / "licenses", target / "licenses", dirs_exist_ok=True)
    return target / "RatioSync.exe"

def create_shortcut(executable: Path) -> None:
    def quote(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"
    script = (
        "$ErrorActionPreference='Stop'; $shell=New-Object -ComObject WScript.Shell; "
        "$path=Join-Path ([Environment]::GetFolderPath('Programs')) 'RatioSync.lnk'; "
        "$link=$shell.CreateShortcut($path); $link.TargetPath=" + quote(str(executable)) + "; "
        "$link.WorkingDirectory=" + quote(str(executable.parent)) + "; "
        "$link.Description='RatioSync - local iPhone originals'; $link.Save()"
    )
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
        capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    if result.returncode:
        raise OSError("App installed, but the Start menu shortcut could not be created.")

def run_installer() -> None:
    root = tk.Tk()
    root.title("RatioSync • Setup")
    root.geometry("780x720")
    root.minsize(760, 700)
    apply_theme(root)
    logo = logo_image(root)
    root.iconphoto(True, logo)
    frame = ttk.Frame(root, padding=28)
    frame.pack(fill=tk.BOTH, expand=True)
    ttk.Label(frame, text="Welcome to RatioSync", style="Hero.TLabel").pack(anchor=tk.W)
    ttk.Label(frame, text=TAGLINE, style="Muted.TLabel").pack(anchor=tk.W, pady=(4, 20))
    ttk.Label(frame, text="Install your iPhone backup companion", style="Title.TLabel").pack(anchor=tk.W)
    ttk.Label(frame, text="RatioSync installs for your Windows user. Apple USB support may request administrator access. Your photos and settings stay in your chosen folders.", style="Muted.TLabel", wraplength=710).pack(anchor=tk.W, pady=12)
    directory = tk.StringVar(value=str(Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "Programs/RatioSync"))
    ttk.Label(frame, text="Application folder").pack(anchor=tk.W)
    row = ttk.Frame(frame)
    row.pack(fill=tk.X, pady=6)
    entry = ttk.Entry(row, textvariable=directory)
    entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
    def browse():
        selected = filedialog.askdirectory(initialdir=directory.get())
        if selected:
            directory.set(selected)
    browse_button = ttk.Button(row, text="Browse…", command=browse)
    browse_button.pack(side=tk.LEFT, padx=(8, 0))
    apple = tk.BooleanVar(value=True)
    apple_check = ttk.Checkbutton(frame, text="Set up Apple USB support if it is missing", variable=apple)
    apple_check.pack(anchor=tk.W, pady=(14, 4))
    ttk.Label(frame, text="Downloads Apple’s signed iTunes installer directly from Apple (about 200 MB; size may change). Complete Apple’s installer to add its USB service. Apple software is separately licensed; its binaries are not bundled in RatioSync.", style="Muted.TLabel", wraplength=710).pack(anchor=tk.W)
    def license_window():
        import webbrowser
        webbrowser.open(APPLE_LICENSE)
    ttk.Button(frame, text="Apple license", command=license_window).pack(anchor=tk.W, pady=10)
    ttk.Label(frame, text="RatioSync is free software under GPL-3.0-or-later, with original MIT credits retained. Source and license notices are included. No warranty is provided.", style="Muted.TLabel", wraplength=710).pack(anchor=tk.W)
    status = tk.StringVar(value="Ready to install")
    ttk.Label(frame, textvariable=status, wraplength=710).pack(anchor=tk.W, pady=(18, 6))
    progress = ttk.Progressbar(frame, mode="indeterminate")
    progress.pack(fill=tk.X)
    actions = ttk.Frame(frame)
    actions.pack(fill=tk.X, pady=16)
    events = queue.SimpleQueue()
    busy = False
    installed = None
    def drain():
        nonlocal busy, installed
        try:
            while True:
                kind, value = events.get_nowait()
                if kind == "status":
                    status.set(value)
                elif kind == "done":
                    installed = value
                    busy = False
                    progress.stop()
                    install_button.configure(text="Open RatioSync", state=tk.NORMAL, command=launch)
                    close_button.configure(state=tk.NORMAL)
                elif kind == "error":
                    busy = False
                    progress.stop()
                    status.set(value)
                    install_button.configure(state=tk.NORMAL)
                    close_button.configure(state=tk.NORMAL)
        except queue.Empty:
            pass
        root.after(100, drain)
    def launch():
        if installed:
            subprocess.Popen([str(installed)], cwd=str(installed.parent), close_fds=True)
            root.destroy()
    def install():
        nonlocal busy
        if not directory.get().strip():
            messagebox.showinfo(APP_NAME, "Choose an application folder first.")
            return
        target = Path(directory.get()).expanduser().resolve()
        include_apple = apple.get()
        busy = True
        install_button.configure(state=tk.DISABLED)
        close_button.configure(state=tk.DISABLED)
        entry.configure(state=tk.DISABLED)
        browse_button.configure(state=tk.DISABLED)
        apple_check.configure(state=tk.DISABLED)
        progress.start(20)
        def report(message):
            events.put(("status", message))
        def worker():
            try:
                report("Installing RatioSync…")
                executable = install_files(payload_dir(), target)
                try:
                    create_shortcut(executable)
                except OSError as exc:
                    report(str(exc))
                if include_apple:
                    from iphonephotosync.windows_usbmux import install_classic_amds
                    ok, message = install_classic_amds(on_progress=report)
                    report("RatioSync installed. " + message)
                else:
                    report("RatioSync installed. USB support can be set up later inside the app.")
                events.put(("done", executable))
            except Exception as exc:
                events.put(("error", f"Setup needs attention: {exc}. Close RatioSync if it is already running, then retry."))
        threading.Thread(target=worker, daemon=True).start()
    def close():
        if busy:
            messagebox.showinfo(APP_NAME, "Finish or cancel Apple’s installer before closing setup.")
        else:
            root.destroy()
    install_button = ttk.Button(actions, text=f"Install RatioSync {VERSION}", style="Accent.TButton", command=install)
    install_button.pack(side=tk.LEFT)
    close_button = ttk.Button(actions, text="Close", command=close)
    close_button.pack(side=tk.RIGHT)
    root.protocol("WM_DELETE_WINDOW", close)
    root.after(100, drain)
    root.mainloop()

if __name__ == "__main__":
    run_installer()
