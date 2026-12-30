#!/usr/bin/env python3
"""Build with Android SDK tools, then install only on the explicitly selected ad12."""
import argparse
import os
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SOURCE = PROJECT / 'desktop'
OUTPUT = PROJECT / 'build' / 'Ad12Home.apk'
COMPONENT = 'local.azl.ad12home/.Home'
REMOTE = '/data/adb/ad12-home'


def output(cmd):
    return subprocess.check_output(cmd, text=True, encoding='utf-8', errors='replace').strip()


def run(*cmd):
    subprocess.run(cmd, check=True)


def sdk_tools():
    sdk = os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT')
    if not sdk:
        raise ValueError('请先配置 ANDROID_HOME')
    lib = Path(sdk) / 'platforms/android-36/android.jar'
    tools = Path(sdk) / 'build-tools/36.0.0'
    suffix = '.bat' if os.name == 'nt' else ''
    exe = '.exe' if os.name == 'nt' else ''
    paths = [lib, tools / ('d8' + suffix), tools / ('aapt2' + exe),
             tools / ('zipalign' + exe), tools / ('apksigner' + suffix)]
    for path in paths:
        if not path.is_file():
            raise ValueError(f'缺少 SDK 组件 {path}')
    return paths


def build(keystore, alias, unsigned):
    lib, d8, aapt, align, signer = sdk_tools()
    if not unsigned and (not keystore or not alias or not keystore.is_file()):
        raise ValueError('签名构建需要 --keystore 与 --alias')
    if keystore and PROJECT in keystore.resolve().parents:
        raise ValueError('签名密钥必须保存在项目目录之外')
    with tempfile.TemporaryDirectory(prefix='ad12-build-') as folder:
        tmp = Path(folder)
        classes, dex = tmp / 'classes', tmp / 'dex'
        classes.mkdir()
        dex.mkdir()
        jar, apk = tmp / 'classes.jar', tmp / 'unsigned.apk'
        aligned, signed = tmp / 'aligned.apk', tmp / 'signed.apk'
        run('javac', '-encoding', 'UTF-8', '--release', '8', '-classpath', lib, '-d', classes,
            SOURCE / 'Home.java', SOURCE / 'Result.java', SOURCE / 'Recents.java')
        run('jar', 'cf', jar, '-C', classes, '.')
        run(d8, '--min-api', '31', '--lib', lib, '--output', dex, jar)
        run(aapt, 'link', '-o', apk, '-I', lib, '--manifest', SOURCE / 'AndroidManifest.xml')
        with zipfile.ZipFile(apk, 'a') as package:
            package.write(dex / 'classes.dex', 'classes.dex')
        run(align, '-f', '4', apk, aligned)
        run(align, '-c', '4', aligned)
        target = OUTPUT
        if unsigned:
            target = OUTPUT.with_name('Ad12Home-unsigned.apk')
        else:
            run(signer, 'sign', '--ks', keystore, '--ks-key-alias', alias, '--out', signed, aligned)
            run(signer, 'verify', signed)
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(aligned if unsigned else signed, target)
        print(target)


def verify_device(adb, serial):
    prefix = [adb, '-s', serial, 'shell']
    for key, expected in [('ro.build.version.incremental', 'redroid16b'), ('ro.adb.secure', '1'),
                          ('sys.boot_completed', '1')]:
        if output(prefix + ['getprop', key]) != expected:
            raise ValueError(f'目标设备 {key} 不符，已停止')
    if output(prefix + ['id', '-u']) != '0':
        raise ValueError('ADB 未取得 root 权限，已停止')


def install(serial):
    if not OUTPUT.is_file():
        raise ValueError('需要先完成桌面签名构建')
    adb = shutil.which('adb')
    if not adb:
        raise ValueError('请将 Android Platform-Tools 加入 PATH')
    verify_device(adb, serial)
    prefix = [adb, '-s', serial]
    run(*prefix, 'install', '-r', OUTPUT)
    # Never place a writable copy of this root service in shared storage.
    run(*prefix, 'shell', f'test ! -L {REMOTE} && mkdir -p {REMOTE} && '
        f'chown 0:0 {REMOTE} && chmod 700 {REMOTE} && stop ad12-home')
    with tempfile.TemporaryDirectory(prefix='ad12-install-') as folder:
        script = Path(folder) / 'desktop.sh'
        script.write_bytes((SOURCE / 'desktop.sh').read_bytes().replace(b'\r\n', b'\n'))
        for file, mode in [(OUTPUT, '600'), (script, '700')]:
            dest = f'{REMOTE}/{file.name}'
            run(*prefix, 'push', file, dest + '.new')
            run(*prefix, 'shell', f'chown 0:0 {dest}.new && chmod {mode} {dest}.new && mv -f {dest}.new {dest}')
    run(*prefix, 'shell', f'cmd package set-home-activity --user 0 {COMPONENT} && '
        f'am start --user 0 -a android.intent.action.MAIN -c android.intent.category.HOME -n {COMPONENT} && '
        'setprop sys.ad12.home_ready 0 && start ad12-home')
    run(*prefix, 'shell', 'for n in 1 2 3 4 5 6 7 8 9 10; do '
        'if [ "$(getprop sys.ad12.home_ready)" = 1 ] && [ "$(getprop init.svc.ad12-home)" = running ]; '
        'then exit 0; fi; sleep 1; done; exit 1')
    print('桌面已启动，清理服务已就绪')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    compile_cmd = commands.add_parser('build')
    compile_cmd.add_argument('--unsigned', action='store_true', help='仅检查构建，不签名')
    compile_cmd.add_argument('--keystore', type=Path)
    compile_cmd.add_argument('--alias')
    commands.add_parser('install').add_argument('--serial', required=True)
    args = parser.parse_args()
    if args.command == 'build':
        build(args.keystore, args.alias, args.unsigned)
    else:
        install(args.serial)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc))
