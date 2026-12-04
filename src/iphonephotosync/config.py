"""Atomic settings with a read-only migration from the previous application's config."""
from __future__ import annotations
import json
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from iphonephotosync.brand import UPDATE_REPOSITORY

CONFIG_DIR_NAME = ".ratiosync"
CONFIG_FILE_NAME = "config.toml"

@dataclass
class AppConfig:
    destination: Path | None = None
    watch: bool = False
    check_updates: bool = True
    update_repository: str = UPDATE_REPOSITORY
    theme: str = "Midnight"
    concurrency: int = 2

    def ensure_destination(self) -> Path:
        if self.destination is None:
            raise ValueError("Choose a backup destination in RatioSync first.")
        return self.destination

def config_dir() -> Path:
    return Path.home() / CONFIG_DIR_NAME

def config_path() -> Path:
    return config_dir() / CONFIG_FILE_NAME

def load_config() -> AppConfig:
    path = config_path()
    legacy = False
    if not path.is_file():
        path = Path.home() / ".iphonephotosync" / CONFIG_FILE_NAME
        legacy = True
    if not path.is_file():
        return AppConfig()
    try:
        with path.open("rb") as source:
            data = tomllib.load(source)
    except (OSError, tomllib.TOMLDecodeError):
        return AppConfig()
    return AppConfig(
        destination=Path(data["destination"]).expanduser() if data.get("destination") else None,
        watch=bool(data.get("watch", False)),
        check_updates=False if legacy else bool(data.get("check_updates", False)),
        update_repository=str(data.get("update_repository", UPDATE_REPOSITORY)),
        theme=data.get("theme") if data.get("theme") in {"Midnight", "Daylight"} else "Midnight",
        concurrency=max(1, min(4, int(data.get("concurrency", 2)))) if isinstance(data.get("concurrency", 2), int) else 2,
    )

def save_config(config: AppConfig) -> Path:
    config_dir().mkdir(parents=True, exist_ok=True)
    data = {
        "destination": str(config.destination) if config.destination else "",
        "watch": config.watch, "check_updates": config.check_updates,
        "update_repository": config.update_repository, "theme": config.theme,
        "concurrency": config.concurrency,
    }
    body = "".join(f"{key} = {json.dumps(value, ensure_ascii=True)}\n" for key, value in data.items())
    temp = config_path().with_suffix(".tmp")
    temp.write_text(body, encoding="utf-8")
    os.replace(temp, config_path())
    return config_path()
