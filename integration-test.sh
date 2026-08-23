#!/usr/bin/env bash

set -Eeuo pipefail
umask 077

readonly fixture="${1:-/tmp/clipboard.bmp}"
output="$(mktemp /tmp/codex-clipboard-test.XXXXXX.png)"

cleanup() {
    # shellcheck disable=SC2317  # Invoked indirectly by trap.
    rm -f -- "${output}"
}
trap cleanup EXIT INT TERM HUP

[[ -s "${fixture}" ]] || {
    printf 'BMP fixture does not exist or is empty: %s\n' "${fixture}" >&2
    exit 66
}
systemctl --user is-active --quiet codex-clipboard-bridge.service

wl-copy --type image/bmp <"${fixture}"

for _ in {1..30}; do
    if xclip -selection clipboard -t image/png -o >"${output}" 2>/dev/null &&
        [[ -s "${output}" ]]; then
        file -- "${output}"
        printf 'End-to-end Wayland BMP -> X11 PNG: OK\n'
        exit 0
    fi
    sleep 0.1
done

printf 'The bridge did not publish an X11 PNG within 3 seconds.\n' >&2
exit 1
