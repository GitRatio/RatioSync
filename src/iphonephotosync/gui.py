"""RatioSync desktop with queued UI events and local device information."""
from __future__ import annotations
import asyncio
import base64
import json
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from collections import deque
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from iphonephotosync.brand import ABOUT, APP_NAME, APPLE_LICENSE, TAGLINE, VERSION
from iphonephotosync.config import load_config, save_config
from iphonephotosync.device_info import DeviceInfo, format_bytes, masked
from iphonephotosync.theme import apply_theme, logo_image

class App(ttk.Frame):
    def __init__(self, master: tk.Tk, *, background: bool = True) -> None:
        self.master = master
        self._cfg = load_config()
        self.colors = apply_theme(master, self._cfg.theme)
        super().__init__(master, padding=(26, 18))
        self.pack(fill=tk.BOTH, expand=True)
        self._closing = self._busy = self._device_reading = self._polling = self._update_busy = False
        self._watch_stop_requested = False
        self._watch_thread = self._watch_stop = self._watch_loop = None
        self._loop = self._task = self._speech_process = None
        self._devices: list[str] = []
        self._device_info: DeviceInfo | None = None
        self._update_release = self._update_target = None
        self._actions = queue.SimpleQueue()
        self._messages = deque(maxlen=800)
        self._changes = {}
        self._lock = threading.Lock()
        self.dest_var = tk.StringVar(value=str(self._cfg.destination or ''))
        self.status_var = tk.StringVar(value='Ready when you are')
        self.device_var = tk.StringVar(value='Connect your iPhone')
        self.device_title = tk.StringVar(value='Your iPhone belongs here')
        self.device_subtitle = tk.StringVar(value='Connect with USB, unlock, then tap Trust This Computer.')
        self.usb_var = tk.StringVar(value='Checking USB support…')
        self.reveal_var = tk.BooleanVar(value=False)
        self.theme_var = tk.StringVar(value=self._cfg.theme)
        self.auto_update_var = tk.BooleanVar(value=self._cfg.check_updates)
        self.repository_var = tk.StringVar(value=self._cfg.update_repository)
        self.concurrency_var = tk.StringVar(value=str(self._cfg.concurrency))
        self.stats = {key: tk.StringVar(value='0') for key in ('Indexed', 'Copied', 'Already safe')}
        self.detail_vars = {key: tk.StringVar(value='Not reported') for key in (
            'Device name', 'Model', 'Product identifier', 'iOS version', 'Build', 'Serial number',
            'Device ID', 'Model number', 'Hardware model', 'Device class', 'Storage', 'Available', 'Battery')}
        self._build()
        self.master.protocol('WM_DELETE_WINDOW', self._on_close)
        self.master.bind('<Control-Return>', lambda event: self._sync_now())
        self.master.bind('<F5>', lambda event: self._refresh_device())
        self.master.after(80, self._drain)
        self._append(f'{APP_NAME} {VERSION} • Original media, local storage, no account required.')
        self._refresh_usb_status()
        if background:
            self.master.after(600, self._poll_devices)
            self.master.after(1800, lambda: self._check_updates(automatic=True))

    def _build(self) -> None:
        header = ttk.Frame(self)
        header.pack(fill=tk.X, pady=(0, 16))
        self._logo = logo_image(self.master)
        self.master.iconphoto(True, self._logo)
        ttk.Label(header, image=self._logo).pack(side=tk.LEFT, padx=(0, 12))
        brand = ttk.Frame(header)
        brand.pack(side=tk.LEFT)
        ttk.Label(brand, text=APP_NAME, style='Hero.TLabel').pack(anchor=tk.W)
        ttk.Label(brand, text=TAGLINE, style='Muted.TLabel').pack(anchor=tk.W)
        ttk.Label(header, text='LOCAL BY DESIGN', style='Badge.TLabel').pack(side=tk.RIGHT)
        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill=tk.BOTH, expand=True)
        self.backup_tab = ttk.Frame(self.notebook, padding=(2, 14))
        self.device_tab = ttk.Frame(self.notebook, padding=(2, 14))
        self.setup_tab = ttk.Frame(self.notebook, padding=(2, 14))
        self.settings_tab = ttk.Frame(self.notebook, padding=(2, 14))
        self.about_tab = ttk.Frame(self.notebook, padding=(2, 14))
        for tab, name in ((self.backup_tab,'Backup'),(self.device_tab,'My iPhone'),(self.setup_tab,'USB setup'),(self.settings_tab,'Settings'),(self.about_tab,'About')):
            self.notebook.add(tab, text=name)
        self._build_backup()
        self._build_device()
        self._build_setup()
        self._build_settings()
        self._build_about()
        footer = ttk.Frame(self)
        footer.pack(fill=tk.X, pady=(12, 0))
        ttk.Label(footer, textvariable=self.status_var, style='Muted.TLabel', wraplength=820).pack(side=tk.LEFT)
        ttk.Label(footer, text=f'v{VERSION}', style='Muted.TLabel').pack(side=tk.RIGHT)

    def _card(self, parent, padding=18):
        return ttk.Frame(parent, style='Card.TFrame', padding=padding)

    def _build_backup(self) -> None:
        phone = self._card(self.backup_tab)
        phone.pack(fill=tk.X, pady=(0, 14))
        text = ttk.Frame(phone, style='Card.TFrame')
        text.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Label(text, textvariable=self.device_title, style='CardTitle.TLabel').pack(anchor=tk.W)
        ttk.Label(text, textvariable=self.device_subtitle, style='CardMuted.TLabel', wraplength=620).pack(anchor=tk.W, pady=(5, 0))
        ttk.Button(phone, text='View device', command=lambda: self.notebook.select(self.device_tab)).pack(side=tk.RIGHT, padx=(12, 0))
        row = ttk.Frame(self.backup_tab)
        row.pack(fill=tk.X, pady=(0, 14))
        for key, variable in self.stats.items():
            card = self._card(row, padding=(18, 12))
            card.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
            ttk.Label(card, textvariable=variable, style='Value.TLabel').pack(anchor=tk.W)
            ttk.Label(card, text=key.upper(), style='CardMuted.TLabel').pack(anchor=tk.W)
        ttk.Label(self.backup_tab, text='Where your originals live', style='Title.TLabel').pack(anchor=tk.W)
        ttk.Label(self.backup_tab, text='Choose a folder on this computer or an external drive.', style='Muted.TLabel').pack(anchor=tk.W, pady=(2, 8))
        destination = ttk.Frame(self.backup_tab)
        destination.pack(fill=tk.X)
        self.dest_entry = ttk.Entry(destination, textvariable=self.dest_var)
        self.dest_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        ttk.Button(destination, text='Browse…', command=self._browse).pack(side=tk.LEFT)
        ttk.Button(destination, text='Save folder', command=self._save_dest).pack(side=tk.LEFT, padx=8)
        buttons = ttk.Frame(self.backup_tab)
        buttons.pack(fill=tk.X, pady=14)
        self.sync_btn = ttk.Button(buttons, text='Back up now', style='Accent.TButton', command=self._sync_now)
        self.sync_btn.pack(side=tk.LEFT)
        self.watch_btn = ttk.Button(buttons, text='Auto-sync on connect', command=self._toggle_watch)
        self.watch_btn.pack(side=tk.LEFT, padx=8)
        self.cancel_btn = ttk.Button(buttons, text='Cancel backup', command=self._cancel_sync, state=tk.DISABLED)
        self.cancel_btn.pack(side=tk.LEFT)
        ttk.Button(buttons, text='Open folder', command=self._open_folder).pack(side=tk.RIGHT)
        self.progress = ttk.Progressbar(self.backup_tab, mode='determinate', maximum=100)
        self.progress.pack(fill=tk.X, pady=(0, 12))
        ttk.Label(self.backup_tab, text='ACTIVITY', style='Muted.TLabel').pack(anchor=tk.W, pady=(0, 6))
        self.log = scrolledtext.ScrolledText(self.backup_tab, height=6, wrap=tk.WORD, state=tk.DISABLED,
            background=self.colors['card'], foreground=self.colors['text'], insertbackground=self.colors['text'],
            relief=tk.FLAT, padx=12, pady=10, font=('Consolas', 9), takefocus=True)
        self.log.pack(fill=tk.BOTH, expand=True)

    def _build_device(self) -> None:
        bar = ttk.Frame(self.device_tab)
        bar.pack(fill=tk.X, pady=(0, 12))
        ttk.Label(bar, text='Connected device').pack(side=tk.LEFT, padx=(0, 12))
        self.device_combo = ttk.Combobox(bar, textvariable=self.device_var, state='readonly', width=38)
        self.device_combo.pack(side=tk.LEFT)
        self.device_combo.bind('<<ComboboxSelected>>', self._select_device)
        self.device_read_btn = ttk.Button(bar, text='Read device details', command=self._refresh_device)
        self.device_read_btn.pack(side=tk.RIGHT)
        card = self._card(self.device_tab)
        card.pack(fill=tk.BOTH, expand=True)
        ttk.Label(card, text='A closer look at your iPhone', style='CardTitle.TLabel').grid(row=0, column=0, columnspan=4, sticky='w', pady=(0, 16))
        for index, (name, variable) in enumerate(self.detail_vars.items()):
            column = (index // 7) * 2
            row = index % 7 + 1
            ttk.Label(card, text=name, style='CardMuted.TLabel').grid(row=row, column=column, sticky='nw', padx=(0, 14), pady=8)
            ttk.Label(card, textvariable=variable, style='Card.TLabel', wraplength=250).grid(row=row, column=column + 1, sticky='nw', padx=(0, 22), pady=8)
        card.columnconfigure(1, weight=1)
        card.columnconfigure(3, weight=1)
        privacy = ttk.Frame(self.device_tab)
        privacy.pack(fill=tk.X, pady=(12, 0))
        ttk.Checkbutton(privacy, text='Show full serial number and device ID', variable=self.reveal_var, command=self._render_device).pack(side=tk.LEFT)
        ttk.Button(privacy, text='Export device summary…', command=self._export_device).pack(side=tk.RIGHT)
        ttk.Label(self.device_tab, text='Read locally over USB. Missing fields show “Not reported”. Export omits serial and device ID unless you enable Show full identifiers.', style='Muted.TLabel', wraplength=960).pack(anchor=tk.W, pady=(8, 0))

    def _build_setup(self) -> None:
        ttk.Label(self.setup_tab, text='One connection. A simpler backup habit.', style='Title.TLabel').pack(anchor=tk.W)
        ttk.Label(self.setup_tab, text='Set up Apple USB support right here, then connect and trust your iPhone.', style='Muted.TLabel').pack(anchor=tk.W, pady=(6, 18))
        card = self._card(self.setup_tab)
        card.pack(fill=tk.X)
        ttk.Label(card, textvariable=self.usb_var, style='CardTitle.TLabel').pack(anchor=tk.W)
        ttk.Label(card, text='1   Install or repair Apple USB support\n2   Connect your iPhone with a data-capable cable\n3   Unlock it and tap Trust This Computer\n4   Open My iPhone, then choose your backup folder', style='Card.TLabel', justify=tk.LEFT).pack(anchor=tk.W, pady=18)
        buttons = ttk.Frame(card, style='Card.TFrame')
        buttons.pack(fill=tk.X)
        self.usb_btn = ttk.Button(buttons, text='Install / repair Apple USB support', style='Accent.TButton', command=self._setup_usb)
        self.usb_btn.pack(side=tk.LEFT)
        self.usb_update_btn = ttk.Button(buttons, text='Get latest Apple installer', command=lambda: self._setup_usb(force_download=True))
        self.usb_update_btn.pack(side=tk.LEFT, padx=10)
        ttk.Button(buttons, text='Refresh status', command=self._refresh_usb_status).pack(side=tk.RIGHT)
        ttk.Label(self.setup_tab, text='If Apple support is missing, RatioSync downloads Apple’s signed Windows iTunes installer directly from Apple. It installs iTunes and its USB components. Review Apple’s terms in its installer and approve Windows administrator access if requested. Internet is needed for the download; backups remain local.', style='Muted.TLabel', wraplength=930, justify=tk.LEFT).pack(anchor=tk.W, pady=18)
        ttk.Button(self.setup_tab, text='Read Apple’s software license', command=lambda: webbrowser.open(APPLE_LICENSE)).pack(anchor=tk.W)
        ttk.Label(self.setup_tab, text='Already have Apple support? RatioSync reuses it. A cached Apple MSI can be used offline after its digital signature is verified.', style='Muted.TLabel', wraplength=930).pack(anchor=tk.W, pady=18)

    def _build_settings(self) -> None:
        ttk.Label(self.settings_tab, text='Make it yours', style='Title.TLabel').pack(anchor=tk.W)
        appearance = self._card(self.settings_tab)
        appearance.pack(fill=tk.X, pady=16)
        ttk.Label(appearance, text='Appearance', style='CardTitle.TLabel').grid(row=0, column=0, sticky='w', pady=(0, 10))
        theme = ttk.Combobox(appearance, textvariable=self.theme_var, state='readonly', values=('Midnight','Daylight'), width=20)
        theme.grid(row=1, column=0, sticky='w')
        theme.bind('<<ComboboxSelected>>', self._change_theme)
        ttk.Label(appearance, text='Transfer workers (1–4)', style='Card.TLabel').grid(row=0, column=1, padx=(60, 0), sticky='w', pady=(0, 10))
        workers = ttk.Combobox(appearance, textvariable=self.concurrency_var, values=('1','2','3','4'), state='readonly', width=10)
        workers.grid(row=1, column=1, padx=(60, 0), sticky='w')
        workers.bind('<<ComboboxSelected>>', lambda event: self._save_settings())
        ttk.Label(self.settings_tab, text='Your release channel', style='Title.TLabel').pack(anchor=tk.W)
        ttk.Label(self.settings_tab, text='RatioSync uses its own release repository. The old iSyncLocal app will never replace your branded build.\nThe official channel is GitRatio/RatioSync. Turn off startup checks below to stay offline.', style='Muted.TLabel', wraplength=940).pack(anchor=tk.W, pady=8)
        repository = ttk.Frame(self.settings_tab)
        repository.pack(fill=tk.X, pady=6)
        ttk.Label(repository, text='GitHub repository').pack(side=tk.LEFT, padx=(0, 12))
        ttk.Entry(repository, textvariable=self.repository_var, width=44).pack(side=tk.LEFT)
        ttk.Button(repository, text='Save channel', command=self._save_settings).pack(side=tk.LEFT, padx=10)
        ttk.Checkbutton(self.settings_tab, text='Check for RatioSync updates at startup (contacts GitHub)', variable=self.auto_update_var, command=self._save_settings).pack(anchor=tk.W, pady=8)
        self.update_btn = ttk.Button(self.settings_tab, text='Check for updates', command=self._check_updates)
        self.update_btn.pack(anchor=tk.W)
        ttk.Label(self.settings_tab, text='Updates verify the release size and SHA-256 before installation. The previous executable is retained as a backup.', style='Muted.TLabel', wraplength=940).pack(anchor=tk.W, pady=12)

    def _build_about(self) -> None:
        ttk.Label(self.about_tab, text=f'{APP_NAME} {VERSION}', style='Title.TLabel').pack(anchor=tk.W)
        ttk.Label(self.about_tab, text=TAGLINE, style='Muted.TLabel').pack(anchor=tk.W, pady=(6, 18))
        ttk.Label(self.about_tab, text=ABOUT, justify=tk.LEFT, wraplength=930).pack(anchor=tk.W)
        ttk.Label(self.about_tab, text='Keyboard: Ctrl+Enter backs up • F5 reads device details • Tab moves between controls', style='Muted.TLabel', wraplength=930).pack(anchor=tk.W, pady=20)
        controls = ttk.Frame(self.about_tab)
        controls.pack(fill=tk.X)
        ttk.Button(controls, text='Read about RatioSync aloud', command=self._read_aloud).pack(side=tk.LEFT)
        ttk.Button(controls, text='Stop reading', command=self._stop_reading).pack(side=tk.LEFT, padx=8)
        ttk.Button(controls, text='Licenses & credits', command=self._show_licenses).pack(side=tk.RIGHT)
        ttk.Label(self.about_tab, text='Read aloud uses installed Windows voices and stays offline.', style='Muted.TLabel').pack(anchor=tk.W, pady=10)

    def _post(self, action) -> None:
        if not self._closing:
            self._actions.put(action)

    def _append(self, message: str) -> None:
        with self._lock:
            self._messages.append(f'{datetime.now():%H:%M:%S}  {message}')

    def _set_status(self, value: str) -> None:
        with self._lock:
            self._changes['status'] = value

    def _set_progress(self, current: int, total: int) -> None:
        with self._lock:
            self._changes['progress'] = (current, total)

    def _drain(self) -> None:
        if self._closing:
            return
        for _ in range(30):
            try:
                action = self._actions.get_nowait()
            except queue.Empty:
                break
            action()
        with self._lock:
            messages = [self._messages.popleft() for _ in range(min(100, len(self._messages)))]
            changes, self._changes = self._changes, {}
        if messages:
            self.log.configure(state=tk.NORMAL)
            self.log.insert(tk.END, '\n'.join(messages) + '\n')
            lines = int(self.log.index('end-1c').split('.')[0])
            if lines > 1500:
                self.log.delete('1.0', f'{lines - 1500}.0')
            self.log.see(tk.END)
            self.log.configure(state=tk.DISABLED)
        if 'status' in changes:
            self.status_var.set(changes['status'])
        if 'indexed' in changes: self.stats['Indexed'].set(str(changes['indexed']))
        if 'copied' in changes: self.stats['Copied'].set(str(changes['copied']))
        if 'progress' in changes:
            current, total = changes['progress']
            self.progress.stop()
            if total <= 0:
                self.progress.configure(mode='indeterminate')
                self.progress.start(16)
            else:
                self.progress.configure(mode='determinate', maximum=max(total, 1), value=min(current, total))
        self.master.after(80, self._drain)

    def _controls(self) -> None:
        active = self._busy or self._device_reading or self._watch_thread is not None
        for button in (self.sync_btn, self.usb_btn, self.usb_update_btn, self.device_read_btn):
            button.configure(state=tk.DISABLED if active else tk.NORMAL)
        self.watch_btn.configure(state=tk.DISABLED if self._busy or self._device_reading else tk.NORMAL)
        self.cancel_btn.configure(state=tk.NORMAL if self._busy and self._task is not None else tk.DISABLED)
        self.device_combo.configure(state=tk.DISABLED if active else 'readonly')

    def _finish_job(self) -> None:
        self._busy = False
        self._loop = self._task = None
        self.progress.stop()
        self._controls()

    def _selected_udid(self) -> str | None:
        index = self.device_combo.current()
        return self._devices[index] if 0 <= index < len(self._devices) else None

    def _poll_devices(self) -> None:
        if self._closing:
            return
        if not (self._busy or self._device_reading or self._watch_thread or self._polling):
            self._polling = True
            def worker():
                try:
                    from iphonephotosync.windows_usbmux import usbmux_reachable
                    devices = []
                    if usbmux_reachable(timeout=0.15):
                        from iphonephotosync.afc_client import list_connected_udids
                        async def query():
                            return await asyncio.wait_for(list_connected_udids(), timeout=3)
                        devices = asyncio.run(query())
                    self._post(lambda result=devices: self._apply_devices(result))
                except Exception:
                    pass
                finally:
                    self._post(lambda: setattr(self, '_polling', False))
            threading.Thread(target=worker, daemon=True).start()
        self.master.after(4000, self._poll_devices)

    def _apply_devices(self, devices: list[str]) -> None:
        if devices == self._devices:
            return
        previous = self._selected_udid()
        self._devices = devices
        self.device_combo.configure(values=tuple(f'USB device {index + 1} • …{udid[-4:]}' for index, udid in enumerate(devices)))
        if devices:
            self.device_combo.current(devices.index(previous) if previous in devices else 0)
            self._device_info = None
            self._render_device()
            self.device_title.set('iPhone connected')
            self.device_subtitle.set('Reading local details… Unlock and trust the phone if requested.')
            self._refresh_device(automatic=True)
        else:
            self.device_var.set('Connect your iPhone')
            self._device_info = None
            self._render_device()

    def _select_device(self, event=None) -> None:
        self._device_info = None
        self._render_device()
        self._refresh_device()

    def _refresh_device(self, automatic: bool = False) -> None:
        if self._busy or self._watch_thread or self._device_reading:
            return
        udid = self._selected_udid()
        if not udid:
            self._append('Connect an unlocked iPhone. Use USB setup if no device is detected.')
            self.notebook.select(self.setup_tab)
            return
        self._device_reading = True
        self._controls()
        def worker():
            try:
                from iphonephotosync.device_info import read_device_info
                async def query():
                    return await asyncio.wait_for(read_device_info(udid, pair=not automatic), timeout=45)
                info = asyncio.run(query())
                self._post(lambda: self._accept_device(info))
            except Exception:
                self._append('Device details unavailable. Unlock the iPhone, tap Trust, then click Read device details.')
            finally:
                def finished():
                    self._device_reading = False
                    self._controls()
                self._post(finished)
        threading.Thread(target=worker, daemon=True).start()

    def _accept_device(self, info: DeviceInfo) -> None:
        if self._selected_udid() != info.udid:
            return
        self._device_info = info
        self._render_device()
        self._append(f'Device ready: {info.model} • iOS {info.ios_version}.')

    def _render_device(self) -> None:
        info = self._device_info
        if info is None:
            for value in self.detail_vars.values():
                value.set('Not reported')
            self.device_title.set('Your iPhone belongs here')
            self.device_subtitle.set('Connect with USB, unlock, then tap Trust This Computer.')
            return
        self.device_title.set(info.model)
        self.device_subtitle.set(f'{info.name}  •  iOS {info.ios_version}  •  USB connected')
        values = {'Device name':info.name, 'Model':info.model, 'Product identifier':info.product_type,
            'iOS version':info.ios_version, 'Build':info.build_version,
            'Serial number': info.serial_number if self.reveal_var.get() else masked(info.serial_number),
            'Device ID':info.udid if self.reveal_var.get() else masked(info.udid), 'Model number':info.model_number,
            'Hardware model':info.hardware_model, 'Device class':info.device_class,
            'Storage':format_bytes(info.capacity_bytes), 'Available':format_bytes(info.available_bytes),
            'Battery': ('Not reported' if info.battery_percent is None else f'{info.battery_percent}%' + (' • Charging' if info.charging else ''))}
        for key, value in values.items():
            self.detail_vars[key].set(value)

    def _export_device(self) -> None:
        if self._device_info is None:
            messagebox.showinfo(APP_NAME, 'Read your connected iPhone details first.')
            return
        path = filedialog.asksaveasfilename(defaultextension='.json', initialfile='RatioSync-device-summary.json', filetypes=[('JSON summary','*.json')])
        if path:
            try:
                Path(path).write_text(json.dumps(self._device_info.export(self.reveal_var.get()), indent=2), encoding='utf-8')
                self._append('Device summary exported locally.')
            except OSError as exc:
                messagebox.showerror('Export failed', str(exc))

    def _refresh_usb_status(self) -> None:
        def worker():
            from iphonephotosync.windows_usbmux import classic_amds_service_installed, classic_amds_service_running, usbmux_reachable
            if usbmux_reachable(timeout=0.2):
                text = 'Apple USB transport is ready'
            elif classic_amds_service_running():
                text = 'Apple service is running • reconnect your iPhone'
            elif classic_amds_service_installed():
                text = 'Apple support found • service needs repair'
            else:
                text = 'Apple USB support needs installation'
            self._post(lambda: self.usb_var.set(text))
        threading.Thread(target=worker, daemon=True).start()

    def _setup_usb(self, force_download: bool = False) -> None:
        if self._busy or self._watch_thread or self._device_reading:
            return
        self._busy = True
        self._controls()
        self._set_status('Setting up Apple USB support…')
        self._append('USB setup may open Apple’s installer and request Windows administrator approval.')
        def worker():
            try:
                from iphonephotosync.windows_usbmux import install_classic_amds
                def progress(message):
                    self._append(message)
                    self._set_status(message)
                ok, message = install_classic_amds(on_progress=progress, force_download=force_download)
                self._append(message)
                self._set_status('USB support ready' if ok else message)
                self._post(self._refresh_usb_status)
            except Exception as exc:
                self._append(f'USB setup could not finish: {exc}')
                self._set_status('USB setup needs attention. See Activity.')
            finally:
                self._post(self._finish_job)
        threading.Thread(target=worker, daemon=True).start()
        self.notebook.select(self.backup_tab)

    def _browse(self) -> None:
        path = filedialog.askdirectory(initialdir=self.dest_var.get() or str(Path.home()), mustexist=False)
        if path:
            self.dest_var.set(path)

    def _destination(self) -> Path | None:
        if not self.dest_var.get().strip():
            messagebox.showinfo(APP_NAME, 'Choose a folder for your original photos and videos first.')
            self.dest_entry.focus_set()
            return None
        try:
            path = Path(self.dest_var.get().strip()).expanduser().resolve()
            path.mkdir(parents=True, exist_ok=True)
            self._cfg.destination = path
            save_config(self._cfg)
            return path
        except OSError as exc:
            messagebox.showerror('Backup folder', str(exc))
            return None

    def _save_dest(self) -> None:
        destination = self._destination()
        if destination:
            self.dest_var.set(str(destination))
            self._append('Backup destination saved.')

    def _open_folder(self) -> None:
        destination = self._destination()
        if destination:
            os.startfile(destination)

    def _sync_now(self) -> None:
        if self._busy or self._watch_thread or self._device_reading:
            return
        destination = self._destination()
        if destination is None:
            return
        self._busy = True
        self._controls()
        udid, concurrency = self._selected_udid(), self._cfg.concurrency
        self.notebook.select(self.backup_tab)
        self._set_status('Indexing your iPhone…')
        def worker():
            loop = asyncio.new_event_loop()
            self._loop = loop
            def progress(phase, current, total, message):
                self._append(message)
                self._set_status(message[:150])
                if phase in {'scan','copy','done'}:
                    self._set_progress(current, total or (1 if phase == 'done' else 0))
                # Coalesce counters with progress rather than queueing thousands of callbacks.
                with self._lock:
                    if phase == 'scan': self._changes['indexed'] = current
                    elif phase == 'copy': self._changes['copied'] = current
            try:
                from iphonephotosync.sync import sync_to
                self._task = loop.create_task(sync_to(destination, udid=udid, concurrency=concurrency, on_structured=progress))
                self._post(self._controls)
                result = loop.run_until_complete(self._task)
                self._append(f'Backup complete: {result.copied} copied, {result.skipped} already safe, {result.failed} failed.')
                self._set_status('Backup complete' if not result.failed else f'Backup finished with {result.failed} failed file(s). See Activity.')
                def show_result():
                    self.stats['Indexed'].set(str(result.scanned))
                    self.stats['Copied'].set(str(result.copied))
                    self.stats['Already safe'].set(str(result.skipped))
                self._post(show_result)
            except asyncio.CancelledError:
                self._append('Backup cancelled. Complete files remain safe; sync again to resume.')
                self._set_status('Cancelled • ready to resume later')
            except Exception as exc:
                self._append(f'Backup needs attention: {exc}')
                self._set_status('Backup needs attention. See Activity.')
            finally:
                loop.run_until_complete(loop.shutdown_asyncgens())
                loop.run_until_complete(loop.shutdown_default_executor())
                loop.close()
                self._post(self._finish_job)
        threading.Thread(target=worker, daemon=True).start()

    def _cancel_sync(self) -> None:
        if self._loop and self._task:
            try:
                self._loop.call_soon_threadsafe(self._task.cancel)
                self.cancel_btn.configure(state=tk.DISABLED)
                self._set_status('Cancelling safely…')
            except RuntimeError:
                pass

    def _toggle_watch(self) -> None:
        if self._watch_thread:
            self._watch_stop_requested = True
            if self._watch_loop and self._watch_stop:
                try:
                    self._watch_loop.call_soon_threadsafe(self._watch_stop.set)
                except RuntimeError:
                    pass
            self.watch_btn.configure(text='Stopping after current backup…', state=tk.DISABLED)
            self._append('Auto-sync will stop after the current backup finishes.')
            return
        if self._busy or self._device_reading:
            return
        destination = self._destination()
        if destination is None:
            return
        udid, concurrency = self._selected_udid(), self._cfg.concurrency
        self._watch_stop_requested = False
        self._cfg.watch = True
        save_config(self._cfg)
        def worker():
            loop = asyncio.new_event_loop()
            self._watch_loop = loop
            self._watch_stop = asyncio.Event()
            if self._watch_stop_requested:
                self._watch_stop.set()
            try:
                from iphonephotosync.watch import watch_and_sync
                loop.run_until_complete(watch_and_sync(destination, device_udid=udid, concurrency=concurrency,
                    stop_event=self._watch_stop, on_progress=lambda message: (self._append(message), self._set_status(message[:150]))))
            except Exception as exc:
                self._append(f'Auto-sync stopped: {exc}')
            finally:
                loop.run_until_complete(loop.shutdown_asyncgens())
                loop.run_until_complete(loop.shutdown_default_executor())
                loop.close()
                def finished():
                    self._watch_thread = self._watch_loop = self._watch_stop = None
                    self._cfg.watch = False
                    save_config(self._cfg)
                    self.watch_btn.configure(text='Auto-sync on connect')
                    self._controls()
                self._post(finished)
                self._set_status('Ready when you are')
        self._watch_thread = threading.Thread(target=worker, daemon=True)
        self.watch_btn.configure(text='Stop auto-sync')
        self._controls()
        self._watch_thread.start()

    def _change_theme(self, event=None) -> None:
        self._cfg.theme = self.theme_var.get()
        self.colors = apply_theme(self.master, self._cfg.theme)
        self.log.configure(background=self.colors['card'], foreground=self.colors['text'], insertbackground=self.colors['text'])
        save_config(self._cfg)

    def _save_settings(self) -> None:
        repository = self.repository_var.get().strip()
        if repository:
            try:
                from iphonephotosync.updates import validate_repository
                validate_repository(repository)
            except ValueError as exc:
                messagebox.showerror('Update channel', str(exc))
                return
        self._cfg.update_repository = repository
        self._cfg.check_updates = self.auto_update_var.get()
        self._cfg.concurrency = int(self.concurrency_var.get())
        save_config(self._cfg)
        self._append('Settings saved. Your device identifiers stay local.')

    def _check_updates(self, automatic: bool = False) -> None:
        if self._update_busy or (automatic and not self._cfg.check_updates):
            return
        repository = self._cfg.update_repository
        if not repository:
            if not automatic:
                messagebox.showinfo('RatioSync updates', 'No RatioSync release channel has been published yet. Add your owner/repository in Settings when it is available.')
            return
        self._update_busy = True
        self.update_btn.configure(state=tk.DISABLED)
        def worker():
            try:
                from iphonephotosync.updates import latest_update
                release = latest_update(repository)
                self._update_release = release
                self._append(f'RatioSync update {release["tag"]} is available.' if release else 'You have the latest published RatioSync release.')
                self._post(lambda: self.update_btn.configure(text='Download update' if release else 'Check for updates', command=self._download_update if release else self._check_updates))
            except Exception as exc:
                self._append(f'Update check unavailable: {exc}')
            finally:
                self._post(self._finish_update)
        threading.Thread(target=worker, daemon=True).start()

    def _finish_update(self) -> None:
        self._update_busy = False
        self.update_btn.configure(state=tk.NORMAL)

    def _download_update(self) -> None:
        if self._update_busy or not self._update_release:
            return
        release = dict(self._update_release)
        self._update_busy = True
        self.update_btn.configure(state=tk.DISABLED)
        def worker():
            try:
                from iphonephotosync.config import config_dir
                from iphonephotosync.updates import download_update
                target = download_update(release, config_dir() / 'updates')
                self._update_target = target
                self._post(lambda: self.update_btn.configure(text='Restart and install', command=self._apply_update))
                self._append('Update verified. Finish your backup, then restart and install.')
            except Exception as exc:
                self._append(f'Update download failed: {exc}')
            finally:
                self._post(self._finish_update)
        threading.Thread(target=worker, daemon=True).start()

    def _apply_update(self) -> None:
        if self._busy or self._watch_thread or self._device_reading or not self._update_target:
            self._append('Finish the current operation and stop auto-sync before updating.')
            return
        try:
            from iphonephotosync.updates import install_update_on_exit
            install_update_on_exit(self._update_target)
            self._closing = True
            self._stop_reading()
            self.master.destroy()
        except Exception as exc:
            messagebox.showerror('RatioSync update', str(exc))

    def _read_aloud(self) -> None:
        self._stop_reading()
        text = base64.b64encode((APP_NAME + '. ' + ABOUT).encode('utf-8')).decode('ascii')
        script = f"$ErrorActionPreference='Stop'; $text=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{text}')); $voice=New-Object -ComObject SAPI.SpVoice; [void]$voice.Speak($text)"
        encoded = base64.b64encode(script.encode('utf-16-le')).decode('ascii')
        try:
            self._speech_process = subprocess.Popen(['powershell.exe','-NoProfile','-EncodedCommand',encoded],
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._append('Reading About using local Windows speech. Use Stop reading to end playback.')
        except OSError:
            messagebox.showinfo(APP_NAME, 'Windows read-aloud is unavailable. The same information is available as text.')

    def _stop_reading(self) -> None:
        if self._speech_process and self._speech_process.poll() is None:
            self._speech_process.terminate()
        self._speech_process = None

    def _show_licenses(self) -> None:
        base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[2]))
        try:
            contents = (base / 'THIRD-PARTY-NOTICES.txt').read_text(encoding='utf-8')
        except OSError:
            contents = 'RatioSync includes iSyncLocal (MIT) and pymobiledevice3 (GPL-3.0-or-later). See the source and license files included with this distribution.'
        window = tk.Toplevel(self.master)
        window.title('RatioSync • Licenses & credits')
        window.geometry('760x560')
        text = scrolledtext.ScrolledText(window, wrap=tk.WORD, padx=18, pady=18)
        text.pack(fill=tk.BOTH, expand=True)
        text.insert('1.0', contents)
        text.configure(state=tk.DISABLED)

    def _on_close(self) -> None:
        if self._busy or self._watch_thread or self._device_reading or self._update_busy:
            messagebox.showinfo(APP_NAME, 'Finish USB setup or device reading, cancel your backup, and stop auto-sync before closing.')
            return
        self._closing = True
        self._stop_reading()
        self.master.destroy()

def run_gui() -> None:
    root = tk.Tk()
    root.title(f'{APP_NAME} • iPhone backup')
    root.geometry('1080x850')
    root.minsize(990, 780)
    App(root)
    root.mainloop()
