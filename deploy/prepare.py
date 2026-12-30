#!/usr/bin/env python3
"""Verify a stock Minimal R16b rootfs and prepare a fresh, authenticated instance."""
import argparse
import base64
import binascii
import hashlib
import os
import platform
import subprocess
import tarfile
from pathlib import Path

SHA256 = '1332bf04ad634a9f7276ff61e782ce1c326c56f233e8145a51179c8a3509d6d1'
TAG = 'local/ad12:minimal-r16b'
ROOT = Path('/srv/redroid/ad12')
PROPS = 'system/build.prop'
INIT = 'system/etc/init/hw/init.redroid.adb.rc'
HOME_SERVICE = """
on property:sys.boot_completed=1
    start ad12-home

service ad12-home /system/bin/sh /data/adb/ad12-home/desktop.sh
    class late_start
    disabled
    user root
    group root system shell readproc
    seclabel u:r:shell:s0
    restart_period 10
"""


def overrides(props, rc):
    lines = props.splitlines()
    for key, value in [('ro.secure', '1'), ('ro.adb.secure', '1'), ('ro.debuggable', '0'),
                       ('ro.build.version.incremental', 'redroid16b')]:
        values = {s.split('=', 1)[1] for s in lines if s.startswith(key + '=')}
        if values != {value}:
            raise ValueError(f'原始镜像属性不符，停止处理 {key}')
    lines = ['ro.debuggable=1' if s == 'ro.debuggable=0' else s for s in lines]
    start = 'on boot && property:ro.hardware=redroid\n    start adbd\n'
    if rc.count(start) != 1 or 'service ad12-home ' in rc:
        raise ValueError('不支持的 adbd 启动文件')
    rc = rc.replace(start, start.replace('    start adbd', '    setprop service.adb.root 1\n    start adbd'))
    return '\n'.join(lines) + '\n', rc + HOME_SERVICE


def read_archive(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
        if digest.hexdigest() != SHA256:
            raise ValueError('SHA-256 不匹配，拒绝导入')
        stream.seek(0)
        files = {}
        with tarfile.open(fileobj=stream, mode='r|xz') as archive:
            for item in archive:
                name = item.name[2:] if item.name.startswith('./') else item.name
                if name in (PROPS, INIT):
                    if not item.isfile() or item.size > 1024 * 1024:
                        raise ValueError(f'异常配置文件 {name}')
                    files[name] = archive.extractfile(item).read().decode('utf-8')
                if len(files) == 2:
                    return overrides(files[PROPS], files[INIT])
    raise ValueError('缺少 R16b 启动配置')


def public_keys(paths):
    keys = {}
    for path in paths:
        if path.suffix != '.pub':
            raise ValueError('仅允许 ADB 的 .pub 公钥文件')
        tokens = [s.split()[0] for s in path.read_bytes().splitlines() if s.strip()]
        if not tokens:
            raise ValueError('公钥文件为空')
        for token in tokens:
            try:
                if len(base64.b64decode(token, validate=True)) != 524:
                    raise ValueError('ADB 公钥长度不正确')
            except binascii.Error as exc:
                raise ValueError('需要原始 ADB 公钥') from exc
            keys[token] = None
    if not keys:
        raise ValueError('至少需要一个 ADB 公钥')
    return b'\n'.join(keys) + b'\n'


def import_image(path):
    # Reuse only an image previously imported with the same digest label.
    label = 'local.ad12.rootfs.sha256'
    entry = '["/init","androidboot.hardware=redroid"]'
    fmt = '{{.Architecture}} {{json .Config.Entrypoint}} {{index .Config.Labels "' + label + '"}}'
    existing = subprocess.check_output(['docker', 'image', 'ls', '-q', TAG], text=True).strip()
    if not existing:
        with subprocess.Popen(['xz', '-dc', '--', str(path)], stdout=subprocess.PIPE) as xz:
            try:
                subprocess.run(['docker', 'image', 'import', '--platform', 'linux/arm64',
                                '--change', 'ENTRYPOINT ' + entry, '--change', f'LABEL {label}={SHA256}',
                                '-', TAG], stdin=xz.stdout, check=True)
            finally:
                xz.stdout.close()
            if xz.wait() != 0:
                raise ValueError('解压失败，请检查本地镜像标签')
    actual = subprocess.check_output(['docker', 'image', 'inspect', '--format', fmt, TAG], text=True).strip()
    if actual != f'arm64 {entry} {SHA256}':
        raise ValueError(f'镜像标签 {TAG} 的架构、入口或来源不匹配，未覆盖已有镜像')


def write_instance(props, init, keys):
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=False)
    data = ROOT / 'data'
    data.mkdir()
    os.chown(data, 1000, 1000)
    data.chmod(0o771)
    (ROOT / 'framebus').mkdir(mode=0o700)
    for name, content, mode in [('build.prop', props.encode(), 0o600),
                                ('init.redroid.adb.rc', init.encode(), 0o644), ('adb_keys', keys, 0o644)]:
        path = ROOT / name
        with path.open('xb') as out:
            out.write(content)
        path.chmod(mode)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--key', type=Path, action='append', default=[], help='ADB 公钥，可重复指定')
    parser.add_argument('--check-only', action='store_true', help='只校验文件，不创建目录或导入镜像')
    args = parser.parse_args()
    props, init = read_archive(args.archive)
    keys = public_keys(args.key) if args.key else None
    print('Minimal R16b SHA-256 与启动配置校验通过')
    if args.check_only:
        return
    if not keys:
        parser.error('需要 --key client.pub')
    if platform.system() != 'Linux' or platform.machine() not in ('aarch64', 'arm64') or os.geteuid() != 0:
        parser.error('请在 ARM64 Linux 宿主以 root 身份运行')
    if ROOT.exists() or ROOT.is_symlink():
        parser.error(f'{ROOT} 已存在，拒绝覆盖')
    import_image(args.archive.resolve())
    write_instance(props, init, keys)
    print(f'已准备 {ROOT}，请检查 compose.yaml 后启动')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        raise SystemExit(str(exc))
