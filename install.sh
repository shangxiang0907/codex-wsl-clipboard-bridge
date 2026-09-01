#!/usr/bin/env bash

set -Eeuo pipefail
umask 077

readonly service_name="codex-clipboard-bridge.service"
installer_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
readonly installer_dir
readonly bin_target="${HOME}/.local/bin/codex-clipboard-bridge"
readonly watcher_target="${HOME}/.local/libexec/codex-clipboard-bridge/x11-clipboard-watch.py"
readonly owner_target="${HOME}/.local/libexec/codex-clipboard-bridge/x11-png-owner.py"
readonly unit_target="${HOME}/.config/systemd/user/${service_name}"
readonly data_dir="${HOME}/.local/share/codex-clipboard-bridge"
backup_dir="${data_dir}/backups/$(date -u +'%Y%m%dT%H%M%SZ')-$$"
readonly backup_dir

rollback_armed=0

log() {
    printf 'installer: %s\n' "$*" >&2
}

require_command() {
    command -v "$1" >/dev/null 2>&1 || {
        log "missing required command: $1"
        return 69
    }
}

backup_file() {
    local source=$1
    local backup_name=$2

    if [[ -e "${source}" ]]; then
        install -Dm600 -- "${source}" "${backup_dir}/${backup_name}"
        printf 'present\n' >"${backup_dir}/${backup_name}.state"
    else
        printf 'absent\n' >"${backup_dir}/${backup_name}.state"
    fi
}

restore_file() {
    local destination=$1
    local backup_name=$2
    local state

    state="$(<"${backup_dir}/${backup_name}.state")"
    if [[ "${state}" == "present" ]]; then
        install -Dm755 -- "${backup_dir}/${backup_name}" "${destination}.rollback"
        [[ "${backup_name}" == *.service ]] && chmod 644 "${destination}.rollback"
        mv -f -- "${destination}.rollback" "${destination}"
    else
        rm -f -- "${destination}"
    fi
}

rollback() {
    local exit_code=$?

    if ((rollback_armed)); then
        trap - ERR
        journalctl --user -u "${service_name}" --no-pager -n 30 >&2 || true
        log "deployment failed; restoring the previous version from ${backup_dir}"
        systemctl --user stop "${service_name}" 2>/dev/null || true
        restore_file "${bin_target}" codex-clipboard-bridge
        restore_file "${watcher_target}" x11-clipboard-watch.py
        restore_file "${owner_target}" x11-png-owner.py
        restore_file "${unit_target}" "${service_name}"
        systemctl --user daemon-reload || true
        if [[ "$(<"${backup_dir}/service-active.state")" == "active" ]]; then
            systemctl --user start "${service_name}" || true
        fi
    fi

    exit "${exit_code}"
}

atomic_install() {
    local mode=$1
    local source=$2
    local destination=$3

    install -Dm"${mode}" -- "${source}" "${destination}.new"
    mv -f -- "${destination}.new" "${destination}"
}

main() {
    local command_name
    local tasks_current

    for command_name in bash date flock grep install mktemp python3 sha256sum stat systemctl timeout wl-paste; do
        require_command "${command_name}"
    done
    if ! command -v magick >/dev/null 2>&1 &&
        (! command -v convert >/dev/null 2>&1 || ! command -v identify >/dev/null 2>&1); then
        log "ImageMagick is required (install the imagemagick package)"
        return 69
    fi

    bash -n "${installer_dir}/codex-clipboard-bridge"
    bash -n "${installer_dir}/install.sh"
    bash -n "${installer_dir}/uninstall.sh"

    export DISPLAY="${DISPLAY:-:0}"
    export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}"
    export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
    python3 -B "${installer_dir}/x11-clipboard-watch.py" --check
    [[ -S "${XDG_RUNTIME_DIR}/${WAYLAND_DISPLAY}" ]] || {
        log "WSLg Wayland socket is unavailable: ${XDG_RUNTIME_DIR}/${WAYLAND_DISPLAY}"
        return 69
    }
    systemctl --user is-system-running >/dev/null

    mkdir -p -- "${backup_dir}"
    chmod 700 -- "${data_dir}" "${data_dir}/backups" "${backup_dir}"
    backup_file "${bin_target}" codex-clipboard-bridge
    backup_file "${watcher_target}" x11-clipboard-watch.py
    backup_file "${owner_target}" x11-png-owner.py
    backup_file "${unit_target}" "${service_name}"
    if systemctl --user is-active --quiet "${service_name}"; then
        printf 'active\n' >"${backup_dir}/service-active.state"
    else
        printf 'inactive\n' >"${backup_dir}/service-active.state"
    fi

    rollback_armed=1
    trap rollback ERR

    atomic_install 755 "${installer_dir}/codex-clipboard-bridge" "${bin_target}"
    atomic_install 755 "${installer_dir}/x11-clipboard-watch.py" "${watcher_target}"
    atomic_install 755 "${installer_dir}/x11-png-owner.py" "${owner_target}"
    atomic_install 644 "${installer_dir}/${service_name}" "${unit_target}"

    systemctl --user daemon-reload
    systemctl --user enable "${service_name}" >/dev/null
    systemctl --user restart "${service_name}"

    for _ in 1 2 3 4 5; do
        systemctl --user is-active --quiet "${service_name}" && break
        sleep 0.2
    done
    systemctl --user is-active --quiet "${service_name}"
    sleep 1
    systemctl --user is-active --quiet "${service_name}"
    tasks_current="$(systemctl --user show "${service_name}" --property=TasksCurrent --value)"
    if [[ ! "${tasks_current}" =~ ^[0-9]+$ ]] || ((tasks_current < 2)); then
        log "health check failed: expected the bridge and watcher, found ${tasks_current} task(s)"
        return 70
    fi

    rollback_armed=0
    trap - ERR
    log "installed successfully; backup: ${backup_dir}"
    systemctl --user --no-pager --full status "${service_name}"
}

main "$@"
