# Codex WSL Clipboard Bridge

[Project website](https://shangxiang0907.github.io/codex-wsl-clipboard-bridge/) | [English](./README.md) | [简体中文](./README.zh-CN.md)

An event-driven clipboard compatibility bridge that lets Codex CLI paste
Windows screenshots with `Ctrl+V` when Codex runs inside WSLg.

If Codex CLI in WSL reports `Failed to paste image: no image on clipboard`
even though the Windows clipboard contains a screenshot, this project bridges
the clipboard formats that are missing in the affected WSLg environment.

In the affected setup, WSLg exposes a Windows screenshot to Wayland as
`image/bmp`, while Codex successfully reads `image/png` from the X11
`CLIPBOARD` selection. This service converts and republishes the image:

```text
Windows clipboard
  -> WSLg Wayland image/bmp
  -> ImageMagick PNG32
  -> X11 CLIPBOARD image/png
  -> Codex CLI Ctrl+V
```

The bridge uses XFixes events rather than clipboard polling, so it consumes no
measurable CPU while idle in the tested environment.

> This is an independent compatibility workaround, not an official OpenAI
> component. Try Codex's native image paste first. You can also attach a saved
> image when starting Codex with `codex --image /path/to/image.png`.

## Compatibility

The implementation is intended for:

- Windows 11 with WSL2 and WSLg
- a systemd-enabled WSL distribution
- a WSLg environment exposing both Wayland and X11
- Codex CLI sessions where native clipboard image paste fails

It was developed and tested with Ubuntu 26.04 and Codex CLI 0.149.0. Later
Codex or WSLg releases may no longer need this workaround.

## Dependencies

Install the direct runtime dependencies inside WSL:

```bash
sudo apt update
sudo apt install wl-clipboard imagemagick xclip
```

The service also uses Bash, Python 3, systemd, `libX11.so.6`, and
`libXfixes.so.3`, which are normally already present in a WSLg Ubuntu install.
Development headers are not required.

Confirm that user systemd and WSLg are available:

```bash
systemctl --user is-system-running
test -S "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/${WAYLAND_DISPLAY:-wayland-0}"
```

## Install or upgrade

```bash
git clone https://github.com/shangxiang0907/codex-wsl-clipboard-bridge.git
cd codex-wsl-clipboard-bridge
bash ./install.sh
```

The installer:

- validates commands, X11/XFixes, WSLg, and user systemd;
- runs syntax checks;
- saves a versioned backup of any installed version;
- installs files atomically;
- enables and restarts the user service;
- verifies both the bridge and event watcher are running;
- automatically rolls back if deployment fails.

## Verify

Run syntax, unit, X11/XFixes, and event-delivery checks:

```bash
bash ./verify.sh
```

Run a full Wayland BMP to X11 PNG test:

```bash
bash ./integration-test.sh /path/to/fixture.bmp
```

The integration test intentionally replaces the current clipboard image.

## Operate

```bash
systemctl --user status codex-clipboard-bridge.service
systemctl --user restart codex-clipboard-bridge.service
journalctl --user -u codex-clipboard-bridge.service -f
```

Copy a screenshot in Windows, focus an active Codex CLI composer in WSL, and
press `Ctrl+V`. Codex should show an image attachment such as `[Image #1]`.

## Uninstall

```bash
bash ./uninstall.sh
```

Uninstalling stops and disables the service and removes the installed program
and unit. It deliberately preserves versioned backups under:

```text
~/.local/share/codex-clipboard-bridge/backups/
```

It does not remove apt packages or this Git checkout.

## Privacy and resource limits

- Clipboard images are processed only on the local machine.
- The service opens no network sockets.
- Temporary images live in a `0700` systemd runtime directory and are deleted
  after processing.
- X11 requires the bundled PNG selection-owner process to retain the current
  PNG in memory until the selection changes. It uses a direct BIG-REQUESTS
  transfer to avoid the short INCR timeout in affected Codex/arboard versions.
- Default limits reject BMP payloads larger than 128 MiB or 100 million pixels.
- ImageMagick and systemd CPU, memory, task, file-size, and timeout limits are
  configured to reduce resource-abuse risk.

## Known limitations

- Only Wayland `image/bmp` input is actively bridged.
- WSLg must mirror a Wayland clipboard change into an X11 selection event.
- The service republishes the X11 clipboard as PNG, which can alter the set of
  formats visible to other clipboard consumers.
- `wl-paste --watch` is not used because WSLg does not currently provide the
  wlroots data-control protocol it requires.
- The systemd user service runs only while the WSL user manager is active; the
  installer does not enable linger or keep WSL running permanently.

## Troubleshooting search guide

This project may apply if you are searching for any of these symptoms:

- Codex CLI cannot paste an image in WSL or WSL2;
- `Ctrl+V` in terminal Codex says `no image on clipboard`;
- Windows screenshots reach WSLg only as `image/bmp`;
- `wl-paste --list-types` shows an image, but Codex cannot attach it;
- manually publishing `image/png` with `xclip` makes Codex image paste work.

Before installing the bridge, confirm that the failure is specific to the
clipboard path. A saved image can be attached without clipboard integration:

```bash
codex --image /path/to/image.png "describe this image"
```

If this works while interactive `Ctrl+V` does not, continue with the diagnosis
in [`BLOG.zh-CN.md`](./BLOG.zh-CN.md) or open an issue with the output of
`wl-paste --list-types`, `echo "$DISPLAY"`, and the relevant service logs.

If the service remains `active (running)` while all image sizes stop working,
and a stuck `magick identify` process cannot be killed, see the
[2026-09-02 WSLg bridge hang incident](./INCIDENT-2026-09-02.zh-CN.md).

## Detailed troubleshooting record

The complete Chinese investigation, architecture explanation, package-impact
audit, deployment notes, security tradeoffs, and source listing are in
[`BLOG.zh-CN.md`](./BLOG.zh-CN.md).

## License

[MIT](./LICENSE)
