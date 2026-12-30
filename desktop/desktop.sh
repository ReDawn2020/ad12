#!/system/bin/sh
set -eu
export PATH=/system/bin:/system/xbin:/vendor/bin
pkg=local.azl.ad12home
base=/data/adb/ad12-home
home() { dumpsys activity activities | grep -E 'topResumedActivity=|ResumedActivity:' | head -1 | grep -Fq " $pkg/.Home}"; }
check() {
    apk=$(pm path "$pkg" | sed -n 's/^package://p')
    case "$apk" in /data/app/*/base.apk) ;; *) return 1;; esac
    cmp -s "$apk" "$base/Ad12Home.apk"
}
clean() {
    check && home || return 1
    result=1
    pkgs=$(pm list packages -3 --user 0) || return 1
    ime=$(settings get secure default_input_method)
    for entry in $pkgs package:com.android.settings package:com.android.documentsui package:com.android.htmlviewer package:com.android.soundpicker package:com.android.providers.downloads.ui; do
        p=${entry#package:}
        case "$p" in ''|*[!A-Za-z0-9._]*|"$pkg"|"${ime%%/*}") continue;; esac
        home || return 1
        am force-stop --user 0 "$p" >/dev/null || result=2
    done
    home || return 1
    if ! CLASSPATH="$base/Ad12Home.apk" app_process /system/bin Recents clear | grep -q 'recents OK'; then result=2; fi
    am kill-all >/dev/null || result=2
    if pidof com.bilibili.azurlane >/dev/null || pidof com.bilibili.azurlane:pushservice >/dev/null; then result=2; fi
    log -t Ad12Home "clean result=$result"
    am broadcast --user 0 -n "$pkg/.Result" --ei result "$result" >/dev/null
}
check || exit 1
d=/data/data/$pkg/files
uid=$(stat -c %u /data/data/$pkg)
[ "$uid" -ge 10000 ] && [ "$uid" -lt 20000 ] || exit 1
if [ ! -d "$d" ]; then
    (umask 077; mkdir "$d" && chown "$uid:$uid" "$d")
fi
[ ! -L "$d" ] && [ "$(stat -c %u "$d")" = "$uid" ] || exit 1
if dumpsys window | grep mCurrentFocus | grep -q 'android/com.android.internal.app.SystemUserHomeActivity'; then
    am start --user 0 -a android.intent.action.MAIN -c android.intent.category.HOME -n "$pkg/.Home" >/dev/null || :
fi
setprop sys.ad12.home_ready 1
inotifyd - "$d" | while read -r event dir name; do
    [ "$event" = w ] && [ "$name" = azl-action ] || continue
    clean || log -t Ad12Home "clean not completed"
done
