#!/usr/bin/env bash

set -Eeuo pipefail
umask 077

readonly service_name="codex-clipboard-bridge.service"
readonly bin_target="${HOME}/.local/bin/codex-clipboard-bridge"
readonly watcher_dir="${HOME}/.local/libexec/codex-clipboard-bridge"
readonly unit_target="${HOME}/.config/systemd/user/${service_name}"
readonly data_dir="${HOME}/.local/share/codex-clipboard-bridge"

systemctl --user disable --now "${service_name}" 2>/dev/null || true
rm -f -- \
    "${bin_target}" \
    "${watcher_dir}/x11-clipboard-watch.py" \
    "${watcher_dir}/x11-png-owner.py" \
    "${unit_target}"
rmdir -- "${watcher_dir}" 2>/dev/null || true
systemctl --user daemon-reload
systemctl --user reset-failed "${service_name}" 2>/dev/null || true

printf 'Removed the bridge. Backups were preserved under %s.\n' "${data_dir}/backups"
