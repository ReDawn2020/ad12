"""Validate the release importer without requiring Docker."""
import hashlib
import io
import unittest
from unittest.mock import patch
from pathlib import Path
import import_release as r


class ReleaseTests(unittest.TestCase):
    def test_reject_wrong_archive(self):
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            r.identify(io.BytesIO(b'bad archive'))

    def test_platform_guard_and_entrypoint(self):
        for image in (r.ARM, r.X86):
            data = io.BytesIO(b'verified')
            with patch.dict(r.IMAGES, {hashlib.sha256(data.getvalue()).hexdigest(): image}):
                self.assertEqual(r.identify(data), image)
                self.assertEqual(data.tell(), 0)
            self.assertIn('/init', image.entry)
            self.assertEqual('qemu=1' in image.entry, image.arch == 'amd64')
            self.assertIn(image.tag, Path(r.__file__).resolve().parents[1].joinpath(image.compose).read_text(encoding='utf-8'))
        self.assertNotEqual(r.ARM.root, r.X86.root)
        with self.assertRaises(ValueError):
            r.check_host(r.ARM, 'Linux', 'x86_64', 0)
        with self.assertRaises(ValueError):
            r.check_host(r.X86, 'Linux', 'aarch64', 0)
        with self.assertRaises(ValueError):
            r.check_host(r.ARM, 'Linux', 'aarch64', 1000)

    def test_existing_tag_must_match(self):
        with patch.object(r.subprocess, 'check_output', side_effect=['image', 'incorrect']), \
                patch.object(r.subprocess, 'Popen') as xz, self.assertRaises(ValueError):
            r.import_image(r.ARM, None)
        xz.assert_not_called()

    def test_compose_isolation(self):
        for image in (r.ARM, r.X86):
            text = Path(r.__file__).resolve().parents[1].joinpath(image.compose).read_text(encoding='utf-8')
            self.assertIn(image.root.as_posix() + '/adb_keys', text)
            self.assertNotIn('build.prop', text)
            self.assertNotIn('init.redroid.adb.rc', text)
            self.assertIn('linux/' + image.arch, text)
            if image.arch == 'amd64':
                self.assertNotIn('ports:', text)
                self.assertIn('network_mode: none', text)
                self.assertNotIn('redroid_framebus', text)
            else:
                self.assertIn('127.0.0.1:25555:5555', text)
                self.assertIn('redroid_framebus=both', text)
