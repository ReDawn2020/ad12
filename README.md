# Redroid-framebus

**FrameBus 源码说明：** 目前尚未确认 Minimal R16b 原版 FrameBus 服务端的源码仓库。原包提供的 `framebus.py` 和 `frameinput.py` 是客户端示例，镜像中的 `framebus-service.jar` 是已编译的截图服务。

适用于 RK3588 和 x86-64 的 Android 13 容器镜像，提供认证 ADB root 和三按钮桌面。桌面可打开碧蓝航线、打开设置和全部清除。

**[下载发布镜像](https://github.com/ReDawn2020/Redroid-framebus/releases/tag/android13-v1) · [安装与验证](docs/releases.md)**

- RK3588 ARM64 版基于 Minimal R16b，支持原生 FrameBus、1280×720、240 dpi、30 fps。
- AMD64 实验版基于官方 ReDroid 13，使用独立的离线启动模板，暂不包含 FrameBus 和 MPP。

![Redroid-framebus 桌面](docs/desktop.png)

镜像不含游戏、账号、授权公钥和运行数据。首次启动使用独立的空数据目录。使用发布镜像请按上方安装说明操作。下文保留从原始 ARM64 归档启动并另行安装桌面的方法。

[接入 Gate 与 ALAS](docs/framebus.md) · [共享游戏资源](docs/shared-media.md) · [CasaOS 图标](docs/ad12.svg)

## 使用前确认

- 需要 ARM64 Linux、可供 ReDroid 使用的 BinderFS、适配的 Mali 驱动及运行目标应用所需的 32 位 ARM 兼容支持。先运行发行包提供的宿主检查。宿主还需 Docker Engine、Compose v2、Python 3.9 或更新版本和 `xz`。
- 这是特权容器。脚本会保留 `ro.secure=1` 和 `ro.adb.secure=1`，并通过只读挂载启用 `ro.debuggable=1` 与 `service.adb.root=1`。**所有获授权的 ADB 客户端均可取得 Android root 权限。** 只应部署在受信任的宿主和隔离网络内。
- 默认名称为 `ad12`，数据目录为 `/srv/redroid/ad12`，镜像标签为 `local/ad12:minimal-r16b`。首次使用前确认没有同名容器、旧实例目录或端口冲突。使用空的私有数据目录，不要跨系统签名直接复用旧 `/data`。
- 以下命令均从仓库根目录执行。运行前请检查脚本及挂载列表，保留原始归档的可信副本。

## 1. 准备授权与镜像

在调试电脑上安装 Android Platform-Tools，执行 `adb start-server`。将该用户的 `~/.android/adbkey.pub` 公钥安全复制到 Linux 宿主的仓库外，例如 `~/client.pub`。**私钥 adbkey 始终留在调试电脑上。** 每台被授权的电脑使用独立公钥。

在宿主上校验并初始化。准备命令支持重复传入 `--key`。

```bash
python3 deploy/prepare.py "$HOME/minimal-r16b.tar.xz" --check-only
sudo python3 deploy/prepare.py "$HOME/minimal-r16b.tar.xz" --key "$HOME/client.pub"
```

归档的 SHA-256 必须为 `1332bf04ad634a9f7276ff61e782ce1c326c56f233e8145a51179c8a3509d6d1`。脚本只读取生成覆盖文件所需的两个系统文件，通过 `docker image import` 导入根文件系统，设置 ARM64 架构和 Android 初始化入口。它会检查同名镜像的来源标签与入口，拒绝覆盖现有实例目录。若校验失败，请检查归档版本和来源。

生成的 `adb_keys`、`build.prop` 和 `init.redroid.adb.rc` 均只读挂载。公钥文件仅保留公钥主体。更换授权时应停机后修改宿主文件，并检查 Android 用户级授权列表 `/data/misc/adb/adb_keys`，再重新创建对应容器以重新绑定文件。不要通过关闭认证排障。

**可选步骤**　多实例共享静态资源时，请在首次启动前阅读[共享资源说明](docs/shared-media.md)。默认不启用共享，每个实例独占 `/data` 和 `/framebus`。

## 2. 启动 Android

Docker Compose 与 CasaOS 二选一，避免同时管理同名容器。

- Docker Compose 使用以下命令。
- CasaOS 在自定义安装中导入 [compose.yaml](compose.yaml)。提交前确认本地镜像、禁止拉取、仅回环发布端口、只读覆盖文件和特权模式都得到保留。若管理界面丢弃这些字段，请使用 Compose 命令。

```bash
sudo docker compose -f compose.yaml config --quiet
sudo docker compose -f compose.yaml up -d
sudo docker exec ad12 getprop sys.boot_completed
sudo docker exec ad12 pm path android
sudo docker exec ad12 getprop init.svc.framebus
```

首次启动需要等待 Android 初始化完成。后三项应分别返回 `1`、以 `package:` 开头的路径和 `running`。首次安装桌面之前可能没有可见应用窗口。默认不自动重启容器，下次开机需手动启动。内存与交换空间的合计上限为 4 GiB。DNS 默认使用 `223.5.5.5`，可在 Compose 环境设置 `AD12_DNS` 选择其他 IPv4 解析器。

使用 CasaOS 时，如果静态资源目录是 `/var/lib/casaos/www/img`，可运行 `sudo install -m 0644 docs/ad12.svg /var/lib/casaos/www/img/ad12.svg` 为卡片安装图标。若路径不同，请将图标放到对应目录并修改模板。

## 3. 核验 ADB

默认仅发布到宿主回环地址。远程调试时，在调试电脑的独立终端建立 SSH 隧道，并替换登录目标。

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:25555:127.0.0.1:25555 user@HOST
```

在另一终端执行以下命令。直接在 Linux 宿主使用 ADB 时也需要为该 ADB 客户端登记公钥。

```bash
adb connect 127.0.0.1:25555
adb -s 127.0.0.1:25555 shell getprop ro.adb.secure
adb -s 127.0.0.1:25555 shell id -u
adb -s 127.0.0.1:25555 shell getprop ro.build.version.incremental
```

预期依次为 `1`、`0` 和 `redroid16b`。原始 R16b 默认没有 root 功能，本部署由启动覆盖文件启用。若设备显示 `unauthorized`，请检查当前 ADB 服务使用的公钥、挂载来源和 Android 启动状态。不要将 5555 端口暴露到公网。与容器同一网络的其他进程仍可能访问容器内部端口。

## 4. 构建并安装桌面

调试电脑需要 Python 3.9 或更新版本、JDK 17、Android SDK Platform 36、Build-Tools 36.0.0 和 Platform-Tools。设置 `JAVA_HOME`、`ANDROID_HOME`，将 JDK 的 `bin` 和 SDK 的 `platform-tools` 加入 PATH。若已安装 SDK 命令行工具，可运行下列命令。

```bash
sdkmanager "platforms;android-36" "build-tools;36.0.0" "platform-tools"
python3 deploy/launcher.py build --unsigned
```

未签名构建只用于检查编译环境。首次签名可在仓库外生成专用密钥，按提示设置密码，安全备份并在升级时复用。已有密钥时跳过生成步骤。Windows 可将 `python3` 换为 `py -3`。

```bash
keytool -genkeypair -keystore "$HOME/ad12-home.p12" -storetype PKCS12 -alias home -keyalg RSA -keysize 3072 -validity 10000
python3 deploy/launcher.py build --keystore "$HOME/ad12-home.p12" --alias home
python3 deploy/launcher.py install --serial 127.0.0.1:25555
```

签名结果写入 `build/Ad12Home.apk`，通过签名验证后才用于安装。安装脚本先检查目标版本、认证、启动状态和 root 权限，然后安装桌面、写入受保护的服务文件、设置默认 HOME 并启动服务。首次改为该桌面前请记录原 HOME 组件。遇到签名不匹配时应使用原签名密钥，不要直接卸载已有应用。

```bash
adb -s 127.0.0.1:25555 shell cmd package resolve-activity --brief -a android.intent.action.MAIN -c android.intent.category.HOME
adb -s 127.0.0.1:25555 shell getprop init.svc.ad12-home
adb -s 127.0.0.1:25555 shell getprop sys.ad12.home_ready
```

应看到 `local.azl.ad12home/.Home`、`running` 和 `1`。游戏入口对应包名 `com.bilibili.azurlane`，请自行安装。**全部清除会强制停止包括游戏在内的后台应用并清空最近任务，未保存的进度可能丢失。** 该操作不负责清空应用数据。

## 5. 投屏和自动化

[FrameBus 接入说明](docs/framebus.md)包含板端 MPP 编码器、Gate 的两种投屏来源及 ALAS 的截图与控制配置。默认的 Android 容器可以独立启动，按需安装这些服务。

## 6. 日常维护

- FrameBus 目录为 `/srv/redroid/ad12/framebus`，两个端点为 `capture.sock` 和 `input.sock`。仅授权可信的本机进程访问。不要放宽目录权限，文件系统只读挂载也能发送触控。如只需截图，可把启动参数改为 `androidboot.redroid_framebus=capture`，再重建容器。
- 查看启动问题可运行 `sudo docker logs --tail 80 ad12`。分享日志前清除个人信息和访问凭据。
- 通过 Compose 管理时用 `sudo docker compose -f compose.yaml stop` 停机，再备份实例目录和私有签名密钥。使用共享层时请按[共享资源说明](docs/shared-media.md)处理。重新启动用 `sudo docker compose -f compose.yaml start`。
- 执行 `python3 -m unittest discover -s deploy` 可离线检查部署脚本。测试不会启动容器或连接 Android。
