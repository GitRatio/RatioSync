"""Unit tests that do not require a connected iPhone."""

from __future__ import annotations

from datetime import datetime
from pathlib import PurePosixPath

from iphonephotosync.afc_client import RemoteFile
from iphonephotosync.naming import dest_name_for_path, format_dest_name
from iphonephotosync.sync import plan_transfers, scan_destination


def test_format_dest_name():
    assert (
        format_dest_name("IMG_0706.HEIC", datetime(2026, 7, 3, 19, 36, 12))
        == "2026_07_03_19_36_IMG_0706.HEIC"
    )


def test_dest_name_for_path():
    path = PurePosixPath("/DCIM/100APPLE/IMG_0705.MOV")
    assert (
        dest_name_for_path(path, datetime(2026, 7, 3, 19, 36))
        == "2026_07_03_19_36_IMG_0705.MOV"
    )


def test_plan_skips_matching_size():
    remote = [
        RemoteFile(
            path=PurePosixPath("/DCIM/100APPLE/IMG_0001.HEIC"),
            size=1000,
            mtime=datetime(2026, 1, 2, 3, 4),
        )
    ]
    dest = {"2026_01_02_03_04_IMG_0001.HEIC": 1000}
    to_copy, skipped = plan_transfers(remote, dest)
    assert skipped == 1
    assert to_copy == []


def test_plan_copies_missing_and_wrong_size():
    remote = [
        RemoteFile(
            path=PurePosixPath("/DCIM/100APPLE/IMG_0001.HEIC"),
            size=1000,
            mtime=datetime(2026, 1, 2, 3, 4),
        ),
        RemoteFile(
            path=PurePosixPath("/DCIM/100APPLE/IMG_0002.AAE"),
            size=50,
            mtime=datetime(2026, 1, 2, 3, 4),
        ),
    ]
    dest = {"2026_01_02_03_04_IMG_0001.HEIC": 0}  # empty / corrupt
    to_copy, skipped = plan_transfers(remote, dest)
    assert skipped == 0
    names = [name for _, name in to_copy]
    assert "2026_01_02_03_04_IMG_0001.HEIC" in names  # overwrite bad
    assert "2026_01_02_03_04_IMG_0002.AAE" in names


def test_scan_destination(tmp_path):
    good = tmp_path / "a.HEIC"
    good.write_bytes(b"abc")
    partial = tmp_path / "b.HEIC.partial"
    partial.write_bytes(b"xx")
    sizes = scan_destination(tmp_path)
    assert sizes == {"a.HEIC": 3}


def test_scan_ignores_dotfiles(tmp_path):
    (tmp_path / ".hidden.HEIC").write_bytes(b"nope")
    (tmp_path / "keep.HEIC").write_bytes(b"yes")
    assert scan_destination(tmp_path) == {"keep.HEIC": 3}


def test_save_and_clear_state(tmp_path):
    from iphonephotosync.afc_client import RemoteFile
    from iphonephotosync.sync import clear_sync_state, save_sync_state, state_path

    remote = RemoteFile(
        path=PurePosixPath("/DCIM/100APPLE/IMG_0001.HEIC"),
        size=10,
        mtime=datetime(2026, 1, 2, 3, 4),
    )
    save_sync_state(
        tmp_path,
        device_udid="x",
        device_name="Phone",
        pending=[(remote, "2026_01_02_03_04_IMG_0001.HEIC")],
        copied=0,
        skipped=1,
        failed=0,
        total=1,
    )
    assert state_path(tmp_path).is_file()
    clear_sync_state(tmp_path)
    assert not state_path(tmp_path).is_file()

