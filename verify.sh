#!/usr/bin/env bash

set -Eeuo pipefail
umask 077

project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly project_dir
event_file="$(mktemp /tmp/codex-xfixes-events.XXXXXX)"
image_file="$(mktemp /tmp/codex-xfixes-image.XXXXXX.png)"
watcher_pid=""

cleanup() {
    [[ -z "${watcher_pid}" ]] || kill "${watcher_pid}" 2>/dev/null || true
    rm -f -- "${event_file}" "${image_file}"
}
trap cleanup EXIT INT TERM HUP

bash -n "${project_dir}/codex-clipboard-bridge"
bash -n "${project_dir}/install.sh"
bash -n "${project_dir}/uninstall.sh"
python3 -B -c 'import pathlib, sys; compile(pathlib.Path(sys.argv[1]).read_bytes(), sys.argv[1], "exec")' \
    "${project_dir}/x11-png-owner.py"
DISPLAY="${DISPLAY:-:0}" python3 -B "${project_dir}/x11-clipboard-watch.py" --check
systemd-analyze --user verify "${project_dir}/codex-clipboard-bridge.service"

if DISPLAY="${DISPLAY:-:0}" xclip -selection clipboard -t image/png -o >"${image_file}" 2>/dev/null &&
    [[ -s "${image_file}" ]]; then
    DISPLAY="${DISPLAY:-:0}" timeout 3s \
        python3 -B "${project_dir}/x11-clipboard-watch.py" >"${event_file}" &
    watcher_pid=$!
    sleep 0.2
    DISPLAY="${DISPLAY:-:0}" xclip -selection clipboard -t image/png -i "${image_file}"
    wait "${watcher_pid}" || [[ $? -eq 124 ]]
    watcher_pid=""
    grep -Fxq changed "${event_file}"
    printf 'XFixes event delivery: OK\n'
else
    printf 'XFixes event delivery: SKIPPED (X11 clipboard has no PNG)\n'
fi

printf 'Static and runtime verification: OK\n'
