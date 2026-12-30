#!/usr/bin/env python3
"""Build and inspect an experimental Android 13 x86-64 rootfs without running it."""
import argparse
import gzip
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import tempfile

LAYER = '934d98bf3e54ccb925e51e140828c3a1b0f2cf584a114ebce358877b42507829'
DIFF = 'ec5b33f9a2b3dfea943671d472c5a558e79fce43e52d810a0774dec28884cef2'
APK = 'e42c68b0814e98f3f60be30c257d675b3ff46e1028f2ffd6b54548aa2e965d9b'
EXT = 'system/system_ext/etc/build.prop'
BASE = 'system/etc/ad12-home'
RC = 'system/etc/init/ad12-home.rc'
OUTPUT = 'ad12-android13-experimental-amd64.tar.xz'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def inspect(t, built):
    entries = {}
    for m in t:
        p = PurePosixPath(m.name)
        require(not p.is_absolute() and '..' not in p.parts and str(p) not in entries, m.name)
        require(not m.name.startswith('data/') and p.name not in ('adb_keys', 'adbkey', 'adbkey.pub'), m.name)
        require(not p.name.startswith('.wh.'), m.name)
        entries[str(p)] = m
    require(len(entries) == (5139 if built else 5134), 'unexpected entry count')
    require(entries['data'].isdir() and entries['init'].linkname == '/system/bin/init', 'layout')
    for path in ('system/bin/init', 'system/bin/app_process64', 'system/bin/sh',
                 'system/apex/com.android.adbd/bin/adbd', 'system/lib64/libndk_translation.so',
                 'system/bin/arm64/linker64'):
        elf = t.extractfile(path).read(20)
        machine = 183 if path.endswith('/arm64/linker64') else 62
        require(elf[:6] == b'\x7fELF\x02\x01' and int.from_bytes(elf[18:20], 'little') == machine, path)
    require(entries['system/lib64/libnb.so'].linkname == 'libndk_translation.so', 'native bridge')
    require('system/lib/libndk_translation.so' not in entries, 'ARM32 assumption changed')
    props = t.extractfile('system/build.prop').read().splitlines()
    vendor = t.extractfile('vendor/build.prop').read().splitlines()
    for s in (b'ro.build.version.release=13', b'ro.build.version.sdk=33', b'ro.secure=1', b'ro.debuggable=1'):
        require(s in props, s)
    for s in (b'ro.dalvik.vm.native.bridge=libnb.so', b'ro.dalvik.vm.isa.arm64=x86_64'):
        require(s in vendor, s)
    controls = [(m.name, s) for m in entries.values() if m.isfile() and m.name.endswith('.prop')
                for s in t.extractfile(m).read().splitlines() if s.startswith(b'ro.adb.secure=')]
    require(controls == [(EXT, b'ro.adb.secure=1' if built else b'ro.adb.secure=0')], controls)
    require(b'/adb_keys' in t.extractfile('system/lib64/libadbd_auth.so').read(), 'key path')
    require(b'service.adb.root' in t.extractfile('system/apex/com.android.adbd/bin/adbd').read(), 'root support')
    for tool in ('cmd', 'pm', 'sha256sum', 'stat', 'inotifyd', 'cmp', 'am', 'app_process'):
        require('system/bin/' + tool in entries, tool)
    if built:
        require(hashlib.sha256(t.extractfile(BASE + '/Ad12Home.apk').read()).hexdigest() == APK, 'APK')
        require(b'setprop service.adb.root 1' in t.extractfile(RC).read(), 'adbd init')
        require(b'pm install -R --user 0' in t.extractfile(BASE + '/bootstrap.sh').read(), 'non-replacement')
        require(b'base=/system/etc/ad12-home' in t.extractfile(BASE + '/desktop.sh').read(), 'immutable base')
    return entries


def files(repo, apk):
    sys.path.insert(0, str(repo.resolve() / 'deploy'))
    import clean_image
    import prepare
    require(sha(apk) == APK, 'unverified desktop APK')
    desktop = (repo / 'desktop/desktop.sh').read_text(encoding='utf-8')
    desktop = desktop.replace('base=/data/adb/ad12-home', 'base=/' + BASE)
    bootstrap = clean_image.BOOT.replace('@HASH@', APK).replace('@SIZE@', str(apk.stat().st_size))
    # The official build already has Launcher3. Bring Home to the front on first install only.
    bootstrap = bootstrap.replace('known=$(pm', 'fresh=0\nknown=$(pm').replace(
        ' < "$apk" || exit 1\nfi', ' < "$apk" || exit 1\n    fresh=1\nfi').replace(
        'exec /system/bin/sh', 'if [ "$fresh" = 1 ]; then\n'
        '    am start --user 0 -a android.intent.action.MAIN -c android.intent.category.HOME '
        '-n "$pkg/.Home" >/dev/null || :\nfi\nexec /system/bin/sh')
    service = prepare.HOME_SERVICE.replace('/data/adb/ad12-home/desktop.sh', '/' + BASE + '/bootstrap.sh')
    require('/data/adb/' not in desktop + bootstrap + service and 'fresh=1' in bootstrap, 'unexpected template')
    rc = 'on early-init\n    setprop service.adb.root 1\n' + service
    return {RC: rc.encode(), BASE: None, BASE + '/Ad12Home.apk': apk.read_bytes(),
            BASE + '/bootstrap.sh': bootstrap.encode(), BASE + '/desktop.sh': desktop.encode()}


def build(raw, target, extra):
    require(sha(raw) == DIFF, 'wrong base diff ID')
    with tarfile.open(raw, 'r:') as t:
        original = inspect(t, False)
        prop = original[EXT]
        data = t.extractfile(prop).read().replace(b'ro.adb.secure=0\n', b'ro.adb.secure=1\n')
        require(len(data) == prop.size, 'property size')
        end = t.offset
    with raw.open('rb') as src, target.open('xb') as dst:
        for stop in (prop.offset_data, end):
            while src.tell() < stop:
                buf = src.read(min(stop - src.tell(), 4 << 20))
                require(buf, 'truncated archive')
                dst.write(buf)
            if stop == prop.offset_data:
                src.seek(prop.size, 1)
                dst.write(data)
        with tarfile.open(fileobj=dst, mode='w:') as out:
            for name, body in extra.items():
                item = tarfile.TarInfo(name)
                item.mtime = prop.mtime
                item.mode = 0o755 if body is None or name.endswith('.sh') else 0o644
                if body is None:
                    item.type = tarfile.DIRTYPE
                    out.addfile(item)
                else:
                    item.size = len(body)
                    out.addfile(item, io.BytesIO(body))
    with tarfile.open(target, 'r:') as out:
        result = inspect(out, True)
        for name, item in original.items():
            require(item.get_info() == result[name].get_info() and
                    item.pax_headers == result[name].pax_headers, name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo', type=Path)
    parser.add_argument('apk', type=Path)
    parser.add_argument('--base', type=Path, default=Path('rootfs.tar.gz'))
    parser.add_argument('--output', type=Path, default=Path(OUTPUT))
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    extra = files(args.repo, args.apk)
    env = {k: v for k, v in os.environ.items() if k not in ('XZ_DEFAULTS', 'XZ_OPT')}
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        raw, target, packed, checked = [Path(tmp) / n for n in ('base.tar','edited.tar','image.xz','check.tar')]
        require(sha(args.base) == LAYER, 'wrong base layer')
        with gzip.open(args.base) as src, raw.open('xb') as dst:
            shutil.copyfileobj(src, dst, 4 << 20)
        build(raw, target, extra)
        if args.check_only:
            packed = args.output
        else:
            require(not args.output.exists(), 'output already exists')
            with target.open('rb') as src, packed.open('xb') as dst:
                subprocess.run(['xz', '-T8', '-1', '--block-size=16MiB', '-c'], stdin=src,
                               stdout=dst, env=env, check=True)
        with packed.open('rb') as src, checked.open('xb') as dst:
            subprocess.run(['xz', '-T4', '-dc'], stdin=src, stdout=dst, env=env, check=True)
        require(sha(target) == sha(checked), 'output differs from verified reconstruction')
        if not args.check_only:
            os.link(packed, args.output)
        print(sha(args.output), args.output, args.output.stat().st_size)


if __name__ == '__main__':
    main()
