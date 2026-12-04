"""Accessible ttk colors, drawn assets and Windows-local optional speech."""
import tkinter as tk
from tkinter import ttk

PALETTES = {
    "Midnight": dict(bg="#0c1020", card="#171d33", field="#222b47", text="#f2f5ff", muted="#acbad6", accent="#ad9cff", button="#7561da", hover="#6552c4", border="#334363", success="#6ce2bd"),
    "Daylight": dict(bg="#eef1fb", card="#ffffff", field="#e7ecf8", text="#19233e", muted="#485776", accent="#5440b7", button="#6550bf", hover="#51409e", border="#a4b1cf", success="#087556"),
}

def apply_theme(root: tk.Misc, name: str = "Midnight") -> dict:
    colors = PALETTES.get(name, PALETTES["Midnight"])
    root.configure(background=colors["bg"])
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=("Segoe UI", 10), background=colors["bg"], foreground=colors["text"], bordercolor=colors["border"], focuscolor=colors["accent"])
    style.configure("TFrame", background=colors["bg"])
    style.configure("Card.TFrame", background=colors["card"])
    style.configure("TLabel", background=colors["bg"], foreground=colors["text"])
    style.configure("Card.TLabel", background=colors["card"])
    style.configure("Muted.TLabel", foreground=colors["muted"])
    style.configure("CardMuted.TLabel", background=colors["card"], foreground=colors["muted"])
    style.configure("Hero.TLabel", font=("Segoe UI Semibold", 29), foreground=colors["text"])
    style.configure("Title.TLabel", font=("Segoe UI Semibold", 19))
    style.configure("CardTitle.TLabel", font=("Segoe UI Semibold", 15), background=colors["card"])
    style.configure("Value.TLabel", font=("Segoe UI Semibold", 21), background=colors["card"])
    style.configure("Badge.TLabel", background=colors["field"], foreground=colors["success"], padding=(12, 6))
    style.configure("TButton", background=colors["field"], foreground=colors["text"], padding=(13, 9), borderwidth=1, focusthickness=2, focuscolor=colors["accent"])
    style.map("TButton", background=[("active", colors["border"])], foreground=[("disabled", colors["muted"])])
    style.configure("Accent.TButton", background=colors["button"], foreground="#ffffff", font=("Segoe UI Semibold", 10))
    style.map("Accent.TButton", background=[("active", colors["hover"]), ("disabled", colors["field"])], foreground=[("disabled", colors["muted"])])
    style.configure("TEntry", fieldbackground=colors["field"], foreground=colors["text"], insertcolor=colors["text"], padding=8)
    style.configure("TCombobox", fieldbackground=colors["field"], background=colors["field"], foreground=colors["text"], padding=6, arrowcolor=colors["text"])
    style.map("TCombobox", fieldbackground=[("readonly", colors["field"])], foreground=[("readonly", colors["text"])])
    root.option_add("*TCombobox*Listbox.background", colors["field"])
    root.option_add("*TCombobox*Listbox.foreground", colors["text"])
    style.configure("TCheckbutton", background=colors["bg"], foreground=colors["text"], padding=5)
    style.map("TCheckbutton", background=[("active", colors["bg"])], indicatorcolor=[("selected", colors["button"])])
    style.configure("TNotebook", background=colors["bg"], borderwidth=0, tabmargins=(0, 8, 0, 10))
    style.configure("TNotebook.Tab", background=colors["field"], foreground=colors["muted"], padding=(20, 11))
    style.map("TNotebook.Tab", background=[("selected", colors["button"])], foreground=[("selected", "#ffffff")])
    style.configure("Horizontal.TProgressbar", background=colors["button"], troughcolor=colors["field"], borderwidth=0, thickness=8)
    return colors

def logo_image(root: tk.Misc) -> tk.PhotoImage:
    import sys
    from pathlib import Path
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    path = base / "assets" / "RatioSync-logo-48.png"
    return tk.PhotoImage(master=root, file=str(path))
