"""Destination filename formatting."""

from __future__ import annotations

from datetime import datetime
from pathlib import PurePosixPath


def format_dest_name(original_name: str, capture_time: datetime) -> str:
    """Build ``YYYY_MM_DD_HH_mm_{original}`` from capture time and original filename."""
    prefix = capture_time.strftime("%Y_%m_%d_%H_%M")
    return f"{prefix}_{original_name}"


def dest_name_for_path(remote_path: PurePosixPath, capture_time: datetime) -> str:
    """Format a remote DCIM path into the flat destination filename."""
    return format_dest_name(remote_path.name, capture_time)
