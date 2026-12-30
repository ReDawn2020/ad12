# 可选的共享资源目录

默认部署直接使用独立的 `/data`。只有多实例需要共享同一版本的大型只读资源时，才考虑本页。以下操作在 Linux 宿主执行，适用于**准备完新目录、尚未首次启动**的实例。

## 目录结构

| 宿主目录 | 内容 |
| --- | --- |
| `/srv/redroid/shared/media` | 所有实例可见的只读下层，按 Android 的 `/data/media` 结构组织 |
| `/srv/redroid/ad12/media-upper` | ad12 专属写入层，包含新增、修改和删除标记 |
| `/srv/redroid/ad12/media-work` | OverlayFS 工作目录，与上层位于同一文件系统，首次挂载前为空 |
| `/srv/redroid/ad12/data/media` | 合并后的挂载点，容器中对应 `/data/media` |

只读下层可以从空目录开始，只放有权共享且确认无账号信息的静态资源。例如在 `0/Android/data/<包名>/files/` 下保留资源目录的相对路径、属主和权限。不要直接复制已有实例的整个媒体目录。不要共享用户存档、令牌、账号数据库、私有配置、`/data/data` 或 `/data/adb`。应用版本、资源格式和 UID 必须兼容。

## 首次启用

先核对内核支持 OverlayFS、`metacopy` 和 `redirect_dir`，目录所在文件系统支持扩展属性。以下命令会拒绝覆盖已有的上层、工作目录或挂载点。若已有共享下层，请先单独检查它的来源与权限。

```bash
sudo bash -eu <<'SETUP'
base=/srv/redroid/ad12
lower=/srv/redroid/shared/media
test -d "$base/data"
for path in "$base/media-upper" "$base/media-work" "$base/data/media"; do
    test ! -e "$path" && test ! -L "$path" || exit 1
done
if [ ! -e "$lower" ]; then
    install -d -o 1023 -g 1023 -m 0770 "$lower"
fi
test -d "$lower" && test ! -L "$lower"
install -d -o 1023 -g 1023 -m 0770 "$base/media-upper" "$base/data/media"
install -d -o 0 -g 0 -m 0700 "$base/media-work"
SETUP

unit=srv-redroid-ad12-data-media.mount
sudo install -m 0644 "optional/$unit" /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now "$unit"
sudo findmnt -M /srv/redroid/ad12/data/media -t overlay
```

确认 `findmnt` 显示正确的三个路径后再启动 Compose。启动顺序很重要，Docker 需要在绑定 `/data` 时看到已经挂载的媒体目录。模板把挂载排在 Docker 之前，仍需在每次手动启动实例前核对挂载状态。若挂载失败，先排查内核、路径和权限，避免数据写入被遮挡的目录。

## 更新与退出

共享层有使用者时不要改动内容。换版时停止所有关联容器并卸载对应挂载，准备独立的新下层，保留旧版本和每个实例的上层备份。旧上层的删除标记或元数据可能依赖旧下层，不能直接切换后继续写入。

要退出共享模式，先停止容器。如果要保留合并后的文件，应在卸载前将其完整备份到单独目录，保留数值 UID、GID、权限和扩展属性。然后执行以下命令，核对挂载已解除，再按需恢复到独立的空媒体目录。

```bash
sudo systemctl disable --now srv-redroid-ad12-data-media.mount
sudo findmnt -M /srv/redroid/ad12/data/media || true
```

上层和工作目录始终由单个实例独占。其他实例要使用独立的上层、工作目录、挂载点和按路径命名的 systemd 单元。
