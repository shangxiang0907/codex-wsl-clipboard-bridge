#!/usr/bin/env python3
"""Own the X11 CLIPBOARD and serve one PNG without X11 INCR transfers."""

from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import os
import select
import sys


CURRENT_TIME = 0
NONE = 0
PROPERTY_NEW_VALUE = 0
SELECTION_CLEAR = 29
SELECTION_REQUEST = 30
SELECTION_NOTIFY = 31
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class XSelectionRequestEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("owner", ctypes.c_ulong),
        ("requestor", ctypes.c_ulong),
        ("selection", ctypes.c_ulong),
        ("target", ctypes.c_ulong),
        ("property", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
    ]


class XSelectionEvent(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int),
        ("serial", ctypes.c_ulong),
        ("send_event", ctypes.c_int),
        ("display", ctypes.c_void_p),
        ("requestor", ctypes.c_ulong),
        ("selection", ctypes.c_ulong),
        ("target", ctypes.c_ulong),
        ("property", ctypes.c_ulong),
        ("time", ctypes.c_ulong),
    ]


class XEvent(ctypes.Union):
    _fields_ = [
        ("type", ctypes.c_int),
        ("selection_request", XSelectionRequestEvent),
        ("selection", XSelectionEvent),
        ("padding", ctypes.c_long * 24),
    ]


class PngOwner:
    def __init__(self, png: bytes) -> None:
        x11_name = ctypes.util.find_library("X11") or "libX11.so.6"
        self.x11 = ctypes.CDLL(x11_name)
        self._bind_xlib()

        display_name = os.environ.get("DISPLAY", ":0").encode()
        self.display = self.x11.XOpenDisplay(display_name)
        if not self.display:
            raise RuntimeError(f"cannot open X11 display {display_name.decode()!r}")
        self.connection_fd = self.x11.XConnectionNumber(self.display)

        self.window = self.x11.XCreateSimpleWindow(
            self.display, self.x11.XDefaultRootWindow(self.display), 0, 0, 1, 1, 0, 0, 0
        )
        self.clipboard = self.atom("CLIPBOARD")
        self.targets = self.atom("TARGETS")
        self.png_mime = self.atom("image/png")
        self.timestamp = self.atom("TIMESTAMP")
        self.atom_type = self.atom("ATOM")
        self.integer_type = self.atom("INTEGER")
        self.png = png

        max_words = self.x11.XExtendedMaxRequestSize(self.display)
        if max_words == 0:
            max_words = self.x11.XMaxRequestSize(self.display)
        # Leave ample room for XChangeProperty request headers and Xlib framing.
        self.max_payload = max(0, (max_words - 1024) * 4)
        if len(png) > self.max_payload:
            raise RuntimeError(
                f"PNG is too large for a direct X11 transfer "
                f"({len(png)} bytes; limit {self.max_payload})"
            )

    def _bind_xlib(self) -> None:
        x11 = self.x11
        x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x11.XOpenDisplay.restype = ctypes.c_void_p
        x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
        x11.XConnectionNumber.argtypes = [ctypes.c_void_p]
        x11.XConnectionNumber.restype = ctypes.c_int
        x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x11.XDefaultRootWindow.restype = ctypes.c_ulong
        x11.XCreateSimpleWindow.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.c_uint,
            ctypes.c_ulong,
            ctypes.c_ulong,
        ]
        x11.XCreateSimpleWindow.restype = ctypes.c_ulong
        x11.XDestroyWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x11.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x11.XInternAtom.restype = ctypes.c_ulong
        x11.XSetSelectionOwner.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_ulong,
        ]
        x11.XGetSelectionOwner.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x11.XGetSelectionOwner.restype = ctypes.c_ulong
        x11.XChangeProperty.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_ubyte),
            ctypes.c_int,
        ]
        x11.XSendEvent.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.c_int,
            ctypes.c_long,
            ctypes.POINTER(XEvent),
        ]
        x11.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.POINTER(XEvent)]
        x11.XFlush.argtypes = [ctypes.c_void_p]
        x11.XMaxRequestSize.argtypes = [ctypes.c_void_p]
        x11.XMaxRequestSize.restype = ctypes.c_long
        x11.XExtendedMaxRequestSize.argtypes = [ctypes.c_void_p]
        x11.XExtendedMaxRequestSize.restype = ctypes.c_long

    def atom(self, name: str) -> int:
        return self.x11.XInternAtom(self.display, name.encode(), 0)

    def claim(self) -> None:
        self.x11.XSetSelectionOwner(
            self.display, self.clipboard, self.window, CURRENT_TIME
        )
        self.x11.XFlush(self.display)
        if self.x11.XGetSelectionOwner(self.display, self.clipboard) != self.window:
            raise RuntimeError("could not acquire the X11 CLIPBOARD selection")

    def change_property(self, requestor: int, prop: int, kind: int, data: bytes) -> None:
        buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        self.x11.XChangeProperty(
            self.display, requestor, prop, kind, 8, PROPERTY_NEW_VALUE, buffer, len(data)
        )

    def change_property_32(
        self, requestor: int, prop: int, kind: int, values: list[int]
    ) -> None:
        longs = (ctypes.c_ulong * len(values))(*values)
        self.x11.XChangeProperty(
            self.display,
            requestor,
            prop,
            kind,
            32,
            PROPERTY_NEW_VALUE,
            ctypes.cast(longs, ctypes.POINTER(ctypes.c_ubyte)),
            len(values),
        )

    def serve_request(self, request: XSelectionRequestEvent) -> None:
        prop = request.property or request.target
        response_property = NONE
        if request.target == self.targets:
            self.change_property_32(
                request.requestor,
                prop,
                self.atom_type,
                [self.targets, self.png_mime, self.timestamp],
            )
            response_property = prop
        elif request.target == self.png_mime:
            self.change_property(
                request.requestor, prop, self.png_mime, self.png
            )
            response_property = prop
        elif request.target == self.timestamp:
            self.change_property_32(
                request.requestor, prop, self.integer_type, [CURRENT_TIME]
            )
            response_property = prop

        response = XEvent()
        response.selection = XSelectionEvent(
            type=SELECTION_NOTIFY,
            serial=0,
            send_event=1,
            display=request.display,
            requestor=request.requestor,
            selection=request.selection,
            target=request.target,
            property=response_property,
            time=request.time,
        )
        self.x11.XSendEvent(
            self.display, request.requestor, 0, 0, ctypes.byref(response)
        )
        self.x11.XFlush(self.display)

    def run(self) -> None:
        event = XEvent()
        while True:
            self.x11.XNextEvent(self.display, ctypes.byref(event))
            if event.type == SELECTION_CLEAR:
                return
            if event.type == SELECTION_REQUEST:
                self.serve_request(event.selection_request)

    def close(self) -> None:
        if getattr(self, "display", None):
            self.x11.XDestroyWindow(self.display, self.window)
            self.x11.XCloseDisplay(self.display)
            self.display = None


def daemonize_and_serve(png: bytes) -> int:
    read_fd, write_fd = os.pipe()
    pid = os.fork()
    if pid:
        os.close(write_fd)
        ready, _, _ = select.select([read_fd], [], [], 5)
        result = os.read(read_fd, 1) if ready else b""
        os.close(read_fd)
        return 0 if result == b"1" else 1

    os.close(read_fd)
    try:
        os.setsid()
        owner = PngOwner(png)
        owner.claim()
        os.write(write_fd, b"1")
        os.close(write_fd)
        with open(os.devnull, "rb", buffering=0) as null_in, open(
            os.devnull, "ab", buffering=0
        ) as null_out:
            os.dup2(null_in.fileno(), 0)
            os.dup2(null_out.fileno(), 1)
            os.dup2(null_out.fileno(), 2)
        os.closerange(3, owner.connection_fd)
        os.closerange(owner.connection_fd + 1, 1024)
        try:
            owner.run()
        finally:
            owner.close()
    except BaseException:
        try:
            os.write(write_fd, b"0")
        except OSError:
            pass
        os._exit(1)
    os._exit(0)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("png", help="PNG file to publish")
    args = parser.parse_args()
    with open(args.png, "rb") as source:
        png = source.read()
    if not png.startswith(PNG_SIGNATURE):
        print("x11-png-owner: input is not a PNG", file=sys.stderr)
        return 66
    return daemonize_and_serve(png)


if __name__ == "__main__":
    raise SystemExit(main())
