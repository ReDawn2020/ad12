#!/usr/bin/env python3
"""从固定的 R16b 原包和已验证的桌面 APK 构建干净的 ARM64 根文件系统。"""
import argparse
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import subprocess
import tarfile
import tempfile

import prepare

APK_SHA256 = 'e42c68b0814e98f3f60be30c257d675b3ff46e1028f2ffd6b54548aa2e965d9b'
BASE = 'system/etc/ad12-home'
DESKTOP = Path(__file__).resolve().parents[1] / 'desktop' / 'desktop.sh'
BOOT = """#!/system/bin/sh
set -eu
export PATH=/system/bin:/system/xbin:/vendor/bin
base=/system/etc/ad12-home
pkg=local.azl.ad12home
apk=$base/Ad12Home.apk
setprop sys.ad12.home_ready 0
digest=$(sha256sum "$apk")
[ "${digest%% *}" = "@HASH@" ] || exit 1

# Include retained/uninstalled packages. Never replace, downgrade or remove an app.
known=$(pm list packages -u --user 0 "$pkg") || exit 1
if ! printf '%s\\n' "$known" | grep -Fxq "package:$pkg"; then
    pm install -R --user 0 -S @SIZE@ < "$apk" || exit 1
fi
installed=$(pm path --user 0 "$pkg" | sed -n 's/^package://p')
case "$installed" in /data/app/*/base.apk) ;; *) exit 1;; esac
cmp -s "$installed" "$apk" || exit 1
cmd package set-home-activity --user 0 "$pkg/.Home" || exit 1
exec /system/bin/sh "$base/desktop.sh"
"""


def payloads(props, init, apk):
    if hashlib.sha256(apk).hexdigest() != APK_SHA256:
        raise ValueError('桌面 APK 与已审核的签名版本不符')
    props, init = prepare.overrides(props, init)
    desktop = DESKTOP.read_text(encoding='utf-8')
    old = '/data/adb/ad12-home'
    if desktop.count('base=' + old) != 1 or init.count(old + '/desktop.sh') != 1:
        raise ValueError('未知的桌面服务配置')
    desktop = desktop.replace('base=' + old, 'base=/' + BASE)
    init = init.replace(old + '/desktop.sh', '/' + BASE + '/bootstrap.sh')
    boot = BOOT.replace('@HASH@', APK_SHA256).replace('@SIZE@', str(len(apk)))
    return {
        prepare.PROPS: props.encode(), prepare.INIT: init.encode(),
        BASE: None, BASE + '/Ad12Home.apk': apk,
        BASE + '/bootstrap.sh': boot.encode(), BASE + '/desktop.sh': desktop.encode(),
    }


def entries(archive):
    by_name = {}
    for item in archive:
        path = PurePosixPath(item.name)
        if (path.is_absolute() or '..' in path.parts or str(path) in by_name
                or (path.parts and path.parts[0] == 'data' and not (str(path) == 'data' and item.isdir()))
                or path.name in {'adb_keys', 'adbkey', 'adbkey.pub'}):
            raise ValueError(f'拒绝异常归档路径 {item.name}')
        by_name[str(path)] = item
    return by_name


def copy_exact(src, dst, size):
    while size:
        chunk = src.read(min(size, 4 << 20))
        if not chunk:
            raise ValueError('原始归档被截断')
        dst.write(chunk)
        size -= len(chunk)


def build_tar(stock, target, apk):
    with tarfile.open(stock, mode='r:') as archive:
        original = entries(archive)
        props, init = (archive.extractfile(original[k]).read().decode()
                       for k in (prepare.PROPS, prepare.INIT))
        files = payloads(props, init, apk)
        if set(files).intersection(original) != {prepare.PROPS, prepare.INIT}:
            raise ValueError('桌面目录与原始文件冲突')
        end = archive.offset
    # Preserve all other records verbatim, including binary PAX capabilities and links.
    with stock.open('rb') as src, target.open('xb') as dst:
        for key in sorted((prepare.PROPS, prepare.INIT), key=lambda k: original[k].offset):
            item = original[key]
            copy_exact(src, dst, item.offset - src.tell())
            data = files[key]
            previous_size = item.size
            item.size = len(data)
            dst.write(item.tobuf(tarfile.PAX_FORMAT))
            dst.write(data)
            dst.write(bytes(-len(data) % 512))
            src.seek(item.offset_data + (previous_size + 511) // 512 * 512)
        copy_exact(src, dst, end - src.tell())
        with tarfile.open(fileobj=dst, mode='w:', format=tarfile.PAX_FORMAT) as out:
            for key, data in files.items():
                if key in original:
                    continue
                entry = tarfile.TarInfo(key)
                entry.mtime = original[prepare.INIT].mtime
                entry.pax_headers = dict(original[prepare.PROPS].pax_headers)
                entry.mode = 0o644 if key.endswith('.apk') else 0o755
                if data is None:
                    entry.type = tarfile.DIRTYPE
                    out.addfile(entry)
                else:
                    entry.size = len(data)
                    out.addfile(entry, io.BytesIO(data))
    with tarfile.open(target, mode='r:') as out:
        result = entries(out)
        if set(result) != set(original).union(files):
            raise ValueError('文件清单有误')
        for key, item in original.items():
            # A rewritten size changes the tar header checksum, validated on read.
            expected, actual = item.get_info(), result[key].get_info()
            if key in files:
                expected.pop('chksum')
                actual.pop('chksum')
            if expected != actual or item.pax_headers != result[key].pax_headers:
                raise ValueError(f'元数据有误 {key}')
        for key, data in files.items():
            if data is not None and out.extractfile(result[key]).read() != data:
                raise ValueError(f'文件内容有误 {key}')


def digest(stream):
    return hashlib.file_digest(stream, 'sha256').hexdigest()


def build(stock, apk, output):
    if output.exists() or output.is_symlink():
        raise ValueError('拒绝覆盖已有输出文件')
    env = {k: v for k, v in os.environ.items() if k not in ('XZ_DEFAULTS', 'XZ_OPT')}
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        raw, edited, packed = (Path(tmp) / n for n in ('stock.tar', 'clean.tar', 'clean.tar.xz'))
        with stock.open('rb') as source, raw.open('xb') as dest:
            if digest(source) != prepare.SHA256:
                raise ValueError('原始镜像 SHA-256 不匹配')
            source.seek(0)
            subprocess.run(['xz', '-T4', '-dc'], stdin=source, stdout=dest, env=env, check=True)
        build_tar(raw, edited, apk.read_bytes())
        with edited.open('rb') as source, packed.open('xb') as dest:
            subprocess.run(['xz', '-T8', '-3', '--block-size=16MiB', '-c'],
                           stdin=source, stdout=dest, env=env, check=True)
        with packed.open('rb') as source:
            subprocess.run(['xz', '-T4', '-t'], stdin=source, env=env, check=True)
            source.seek(0)
            checksum = digest(source)
        os.link(packed, output)
        print(checksum, output.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stock', type=Path)
    parser.add_argument('apk', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    build(args.stock, args.apk, args.output)


if __name__ == '__main__':
    main()
