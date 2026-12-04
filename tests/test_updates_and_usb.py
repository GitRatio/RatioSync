import hashlib
import io
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from iphonephotosync import updates
from iphonephotosync.config import AppConfig, load_config, save_config

class UpdateTests(unittest.TestCase):
    def test_versions(self):
        self.assertGreater(updates.version_tuple('v0.10.0'), updates.version_tuple('0.2.1'))
        for value in ('v1.0.0/../../', 'next', '1.0.0-beta'):
            with self.assertRaises(ValueError): updates.version_tuple(value)

    def test_verified_download_and_checksum_rejection(self):
        data = io.BytesIO()
        with zipfile.ZipFile(data, 'w') as archive:
            archive.writestr('RatioSync.exe', b'MZtest')
            archive.writestr('../escape.txt', b'never extract')
        body = data.getvalue()
        release = {'tag':'v1.1.0', 'repository':'example/ratiosync', 'url':'https://github.com/example/ratiosync/releases/download/v1.1.0/app.zip',
                   'digest':'sha256:'+hashlib.sha256(body).hexdigest(), 'size':len(body)}
        with TemporaryDirectory() as temp:
            with patch.object(updates.urllib.request, 'urlopen', return_value=io.BytesIO(body)):
                target = updates.download_update(release, Path(temp))
            self.assertEqual(target.read_bytes(), b'MZtest')
            self.assertFalse((Path(temp)/'escape.txt').exists())
            release['digest'] = 'sha256:'+'0'*64
            with patch.object(updates.urllib.request, 'urlopen', return_value=io.BytesIO(body)):
                with self.assertRaises(ValueError): updates.download_update(release, Path(temp))
            self.assertFalse((target.parent/'update.zip.part').exists())

    def test_config_update_preference(self):
        with TemporaryDirectory() as temp:
            with patch('iphonephotosync.config.config_dir', return_value=Path(temp)):
                config = AppConfig(destination=Path(temp), check_updates=False)
                save_config(config)
                self.assertFalse(load_config().check_updates)

    def test_nonzero_installer_does_not_report_success(self):
        from iphonephotosync import windows_usbmux as usb
        from subprocess import CompletedProcess
        with patch.object(usb.os, 'name', 'nt'), patch.object(usb, 'classic_amds_service_installed', return_value=False), patch.object(usb, 'find_amds_msi', return_value=None), patch.object(usb, 'install_script_path', return_value=Path(__file__)), patch.object(usb.subprocess, 'run', return_value=CompletedProcess([], 1, '', 'cancelled')):
            ok, message = usb.install_classic_amds(download_if_missing=False)
        self.assertFalse(ok)
        self.assertIn('cancelled', message)

    def test_upstream_check_uses_newer_stable_only(self):
        import json
        payload = {'tag_name':'v1.1.0', 'assets':[{'name':'RatioSync-1.1.0-windows-x64.zip',
            'browser_download_url':'https://github.com/example/ratiosync/releases/download/v1.1.0/test.zip',
            'size':20, 'digest':'sha256:'+'a'*64}]}
        with patch.object(updates.urllib.request, 'urlopen', return_value=io.BytesIO(json.dumps(payload).encode())):
            self.assertEqual(updates.latest_update('example/ratiosync')['tag'], 'v1.1.0')
        payload['prerelease'] = True
        with patch.object(updates.urllib.request, 'urlopen', return_value=io.BytesIO(json.dumps(payload).encode())):
            self.assertIsNone(updates.latest_update('example/ratiosync'))

    def test_unsigned_update_is_rejected_without_network(self):
        with TemporaryDirectory() as temp, patch.object(updates.urllib.request, 'urlopen') as network:
            with self.assertRaises(ValueError):
                updates.download_update({'digest':None}, Path(temp))
            network.assert_not_called()

    def test_restart_helper_preserves_backup_and_quotes_paths(self):
        import base64
        import sys
        import subprocess
        from iphonephotosync import updates
        with patch.object(updates, '__name__', 'iphonephotosync.updates'), patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'executable', "C:\\apps\\O'Brien\\RatioSync.exe"), patch.object(subprocess, 'Popen') as launch:
            updates.install_update_on_exit(Path("C:/updates/O'Brien/RatioSync.exe"))
        args = launch.call_args.args[0]
        script = base64.b64decode(args[-1]).decode('utf-16-le')
        self.assertIn("O''Brien", script)
        self.assertIn("'.previous'", script)
        self.assertIn('Wait-Process -Id', script)
