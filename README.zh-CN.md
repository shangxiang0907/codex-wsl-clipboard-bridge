# Codex WSL 剪贴板桥接器

[项目网站](https://shangxiang0907.github.io/codex-wsl-clipboard-bridge/) | [English](./README.md) | [简体中文](./README.zh-CN.md) | [X11 INCR 问题复盘](./BLOG-X11-INCR.zh-CN.md)

这是一个事件驱动的剪贴板兼容桥接服务，让运行在 WSLg 中的 Codex CLI
可以通过 `Ctrl+V` 粘贴 Windows 截图。

如果 Windows 剪贴板明明已有截图，WSL 中的 Codex CLI 却仍然提示
`Failed to paste image: no image on clipboard`，本项目可以补齐受影响 WSLg
环境中缺失的图片格式转换与剪贴板发布链路。

在我们遇到问题的环境里，WSLg 将 Windows 截图以 `image/bmp` 暴露给
Wayland，而 Codex 能从 X11 `CLIPBOARD` 成功读取 `image/png`。本服务负责
完成转换并重新发布图片：

```text
Windows 剪贴板
  -> WSLg Wayland image/bmp
  -> ImageMagick PNG32
  -> X11 CLIPBOARD image/png
  -> Codex CLI Ctrl+V
```

桥接器使用 XFixes 事件监听剪贴板变化，不进行定时轮询；在实测环境中，
空闲时没有可测量的 CPU 消耗。

> 本项目是独立的兼容性解决方案，并非 OpenAI 官方组件。请先尝试 Codex
> 原生图片粘贴功能。你也可以使用
> `codex --image /path/to/image.png` 在启动 Codex 时附加已保存的图片。

## 适用环境

本实现面向以下环境：

- Windows 11、WSL2 和 WSLg；
- 已启用 systemd 的 WSL 发行版；
- 同时提供 Wayland 与 X11 的 WSLg 环境；
- Codex CLI 原生剪贴板图片粘贴失败的会话。

本项目在 Ubuntu 26.04 和 Codex CLI 0.149.0 上完成开发和测试。未来的
Codex 或 WSLg 版本可能已经修复兼容性问题，届时不再需要本桥接器。

## 前置依赖

在 WSL 中安装直接运行依赖：

```bash
sudo apt update
sudo apt install wl-clipboard imagemagick xclip
```

服务还会使用 Bash、Python 3、systemd、`libX11.so.6` 和
`libXfixes.so.3`。这些组件通常已包含在使用 WSLg 的 Ubuntu 环境中，
无需安装开发头文件。

确认用户级 systemd 和 WSLg 可用：

```bash
systemctl --user is-system-running
test -S "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/${WAYLAND_DISPLAY:-wayland-0}"
```

## 安装或升级

```bash
git clone https://github.com/shangxiang0907/codex-wsl-clipboard-bridge.git
cd codex-wsl-clipboard-bridge
bash ./install.sh
```

安装器会：

- 检查命令、X11/XFixes、WSLg 和用户级 systemd；
- 执行语法检查；
- 为已安装版本创建带版本号的备份；
- 原子化安装文件；
- 启用并重启用户服务；
- 验证桥接进程和事件监听器均在运行；
- 部署失败时自动回滚。

## 验证

执行语法、单元、X11/XFixes 和事件传递检查：

```bash
bash ./verify.sh
```

执行完整的 Wayland BMP 到 X11 PNG 集成测试：

```bash
bash ./integration-test.sh /path/to/fixture.bmp
```

集成测试会有意替换当前的剪贴板图片。

## 日常操作

```bash
systemctl --user status codex-clipboard-bridge.service
systemctl --user restart codex-clipboard-bridge.service
journalctl --user -u codex-clipboard-bridge.service -f
```

在 Windows 中复制一张截图，把焦点切换到 WSL 中处于输入状态的 Codex
CLI，然后按 `Ctrl+V`。Codex 应显示类似 `[Image #1]` 的图片附件。

## 卸载

```bash
bash ./uninstall.sh
```

卸载脚本会停止并禁用服务，然后移除已安装的程序和服务单元。它会保留：

```text
~/.local/share/codex-clipboard-bridge/backups/
```

目录中的历史版本备份，也不会删除通过 apt 安装的软件包或当前 Git
仓库。

## 隐私与资源限制

- 剪贴板图片只在本机处理；
- 服务不会打开网络端口；
- 临时图片保存在权限为 `0700` 的 systemd 运行时目录中，并在处理后删除；
- X11 需要随项目安装的 PNG selection owner 进程在内存中持有 PNG，直到剪贴板
  再次变化；它使用 BIG-REQUESTS 直接传输，以绕过受影响 Codex/arboard 版本中
  过短的 INCR 超时；
- 默认拒绝超过 128 MiB 或一亿像素的 BMP 数据；
- ImageMagick 和 systemd 配置了 CPU、内存、任务数、文件大小和超时限制，
  以降低资源滥用风险。

## 已知局限

- 目前只主动桥接 Wayland 的 `image/bmp` 输入；
- WSLg 必须能够把 Wayland 剪贴板变化同步为 X11 selection 事件；
- 服务会把 X11 剪贴板重新发布为 PNG，可能改变其他剪贴板消费者看到的格式集合；
- 未使用 `wl-paste --watch`，因为当前 WSLg 不提供它所需的 wlroots
  data-control 协议；
- systemd 用户服务只在 WSL 用户管理器活动期间运行；安装器不会启用
  linger，也不会让 WSL 永久驻留后台。

## 常见问题与搜索入口

如果你正在搜索以下问题，本项目可能适用：

- WSL、WSL2 中的 Codex CLI 无法粘贴图片；
- 终端 Codex 按 `Ctrl+V` 提示 `no image on clipboard`；
- Windows 截图进入 WSLg 后只有 `image/bmp`；
- `wl-paste --list-types` 能看到图片，但 Codex 无法附加；
- 使用 `xclip` 手工发布 `image/png` 后，Codex 就能成功粘贴图片。

安装本服务之前，可以先确认问题是否只发生在剪贴板链路。直接附加已经
保存的图片：

```bash
codex --image /path/to/image.png "描述这张图片"
```

如果这种方式有效，而交互界面的 `Ctrl+V` 仍然失败，请继续阅读完整的
[排查实录](./BLOG.zh-CN.md)。提交 Issue 时，建议附上
`wl-paste --list-types`、`echo "$DISPLAY"` 和相关服务日志的输出，但不要
上传包含隐私信息的剪贴板图片。

如果服务显示 `active (running)`，但大小图片突然全部无法粘贴，而且
`magick identify` 连 `SIGKILL` 都无法终止，请参阅
[2026-09-02 WSLg 剪贴板桥接卡死记录](./INCIDENT-2026-09-02.zh-CN.md)。

## 完整排查记录

问题发现过程、逐步诊断、架构原理、软件包影响、目录结构、部署与卸载、
安全取舍和完整源码说明，参见 [`BLOG.zh-CN.md`](./BLOG.zh-CN.md)。

## 许可证

[MIT](./LICENSE)
