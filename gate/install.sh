#!/bin/sh
# Install only the host-side adapters, never the Android image or Gate itself.
set -eu
cd "$(dirname "$0")"
base=/srv/redroid/ad12
[ "$(id -u)" = 0 ] && [ "$(uname -m)" = aarch64 ] || {
    echo '请在 ARM64 宿主以 root 执行' >&2
    exit 1
}
for path in "$base" "$base/runtime" "$base/gate-framebus" "$base/framebus"; do
    if [ -L "$path" ] || { [ -e "$path" ] && [ "$(stat -c %u "$path")" != 0 ]; }; then
        echo "不安全的目录 $path" >&2
        exit 1
    fi
done
test -d "$base/framebus"
test -c /dev/mpp_service
test -s framebus-mpp.c
/usr/bin/python3 -I -c 'import ctypes, socket; ctypes.CDLL("libswscale.so.6"); assert hasattr(socket, "recv_fds")'
work=$(mktemp -d)
trap 'rm -f "$work/framebus-mpp"; rmdir "$work"' EXIT
cc -O3 -Wall -I/usr/local/include/rockchip framebus-mpp.c -L/usr/local/lib -lrockchip_mpp -o "$work/framebus-mpp"
install -d -m 0700 "$base/runtime"
install -d -m 0711 "$base/gate-framebus"
install -m 0755 "$work/framebus-mpp" "$base/runtime/framebus-mpp"
install -m 0600 video.py bridge.py "$base/runtime/"
install -m 0644 ad12-framebus.service framebus-video.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable ad12-framebus.service framebus-video.service
systemctl restart ad12-framebus.service framebus-video.service
for n in 1 2 3 4 5; do
    if systemctl is-active --quiet ad12-framebus.service && systemctl is-active --quiet framebus-video.service &&
       [ -S "$base/gate-framebus/capture.sock" ] && [ -S "$base/gate-framebus/input.sock" ] &&
       [ -S "$base/gate-framebus/video.sock" ]; then
        echo 'Gate 本机套接字已准备就绪'
        exit 0
    fi
    sleep 1
done
echo '请检查两个服务的日志' >&2
exit 1
