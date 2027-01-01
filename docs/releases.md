# 安装 Android 13 发布镜像

从 [android13-v1](https://github.com/ReDawn2020/Redroid-framebus/releases/tag/android13-v1) 下载对应架构的根文件系统和 `SHA256SUMS`。预置桌面首次启动会自动安装。独立 APK 供构建和核验使用。两个归档都不含游戏、账号、ADB 公钥或已有实例的运行数据。

| 目标 | 归档 | 系统与图形 | 验证范围 |
| --- | --- | --- | --- |
| RK3588 ARM64 | [ad12-android13-r16b-arm64.tar.xz](https://github.com/ReDawn2020/Redroid-framebus/releases/download/android13-v1/ad12-android13-r16b-arm64.tar.xz) | Minimal R16b，原生 FrameBus 截图和输入，可接板端 MPP | RK3588 上全新数据目录启动、认证 ADB root、桌面设置和全部清除、重启、Gate 视频和 ALAS 取帧 |
| AMD64 实验版 | [ad12-android13-experimental-amd64.tar.xz](https://github.com/ReDawn2020/Redroid-framebus/releases/download/android13-v1/ad12-android13-experimental-amd64.tar.xz) | 官方 ReDroid 13 x86-64 底包，保留其系统应用，默认使用软件图形，无 FrameBus 和 MPP | 隔离 QEMU 启动、默认 HOME、ADB 挑战和守护进程身份。尚未验证 Docker 实机、授权登录、游戏或物理 GPU |

## 准备

仅在受信任的 Linux 宿主上运行。需要 Docker、Compose v2、可用的 Android Binder 支持、Python 3.11 以上和 XZ Utils。两个模板都需要特权容器。每个实例必须使用独立的新数据目录，任何获授权的 ADB 客户端都有 Android root 权限。AMD64 采用 2024 年 5 月的 userdebug 测试签名底包，建议只在隔离测试机上使用。

在调试电脑运行 `adb start-server`，将 `~/.android/adbkey.pub` 安全复制到宿主的 `$HOME/client.pub`。只复制公钥，私钥始终留在客户端。以下命令在仓库根目录执行，假设归档已下载到宿主的个人目录。导入脚本按内置 SHA-256 识别归档，检查宿主架构、已有目录、Docker 标签和初始化入口。

## RK3588

```sh
file="$HOME/ad12-android13-r16b-arm64.tar.xz"
python3 deploy/import_release.py "$file" --check-only
sudo python3 deploy/import_release.py "$file" --key "$HOME/client.pub"
sudo docker compose -f compose.clean.yaml config --quiet
sudo docker compose -f compose.clean.yaml up -d
sudo docker exec ad12 getprop sys.boot_completed
sudo docker exec ad12 getprop sys.ad12.home_ready
sudo docker exec ad12 getprop init.svc.framebus
```

等待最后三项分别为 `1`、`1` 和 `running`。本机 ADB 使用 `127.0.0.1:25555`。可在 CasaOS 使用 [compose.clean.yaml](../compose.clean.yaml)，保留禁止拉取、回环绑定和只读密钥挂载。此模板使用 `/srv/redroid/ad12`。若已有同名实例，请另行安排独立的名称、路径和端口，不要把旧数据目录交给新系统。需要共享静态资源时，请在首次启动前阅读[共享资源说明](shared-media.md)。

## AMD64 实验版

```sh
file="$HOME/ad12-android13-experimental-amd64.tar.xz"
python3 deploy/import_release.py "$file" --check-only
sudo python3 deploy/import_release.py "$file" --key "$HOME/client.pub"
sudo docker compose -f compose.amd64.yaml config --quiet
sudo docker compose -f compose.amd64.yaml up -d
sudo docker exec ad12-amd64 getprop sys.boot_completed
sudo docker exec ad12-amd64 getprop sys.ad12.home_ready
sudo docker exec ad12-amd64 cmd package resolve-activity --brief --user 0 -a android.intent.action.MAIN -c android.intent.category.HOME
```

默认使用独立目录 `/srv/redroid/ad12-amd64`，禁用容器网络和端口发布。首次启动可能需要数分钟。确认前两项为 `1`，最后一项为 `local.azl.ad12home/.Home`。请先验证本机授权和隔离策略，联网前注意特权容器与 ADB root 的风险。优先使用带 x86-64 库的应用。底包含 64 位 ARM 转译组件，未验证转译应用，缺少对应的 32 位 ARM 转译库。

验证使用断网 QEMU、3 个虚拟 CPU、3584 MiB 内存、Linux 5.15、640×360 软件图形和独立的 PID 与挂载命名空间。系统完成启动并安装默认桌面。无密钥的 ADB 连接收到 AUTH 挑战，adbd 的实际和有效 UID 为 0。未验证桌面视觉呈现和按钮交互。该底包缺少 R16b 的系统输入服务扩展，不能直接使用 RK3588 的 FrameBus 组件。

## 构建来源与复核

ARM64 从固定摘要的原始 Minimal R16b 根文件系统重打包。AMD64 使用 [ReDroid](https://github.com/remote-android/redroid-doc) 的 `redroid/redroid:13.0.0-latest`，固定 linux/amd64 清单 `sha256:524987f1fc489f6018e2c9d0dd622e5eccea13eb896417cb4bfb26bc3fea9afd`。脚本验证索引、清单、配置、压缩层、未压缩层以及核心系统 ELF 架构。两个构建均使用发布页的同一份签名桌面 APK。此仓库提供镜像定制脚本和桌面源码，不含完整 Android 平台源码。

在仓库根目录执行以下命令。原版 ARM64 归档和签名 APK 放在个人目录下。构建时建议至少预留 12 GiB 临时空间。不同 XZ Utils 版本可能产生不同的压缩结果，本地自建包若摘要不同请独立验证，发布版导入器只接受已公布的归档。

```sh
repo="$PWD"
mkdir -p "$HOME/ad12-build"
cd "$HOME/ad12-build"
python3 "$repo/deploy/clean_image.py" "$HOME/minimal-r16b.tar.xz" "$HOME/Ad12Home.apk" ad12-android13-r16b-arm64.tar.xz
python3 "$repo/deploy/fetch_amd64.py"
python3 "$repo/deploy/build_amd64.py" "$repo" "$HOME/Ad12Home.apk"
python3 "$repo/deploy/fetch_amd64.py" --offline
python3 "$repo/deploy/build_amd64.py" "$repo" "$HOME/Ad12Home.apk" --check-only
```
