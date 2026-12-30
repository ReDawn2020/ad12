#!/usr/bin/env python3
"""Fetch the official redroid/redroid Android 13 amd64 base by immutable digest."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile
import urllib.request as urllib

REG = 'https://registry-1.docker.io/v2/redroid/redroid/'
TOKEN = 'https://auth.docker.io/token?service=registry.docker.io&scope=repository:redroid/redroid:pull'
INDEX = 'sha256:41e5f0c1ff27a4a474c474e5595168cedf6c40fc5dd102c5617f48c80f511e9e'
MANIFEST = 'sha256:524987f1fc489f6018e2c9d0dd622e5eccea13eb896417cb4bfb26bc3fea9afd'
CONFIG = 'sha256:439b3b1f65db3b66d699e1ffeb8d257012c1722c213dcb4f90db77173cf0b7a4'
LAYER = 'sha256:934d98bf3e54ccb925e51e140828c3a1b0f2cf584a114ebce358877b42507829'
DIFF = 'sha256:ec5b33f9a2b3dfea943671d472c5a558e79fce43e52d810a0774dec28884cef2'
TYPES = 'application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json'


class SecureRedirect(urllib.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith('https://'):
            raise ValueError('HTTPS required')
        target = super().redirect_request(req, fp, code, msg, headers, newurl)
        target.remove_header('Authorization')
        return target


def verify(path, digest, size):
    if path.stat().st_size != size:
        raise ValueError(f'unexpected size for {path}')
    with path.open('rb') as f:
        if 'sha256:' + hashlib.file_digest(f, 'sha256').hexdigest() != digest:
            raise ValueError(f'wrong digest for {path}')


def fetch(name, kind, digest, size, offline):
    path = Path(name)
    if not offline and not path.exists():
        opener = urllib.build_opener(SecureRedirect)
        with opener.open(TOKEN, timeout=30) as r:
            token = json.load(r)['token']
        req = urllib.Request(REG + kind + '/' + digest,
                             headers={'Authorization': 'Bearer ' + token, 'Accept': TYPES})
        with tempfile.TemporaryDirectory(dir='.') as tmp:
            part = Path(tmp) / name
            with opener.open(req, timeout=90) as response, part.open('xb') as out:
                while chunk := response.read(1 << 20):
                    out.write(chunk)
                    if out.tell() > size:
                        raise ValueError('oversized registry object')
            verify(part, digest, size)
            os.link(part, path)
    verify(path, digest, size)
    print(path, digest)
    if name.endswith('.json'):
        return json.loads(path.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--offline', action='store_true')
    offline = parser.parse_args().offline
    index = fetch('index.json', 'manifests', INDEX, 491, offline)
    selected, = [m for m in index['manifests'] if m['platform'] == {'architecture':'amd64','os':'linux'}]
    if selected['digest'] != MANIFEST:
        raise ValueError('unexpected amd64 manifest')
    manifest = fetch('amd64.json', 'manifests', MANIFEST, selected['size'], offline)
    layer, = manifest['layers']
    if manifest['config']['digest'] != CONFIG or layer['digest'] != LAYER:
        raise ValueError('unexpected config or layer')
    cfg = fetch('base.json', 'blobs', CONFIG, manifest['config']['size'], offline)
    if (cfg['architecture'] != 'amd64' or cfg['os'] != 'linux' or cfg['rootfs']['diff_ids'] != [DIFF]
            or cfg['config']['Entrypoint'] != ['/init', 'qemu=1', 'androidboot.hardware=redroid']):
        raise ValueError('unexpected config')
    fetch('rootfs.tar.gz', 'blobs', LAYER, layer['size'], offline)


if __name__ == '__main__':
    main()
