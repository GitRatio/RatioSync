import asyncio
from datetime import datetime
from pathlib import Path, PurePosixPath
from unittest.mock import AsyncMock, MagicMock, patch
import pytest
from iphonephotosync.afc_client import RemoteFile, _stat_all
from iphonephotosync.config import AppConfig, load_config, save_config
from iphonephotosync.device_info import from_values, masked
from iphonephotosync.installer import install_files
from iphonephotosync.sync import plan_transfers, _filter_still_needed
from iphonephotosync.updates import validate_repository
from iphonephotosync.usb_setup import _apple_url, verify_apple_signature

def test_details_are_local_and_identifiers_require_explicit_export():
    info = from_values('private-device-id', {'ProductType':'iPhone16,1', 'DeviceName':'My phone',
        'SerialNumber':'TESTSERIAL1234', 'ProductVersion':'18.0'},
        {'TotalDiskCapacity':256 * 1024**3}, {'BatteryCurrentCapacity':78, 'BatteryIsCharging':True})
    assert info.model == 'iPhone 15 Pro'
    assert info.battery_percent == 78 and info.charging
    assert 'serial_number' not in info.export()
    assert 'udid' not in info.export()
    assert info.export(True)['serial_number'] == 'TESTSERIAL1234'
    assert 'TESTSERIAL' not in masked(info.serial_number)

def test_unknown_devices_and_optional_fields_are_not_invented():
    info = from_values('test', {'ProductType':'iPhone999,1'}, {'TotalDiskCapacity':True}, {'BatteryCurrentCapacity':101})
    assert info.model == 'iPhone999,1'
    assert info.serial_number == 'Not reported'
    assert info.battery_percent is None and info.capacity_bytes is None

def test_same_names_in_different_dcim_folders_remain_distinct_and_resumable():
    date = datetime(2026, 1, 1, 12, 0)
    files = [RemoteFile(PurePosixPath(f'/DCIM/{folder}/IMG_0001.HEIC'), 100, date)
             for folder in ('101APPLE','100APPLE')]
    plan, skipped = plan_transfers(files, {})
    assert len({name for _, name in plan}) == 2 and skipped == 0
    existing = {name:remote.size for remote, name in plan}
    assert plan_transfers(list(reversed(files)), existing) == ([], 2)

def test_phone_stat_workers_are_bounded_and_results_keep_order():
    async def scenario():
        active = maximum = 0
        async def stat(path):
            nonlocal active, maximum
            active += 1
            maximum = max(maximum, active)
            await asyncio.sleep(0)
            active -= 1
            return {'st_size':int(path.rsplit('/',1)[-1]), 'st_mtime':datetime(2026,1,1)}
        afc = MagicMock()
        afc.stat = stat
        paths = [PurePosixPath(f'/DCIM/{index}') for index in range(2000)]
        results = await _stat_all(afc, paths, 4, None)
        assert maximum <= 4
        assert [result[0] for result in results] == list(range(2000))
    asyncio.run(scenario())

def test_resume_checks_pending_targets_without_rescanning_archive(tmp_path):
    file = RemoteFile(PurePosixPath('/DCIM/a.JPG'), 3, datetime(2026,1,1))
    (tmp_path/'a.JPG').write_bytes(b'abc')
    with patch('iphonephotosync.sync.scan_destination', side_effect=AssertionError('unneeded full scan')):
        assert _filter_still_needed([(file,'a.JPG')], tmp_path) == []

def test_apple_download_hosts_are_restricted():
    assert _apple_url('https://secure-appldnld.apple.com/test.exe')
    for url in ('http://apple.com/test.exe','https://apple.com.evil.test/file','https://apple.com@evil.test/file','https://evil.test/apple.com', 'https://apple.com:444/test.exe'):
        assert not _apple_url(url)

def test_apple_signature_must_be_valid_and_published_by_apple():
    result = MagicMock(returncode=0, stdout='{"valid":true,"publisher":"CN=Apple Inc., O=Apple Inc., C=US"}')
    with patch('iphonephotosync.usb_setup._powershell', return_value=result):
        verify_apple_signature(Path('test.exe'))
        result.stdout = '{"valid":true,"publisher":"CN=Fake, O=Not Apple Inc., C=US"}'
        with pytest.raises(ValueError): verify_apple_signature(Path('test.exe'))
        result.stdout = '{"valid":false,"publisher":"O=Apple Inc."}'
        with pytest.raises(ValueError): verify_apple_signature(Path('test.exe'))

def test_rebrand_cannot_update_to_the_old_application():
    for value in ('pashza/isynclocal', '', '../evil', 'https://github.com/test/repo'):
        with pytest.raises(ValueError): validate_repository(value)
    assert validate_repository('example/RatioSync') == 'example/RatioSync'

def test_install_preserves_settings_and_keeps_previous_executable(tmp_path):
    source, target = tmp_path/'payload', tmp_path/'installed'
    source.mkdir()
    target.mkdir()
    (source/'RatioSync.exe').write_bytes(b'new-build')
    (source/'LICENSE').write_text('license')
    (target/'RatioSync.exe').write_bytes(b'previous-build')
    (target/'photos.jpg').write_bytes(b'original-photo')
    executable = install_files(source, target)
    assert executable.read_bytes() == b'new-build'
    assert (target/'RatioSync.exe.previous').read_bytes() == b'previous-build'
    assert (target/'photos.jpg').read_bytes() == b'original-photo'

def test_config_migrates_only_preferences_without_legacy_update_channel(tmp_path):
    legacy = tmp_path/'.iphonephotosync'
    legacy.mkdir()
    (legacy/'config.toml').write_text('destination = "D:/Photos"\ncheck_updates = true\n')
    with patch('iphonephotosync.config.Path.home', return_value=tmp_path):
        config = load_config()
        assert str(config.destination).replace('\\','/') == 'D:/Photos'
        assert not config.check_updates and config.update_repository == "GitRatio/RatioSync"
        config.theme = 'Daylight'
        save_config(config)
        assert load_config().theme == 'Daylight'
    assert (legacy/'config.toml').read_text().endswith('check_updates = true\n')

def test_connection_is_closed_when_optional_info_fails():
    from iphonephotosync.device_info import read_device_info
    client = MagicMock()
    client.get_value = AsyncMock(side_effect=[{'ProductType':'iPhone16,1'}, RuntimeError('missing'), RuntimeError('missing')])
    client.close = AsyncMock()
    with patch('pymobiledevice3.lockdown.create_using_usbmux', AsyncMock(return_value=client)), patch('pymobiledevice3.pair_records.create_pairing_records_cache_folder', return_value=Path('.')), patch('pymobiledevice3.pair_records.get_local_pairing_record', return_value={}), patch('pymobiledevice3.pair_records.get_itunes_pairing_record', return_value=None):
        info = asyncio.run(read_device_info('test'))
    assert info.model == 'iPhone 15 Pro' and info.battery_percent is None
    client.close.assert_awaited_once()

def test_usb_download_retries_only_transient_network_failures(tmp_path):
    import urllib.error
    from iphonephotosync.usb_setup import download_apple_installer
    with patch('iphonephotosync.usb_setup._download_apple_installer_once', side_effect=[urllib.error.URLError('temporary'),tmp_path/'installer.exe']) as download, patch('iphonephotosync.usb_setup.time.sleep'):
        assert download_apple_installer() == tmp_path/'installer.exe'
        assert download.call_count == 2
    with patch('iphonephotosync.usb_setup._download_apple_installer_once', side_effect=ValueError('invalid signature')) as download:
        with pytest.raises(ValueError): download_apple_installer()
        assert download.call_count == 1

def test_cancel_during_phone_index_closes_connection():
    from iphonephotosync.sync import _scan_phone, SyncResult
    client=MagicMock(device_name='Test',udid='fake')
    client.list_dcim_files=AsyncMock(side_effect=asyncio.CancelledError)
    client.close=AsyncMock()
    with patch('iphonephotosync.sync.connect',AsyncMock(return_value=client)), patch('iphonephotosync.windows_usbmux.ensure_usbmux_running',return_value=(True,'ready')):
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(_scan_phone(udid='fake',allow_wifi=False,result=SyncResult(),log=lambda *a,**k:None))
    client.close.assert_awaited_once()

def test_offline_entry_diagnostic_writes_module_results(tmp_path):
    import sys
    import json
    from iphonephotosync.__main__ import main
    report=tmp_path/'imports.json'
    with patch.object(sys,'argv',['RatioSync','--self-test',str(report)]):
        with pytest.raises(SystemExit) as result:
            main()
    assert result.value.code == 0
    assert all(value=='OK' for value in json.loads(report.read_text()).values())

def test_windowed_version_command_does_not_require_console():
    import sys
    from iphonephotosync.__main__ import main
    with patch.object(sys,'argv',['RatioSync','--version']), patch.object(sys,'stdout',None):
        main()
