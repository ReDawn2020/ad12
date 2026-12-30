# 用 FrameBus 接入 Gate 和 ALAS

适用于 Minimal R16b 的横屏 1280×720 实例。Android、使用 FrameBus 的 ALAS 进程和板端编码服务需要共用同一个 Linux 内核。远程浏览器只需访问 Gate。Windows 客户端无法通过 ADB 端口取得 Linux 共享内存描述符。

## 选择投屏来源

| 来源 | 取帧与播放 | 输入 | 适用情况 |
| --- | --- | --- | --- |
| scrcpy | 通过 ADB 启动 Android 端 scrcpy，保留原有传输设置 | 未映射设备沿用 scrcpy，已映射设备优先用原生触控和按键 | 普通安卓设备，或需要文本、剪贴板等操作 |
| FrameBus 直连 | 通过 FB02 读取 RGB888，RK3588 MPP 硬编码 H.264，Gate 通过 WebSocket 的 raw-v2 流交给浏览器解码 | INP1 触控、多指、长按、按键和右键返回，纵向滚轮转成滑动 | 支持原生 FrameBus 的本地容器 |

直连模式不会上传 scrcpy 服务端或编码器探测包。视频故障时应检查宿主服务，或手动切回 scrcpy。直连模式暂不支持 WebRTC、剪贴板、直接文本注入和部分系统面板命令。该版本的最大输出为 1280×720、30 fps，画质档位可降低尺寸、帧率和码率。同一设备的观看端共享流，最后一个观看端退出并触发 Gate 的空闲回收后才停止编码。

## 板端服务

确认主机有 Python 3.11、C 编译器、Rockchip MPP 头文件与运行库、`libswscale.so.6`、`/dev/mpp_service` 及 DRM 或 DMA 分配设备。按本机实际情况核对 `gate/install.sh` 的编译路径和 `gate/framebus-video.service` 的设备允许列表。脚本按 Gate 的宿主 UID 100 配置。使用其他 UID 或启用用户命名空间映射时，先核对真实的宿主 UID，并调整两个服务的参数。

```bash
sudo test -S /srv/redroid/ad12/framebus/capture.sock
sudo test -S /srv/redroid/ad12/framebus/input.sock
sudo sh gate/install.sh
sudo systemctl is-active ad12-framebus framebus-video
sudo ls -ln /srv/redroid/ad12/gate-framebus
```

安装脚本会替换同名服务文件、桥接脚本和编码程序并重启这两个服务。升级前先备份原文件，等投屏结束后再执行。两个本机服务用 root 与原生端点通信。Gate 网页进程继续以普通用户运行，只能连接指定的三个套接字。原生目录保持 0700，代理目录为 root 所有、0711，套接字为指定 UID 所有、0600。不要将该目录转给其他不受信任的容器。只读挂载仍然允许发送按键和触控。

## 配置 Gate

需要带 FrameBus 支持的 ReDawnGate 版本。把下面的字段合并到已有的 Gate 服务，保留原数据卷、网络、认证、其他环境变量和安全限制。示例假设 Gate 能解析 Android 的容器名，设备登记地址为 `ad12:5555`。使用其他地址时，映射和默认列表需要与登记值完全相同。

```yaml
services:
  gate:
    environment:
      FRAMEBUS_DEVICES: '{"ad12:5555":"/run/framebus/ad12"}'
      FRAMEBUS_VIDEO_DEVICES: '["ad12:5555"]'
    volumes:
      - /srv/redroid/ad12/gate-framebus:/run/framebus/ad12:ro
```

如需从其他 Compose 项目访问 Android 内部 ADB，可将受信任的客户端接入 Android 的私有 Docker 网络。先核实网络名和公钥授权。请勿把 5555 端口发布到所有网卡。

更新 Gate 服务后，在管理员的「运行设置」里将「应用范围」切换到设备，打开「视频编码」中的「投屏来源」。只有存在精确映射的设备才会出现这个选择。选择 scrcpy 或 FrameBus 直连并保存，再让该设备的观看端全部退出并重新开始投屏。恢复默认会重新使用 `FRAMEBUS_VIDEO_DEVICES`。已有会话仍可继续观看原来的源。

在工作台查看投屏诊断。直连应显示 FrameBus、raw-v2、分辨率与帧率。播放时可以取得原生 PNG，管理员多开页面可按需请求单帧预览。使用以下命令检查本机服务。

```bash
sudo journalctl -u framebus-video -u ad12-framebus -n 40 --no-pager
sudo docker exec ad12 getprop init.svc.framebus
sudo docker exec ad12 ls -la /data/local/tmp
```

## 配置 ALAS

使用含有 FrameBus 截图与控制选项的 ReDawnUI。ALAS 直接读取 Android 的原生目录，使用与 Android 对应的 UID 0。下方示例与 Gate 的挂载来源不同。

```yaml
services:
  alas:
    environment:
      FRAMEBUS_DEVICES: '{"ad12:5555":"/run/framebus/ad12"}'
      FRAMEBUS_AUTO: "1"
    volumes:
      - /srv/redroid/ad12/framebus:/run/framebus/ad12:ro
```

在模拟器设置中将「截图方式」和「控制方式」设为 FrameBus。启用自动选择时，映射内的自动截图、DroidCast_raw 截图和 MaaTouch 控制优先尝试原生通道。系统 ADB 继续负责应用管理等功能。映射正确且启用 FrameBus 时，通道不可用会尝试系统 ADB，不会自动安装 DroidCast、MaaTouch、atx-agent 或 scrcpy。已经发出的手势在应答丢失后不会重放。

## 停用和回退

先将目标设备投屏来源切回 scrcpy，切换 ALAS 截图和控制配置并停止对应工作进程。移除两个服务里新增的映射、默认设备列表和只读挂载，再按原 Compose 配置重建相关服务。确认无人使用代理后，可执行 `sudo systemctl disable --now framebus-video ad12-framebus`。这些操作保留 Android 数据目录、游戏资源和桌面。若要回退 Gate 本身，恢复升级前的镜像标签和部署配置，并沿用已备份的应用数据。
