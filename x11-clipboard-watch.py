#!/usr/bin/env python3
"""Block on XFixes CLIPBOARD-owner events and emit one line per change."""

from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import os
import signal
import sys


class XEvent(ctypes.Union):
    _fields_ = [("type", ctypes.c_int), ("padding", ctypes.c_long * 24)]


class X11Watcher:
    XFIXES_SET_SELECTION_OWNER_NOTIFY_MASK = 1
    XFIXES_SELECTION_NOTIFY_OFFSET = 0

    def __init__(self) -> None:
        x11_name = ctypes.util.find_library("X11") or "libX11.so.6"
        xfixes_name = ctypes.util.find_library("Xfixes") or "libXfixes.so.3"
        self.x11 = ctypes.CDLL(x11_name)
        self.xfixes = ctypes.CDLL(xfixes_name)

        self.x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        self.x11.XOpenDisplay.restype = ctypes.c_void_p
        self.x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
        self.x11.XCloseDisplay.restype = ctypes.c_int
        self.x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        self.x11.XDefaultRootWindow.restype = ctypes.c_ulong
        self.x11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        self.x11.XInternAtom.restype = ctypes.c_ulong
        self.x11.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.POINTER(XEvent)]
        self.x11.XNextEvent.restype = ctypes.c_int
        self.x11.XFlush.argtypes = [ctypes.c_void_p]
        self.x11.XFlush.restype = ctypes.c_int

        self.xfixes.XFixesQueryExtension.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_int),
        ]
        self.xfixes.XFixesQueryExtension.restype = ctypes.c_int
        self.xfixes.XFixesSelectSelectionInput.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_ulong,
        ]
        self.xfixes.XFixesSelectSelectionInput.restype = None

        display_name = os.environ.get("DISPLAY", ":0").encode()
        self.display = self.x11.XOpenDisplay(display_name)
        if not self.display:
            raise RuntimeError(f"cannot open X11 display {display_name.decode()!r}")

        event_base = ctypes.c_int()
        error_base = ctypes.c_int()
        if not self.xfixes.XFixesQueryExtension(
            self.display, ctypes.byref(event_base), ctypes.byref(error_base)
        ):
            self.close()
            raise RuntimeError("the X11 server does not provide XFixes")

        root = self.x11.XDefaultRootWindow(self.display)
        clipboard = self.x11.XInternAtom(self.display, b"CLIPBOARD", 0)
        self.xfixes.XFixesSelectSelectionInput(
            self.display,
            root,
            clipboard,
            self.XFIXES_SET_SELECTION_OWNER_NOTIFY_MASK,
        )
        self.x11.XFlush(self.display)
        self.selection_event_type = (
            event_base.value + self.XFIXES_SELECTION_NOTIFY_OFFSET
        )

    def close(self) -> None:
        if getattr(self, "display", None):
            self.x11.XCloseDisplay(self.display)
            self.display = None

    def run(self) -> None:
        event = XEvent()
        while True:
            self.x11.XNextEvent(self.display, ctypes.byref(event))
            if event.type == self.selection_event_type:
                print("changed", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--check", action="store_true", help="validate X11/XFixes and exit"
    )
    args = parser.parse_args()

    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    watcher = X11Watcher()
    try:
        if not args.check:
            watcher.run()
    finally:
        watcher.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError) as exc:
        print(f"x11-clipboard-watch: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
