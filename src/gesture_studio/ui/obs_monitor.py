"""Read OBS's program scene and identify desktop captures locally."""

from __future__ import annotations

import base64
import ctypes
import hashlib
import json
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass

from PySide6.QtCore import QObject, Signal
from websocket import WebSocketTimeoutException, create_connection


@dataclass(frozen=True)
class CaptureSources:
    monitors: frozenset[str] = frozenset()
    unknown_monitor: bool = False
    window: bool = False


def read_capture_sources(request) -> CaptureSources:
    """Follow enabled sources in the current program scene, including groups."""
    current = request("GetCurrentProgramScene")["currentProgramSceneName"]
    monitors = set()
    unknown_monitor = False
    window = False
    visited = set()

    def walk(name, group=False):
        nonlocal unknown_monitor, window
        if (name, group) in visited:
            return
        visited.add((name, group))
        items = request("GetGroupSceneItemList" if group else "GetSceneItemList", sceneName=name)["sceneItems"]
        for item in items:
            if not item["sceneItemEnabled"]:
                continue
            source = item["sourceName"]
            kind = item.get("inputKind") or ""
            if item.get("isGroup"):
                walk(source, True)
            elif item.get("sourceType") == "OBS_SOURCE_TYPE_SCENE":
                walk(source)
            elif kind.startswith("monitor_capture"):
                settings = request("GetInputSettings", inputName=source)["inputSettings"]
                monitor = settings.get("monitor_id")
                if isinstance(monitor, str) and monitor and monitor != "DUMMY":
                    monitors.add(monitor.casefold())
                else:
                    unknown_monitor = True
            elif kind.startswith("window_capture"):
                settings = request("GetInputSettings", inputName=source)["inputSettings"]
                target = settings.get("window", "")
                if "gesture studio" in str(target).casefold():
                    window = True

    walk(current)
    return CaptureSources(frozenset(monitors), unknown_monitor, window)


def authentication(password: str, salt: str, challenge: str) -> str:
    secret = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((secret + challenge).encode()).digest()).decode()


class ObsMonitor(QObject):
    """A cancellable, read-only WebSocket connection; all I/O is off the UI thread."""

    changed = Signal(int, object, str)
    _EVENTS = {"CurrentProgramSceneChanged", "SceneItemEnableStateChanged", "SceneItemCreated",
               "SceneItemRemoved", "SceneItemListReindexed", "SceneCreated", "SceneRemoved",
               "SceneNameChanged", "InputSettingsChanged", "InputNameChanged", "InputRemoved",
               "CurrentSceneCollectionChanging", "CurrentSceneCollectionChanged",
               "SceneTransitionStarted", "SceneTransitionEnded"}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.generation = 0
        self._stop = threading.Event()

    def stop(self):
        self.generation += 1
        self._stop.set()

    def start(self, port: int, password: str):
        self.stop()
        self._stop = threading.Event()
        threading.Thread(target=self._run, args=(self.generation, self._stop, port, password),
                         name="OBS capture monitor", daemon=True).start()

    def _run(self, generation, stop, port, password):
        def emit(value, message):
            if not stop.is_set():
                self.changed.emit(generation, value, message)

        while not stop.is_set():
            ws = None
            try:
                ws = create_connection(f"ws://127.0.0.1:{port}", timeout=2, suppress_origin=True,
                                       http_no_proxy=["127.0.0.1"])
                hello = json.loads(ws.recv())
                if hello.get("op") != 0:
                    raise RuntimeError("Invalid OBS greeting")
                identify = {"rpcVersion": 1, "eventSubscriptions": 1 | 2 | 4 | 8 | 16 | 128}
                auth = hello["d"].get("authentication")
                if auth:
                    identify["authentication"] = authentication(password, auth["salt"], auth["challenge"])
                ws.send(json.dumps({"op": 1, "d": identify}))
                if json.loads(ws.recv()).get("op") != 2:
                    raise RuntimeError("OBS authentication failed")

                sequence = 0
                dirty = True
                transitioning = False

                def event(message):
                    nonlocal dirty, transitioning
                    if message.get("op") == 5 and message["d"].get("eventType") in self._EVENTS:
                        kind = message["d"]["eventType"]
                        if kind == "SceneTransitionStarted":
                            transitioning = True
                        elif kind == "SceneTransitionEnded":
                            transitioning = False
                        dirty = True
                        emit(None, "Comprobando la escena de OBS…")

                def request(kind, **data):
                    nonlocal sequence
                    if stop.is_set():
                        raise RuntimeError("Stopped")
                    sequence += 1
                    request_id = str(sequence)
                    ws.settimeout(2)
                    ws.send(json.dumps({"op": 6, "d": {"requestType": kind, "requestId": request_id,
                                                         "requestData": data}}))
                    while not stop.is_set():
                        message = json.loads(ws.recv())
                        if message.get("op") == 7 and message["d"]["requestId"] == request_id:
                            response = message["d"]
                            if not response["requestStatus"]["result"]:
                                raise RuntimeError("OBS request failed")
                            return response.get("responseData", {})
                        event(message)
                    raise RuntimeError("Stopped")

                refresh_at = 0.0
                while not stop.is_set():
                    if dirty or time.monotonic() >= refresh_at:
                        dirty = False
                        sources = read_capture_sources(request)
                        if not dirty and not transitioning:
                            emit(sources, "Conectado a OBS")
                        refresh_at = time.monotonic() + 1.5
                    ws.settimeout(0.25)
                    try:
                        event(json.loads(ws.recv()))
                    except WebSocketTimeoutException:
                        pass
            except Exception:
                emit(None, "OBS WebSocket no disponible. Revisa el puerto y la contraseña.")
                stop.wait(2)
            finally:
                if ws is not None:
                    ws.close(timeout=0)


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("monitor", wintypes.RECT), ("work", wintypes.RECT),
                ("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 32)]


class _DisplayDevice(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("name", wintypes.WCHAR * 32),
                ("description", wintypes.WCHAR * 128), ("flags", wintypes.DWORD),
                ("device_id", wintypes.WCHAR * 128), ("key", wintypes.WCHAR * 128)]


def window_monitors(hwnd: int) -> tuple[set[str], set[str]]:
    """Return OBS-compatible monitor IDs overlapping the window and all known IDs."""
    if not hwnd:
        return set(), set()
    user32 = ctypes.windll.user32
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MonitorInfo)]
    user32.EnumDisplayDevicesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(_DisplayDevice), wintypes.DWORD]
    bounds = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(bounds)):
        return set(), set()

    overlap, known = set(), set()
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC,
                                    ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    @callback_type
    def visit(handle, _hdc, _rect, _data):
        info = _MonitorInfo()
        info.cbSize = ctypes.sizeof(info)
        if not user32.GetMonitorInfoW(handle, ctypes.byref(info)):
            return True
        names = {info.name.casefold()}
        index = 0
        while True:
            device = _DisplayDevice()
            device.cb = ctypes.sizeof(device)
            if not user32.EnumDisplayDevicesW(info.name, index, ctypes.byref(device), 1):
                break
            if device.flags & 1 and device.device_id:
                names.add(device.device_id.casefold())
            index += 1
        known.update(names)
        r = info.monitor
        if r.left < bounds.right and r.right > bounds.left and r.top < bounds.bottom and r.bottom > bounds.top:
            overlap.update(names)
        return True

    user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.POINTER(wintypes.RECT), callback_type, wintypes.LPARAM]
    user32.EnumDisplayMonitors(None, None, visit, 0)
    return overlap, known


def should_cover(sources: CaptureSources | None, hwnd: int) -> bool:
    if sources is None or sources.unknown_monitor or sources.window:
        return True
    if not sources.monitors:
        return False
    try:
        overlap, known = window_monitors(hwnd)
    except (AttributeError, OSError):
        return True
    return not overlap or not sources.monitors <= known or bool(overlap & sources.monitors)
