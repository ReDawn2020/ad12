#!/usr/bin/env python3
"""校验发布归档并准备全新实例。已存在的实例和未验证的镜像标签不会被覆盖。"""
import argparse
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import platform
import subprocess

from prepare import public_keys


@dataclass(frozen=True)
class Image:
    arch: str
    tag: str
    entry: str
    root: Path
    compose: str
    sha256: str


ARM = Image('arm64', 'local/ad12:clean-r16b', '["/init","androidboot.hardware=redroid"]',
            Path('/srv/redroid/ad12'), 'compose.clean.yaml',
            '52f7d36b65ddf018bc9e42d98ab695cbcbf77ee664ea0f634f3dff546f2d154a')
X86 = Image('amd64', 'local/ad12:experimental-amd64', '["/init","qemu=1","androidboot.hardware=redroid"]',
            Path('/srv/redroid/ad12-amd64'), 'compose.amd64.yaml',
            '43134d83cb73038fdc87b4961454745bbc672fb813016f1b8d8119e3bd57e4c3')
IMAGES = {i.sha256: i for i in (ARM, X86)}


def identify(stream):
    image = IMAGES.get(hashlib.file_digest(stream, 'sha256').hexdigest())
    if image is None:
        raise ValueError('SHA-256 不匹配，请确认文件来自对应版本的发布页')
    stream.seek(0)
    return image


def check_host(image, system, machine, uid):
    hosts = {'amd64': ('amd64', 'x86_64'), 'arm64': ('arm64', 'aarch64')}
    if system != 'Linux' or uid != 0 or machine.lower() not in hosts[image.arch]:
        raise ValueError(f'请在 {image.arch} Linux 宿主上以 root 身份导入')


def import_image(image, stream):
    label = 'local.ad12.rootfs.sha256'
    fmt = '{{.Architecture}} {{json .Config.Entrypoint}} {{index .Config.Labels "' + label + '"}}'
    if not subprocess.check_output(['docker', 'image', 'ls', '-q', image.tag], text=True).strip():
        env = {k: v for k, v in os.environ.items() if k not in ('XZ_OPT', 'XZ_DEFAULTS')}
        with subprocess.Popen(['xz', '-dc'], stdin=stream, stdout=subprocess.PIPE, env=env) as xz:
            try:
                result = subprocess.check_output([
                    'docker', 'image', 'import', '--platform', 'linux/' + image.arch,
                    '--change', 'ENTRYPOINT ' + image.entry, '--change', f'LABEL {label}={image.sha256}', '-',
                ], stdin=xz.stdout, text=True).strip()
            finally:
                xz.stdout.close()
            if xz.wait():
                raise ValueError('解压失败，未设置镜像标签')
        subprocess.run(['docker', 'image', 'tag', result, image.tag], check=True)
    actual = subprocess.check_output(['docker', 'image', 'inspect', '--format', fmt, image.tag], text=True).strip()
    if actual != f'{image.arch} {image.entry} {image.sha256}':
        raise ValueError(f'{image.tag} 架构、入口或来源不符，未覆盖已有镜像')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--check-only', action='store_true', help='只校验，不创建目录或导入镜像')
    parser.add_argument('--key', type=Path, action='append', help='ADB 的 .pub 公钥，可重复指定')
    args = parser.parse_args()
    with args.archive.open('rb') as stream:
        image = identify(stream)
        print(f'{image.arch} SHA-256 校验通过')
        keys = public_keys(args.key) if args.key else None
        if args.check_only:
            return
        if not keys:
            parser.error('需要 --key client.pub')
        check_host(image, platform.system(), platform.machine(), getattr(os, 'geteuid', lambda: -1)())
        root = image.root
        if root.exists() or root.is_symlink() or root.resolve() != root:
            raise ValueError(f'{root} 已存在或含符号链接，拒绝覆盖')
        import_image(image, stream)
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    data = root / 'data'
    data.mkdir()
    os.chown(data, 1000, 1000)
    data.chmod(0o771)
    if image.arch == 'arm64':
        (root / 'framebus').mkdir(mode=0o700)
    with (root / 'adb_keys').open('xb') as file:
        file.write(keys)
        os.fchmod(file.fileno(), 0o644)
    print(f'已准备 {root}，请检查 {image.compose} 后启动')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
