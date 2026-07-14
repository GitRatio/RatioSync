"""Persistent user config (~/.iphonephotosync/config.toml)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


CONFIG_DIR_NAME = ".iphonephotosync"
CONFIG_FILE_NAME = "config.toml"


@dataclass
class AppConfig:
    destination: Path | None = None
    watch: bool = False

    def ensure_destination(self) -> Path:
        if self.destination is None:
            raise ValueError(
                "No destination folder configured. Set one with "
                "`iphonephotosync sync --dest PATH` or in the GUI."
            )
        return self.destination


def config_dir() -> Path:
    return Path.home() / CONFIG_DIR_NAME


def config_path() -> Path:
    return config_dir() / CONFIG_FILE_NAME


def load_config() -> AppConfig:
    path = config_path()
    if not path.is_file():
        return AppConfig()

    with path.open("rb") as fh:
        data = tomllib.load(fh)

    dest_raw = data.get("destination")
    destination = Path(dest_raw).expanduser() if dest_raw else None
    return AppConfig(
        destination=destination,
        watch=bool(data.get("watch", False)),
    )


def save_config(config: AppConfig) -> Path:
    config_dir().mkdir(parents=True, exist_ok=True)
    path = config_path()
    dest = "" if config.destination is None else str(config.destination)
    watch = "true" if config.watch else "false"
    # Minimal TOML writer — avoids an extra dependency for two keys.
    path.write_text(
        f'destination = "{_escape_toml(dest)}"\nwatch = {watch}\n',
        encoding="utf-8",
    )
    return path


def _escape_toml(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')
