"""Offline checks for authenticated boot and immutable desktop installation."""
import tarfile
import unittest
from unittest.mock import patch

import clean_image as image


class CleanImageTests(unittest.TestCase):
    def test_unverified_apk(self):
        with self.assertRaises(ValueError):
            image.payloads('', '', b'untrusted')

    def test_desktop(self):
        props = ('ro.secure=1\nro.adb.secure=1\nro.debuggable=0\n'
                 'ro.build.version.incremental=redroid16b\n')
        init = 'on boot && property:ro.hardware=redroid\n    start adbd\n'
        apk = bytes(9)
        with patch.object(image, 'APK_SHA256', image.hashlib.sha256(apk).hexdigest()):
            files = image.payloads(props, init, apk)
        self.assertIn(b'ro.adb.secure=1\n', files[image.prepare.PROPS])
        self.assertIn(b'ro.debuggable=1\n', files[image.prepare.PROPS])
        self.assertIn(b'setprop service.adb.root 1\n    start adbd', files[image.prepare.INIT])
        self.assertIn(b'/system/etc/ad12-home/bootstrap.sh', files[image.prepare.INIT])
        boot = files[image.BASE + '/bootstrap.sh']
        self.assertIn(b'pm install -R --user 0 -S 9', boot)
        self.assertLess(boot.index(b'cmp -s'), boot.index(b'set-home-activity'))
        self.assertNotIn(b'/data/adb', files[image.BASE + '/desktop.sh'])
        self.assertNotIn(b'pm uninstall', boot)

    def test_reject_private_and_ambiguous_paths(self):
        for names in (['adb_keys'], ['data/misc/adb/adb_keys'], ['data/app/example.apk'],
                      ['../etc/passwd'], ['/system/file'], ['system/file', './system/file']):
            with self.subTest(names=names), self.assertRaises(ValueError):
                image.entries([tarfile.TarInfo(name) for name in names])


if __name__ == '__main__':
    unittest.main()
