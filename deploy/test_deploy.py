"""Offline deployment checks. No Docker daemon, Android or real ADB keys required."""
import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import launcher
import prepare


class DeploymentTests(unittest.TestCase):
    def test_secure_adbd_patch(self):
        props = 'ro.secure=1\nro.adb.secure=1\nro.debuggable=0\nro.build.version.incremental=redroid16b\n'
        rc = 'on boot && property:ro.hardware=redroid\n    start adbd\n'
        patched, init = prepare.overrides(props, rc)
        self.assertIn('ro.adb.secure=1\n', patched)
        self.assertIn('ro.secure=1\n', patched)
        self.assertIn('ro.debuggable=1\n', patched)
        self.assertIn('setprop service.adb.root 1\n    start adbd', init)
        self.assertIn('service ad12-home /system/bin/sh /data/adb/ad12-home/desktop.sh', init)
        with self.assertRaises(ValueError):
            prepare.overrides(props.replace('ro.adb.secure=1', 'ro.adb.secure=0'), rc)

    def test_keys_are_deduplicated_and_comments_removed(self):
        token = base64.b64encode(bytes(524))
        with tempfile.TemporaryDirectory() as folder:
            key = Path(folder) / 'client.pub'
            key.write_bytes(token + b' example\r\n' + token)
            self.assertEqual(prepare.public_keys([key]), token + b'\n')
            for bad in [b'', b'ssh-ed25519 not-an-adb-key', b'not-an-adb-key', b'AAAA']:
                key.write_bytes(bad)
                with self.assertRaises(ValueError):
                    prepare.public_keys([key])

    def test_wrong_digest_before_import(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / 'archive'
            archive.write_bytes(b'corrupt')
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                prepare.read_archive(archive)

    def test_install_checks_target_before_any_writes(self):
        results = ['redroid16b', '1', '1', '2000']
        calls = []
        def run(cmd):
            calls.append(cmd)
            return results.pop(0)
        with patch.object(launcher, 'output', run):
            with self.assertRaises(ValueError):
                launcher.verify_device('adb', 'local-test')
        self.assertTrue(all(cmd[:4] == ['adb', '-s', 'local-test', 'shell'] for cmd in calls))
        self.assertEqual(calls[-1][4:], ['id', '-u'])


if __name__ == '__main__':
    unittest.main()
