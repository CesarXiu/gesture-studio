"""Console tool for the engine (``python studio.py ...``).

  devices                 list webcams (probes indices, opens each briefly)
  outputs                 check which virtual camera backends can start
  config path|show|init|reset|validate
  config set KEY VALUE    e.g. config set input.deviceIndex 1
  run [overrides]         start a headless session until Ctrl+C
"""

from __future__ import annotations

import argparse
import json
import logging
import signal
import sys
import time

from .settings import AppSettings, SettingsError, SettingsService, parse_cli_value

log = logging.getLogger("gesture_studio")


def _service(args) -> SettingsService:
    return SettingsService(args.config)


def _load(args) -> AppSettings:
    return _service(args).load()


# ---- commands --------------------------------------------------------------
def cmd_devices(args) -> int:
    from .capture import probe_devices

    settings = _load(args)
    cfg = settings.input
    if args.backend:
        cfg.backend = args.backend
    print(f"Probing webcams with backend '{cfg.backend}', {cfg.width}x{cfg.height} {cfg.fourcc or ''}...")
    print("(close other programs using the webcam first)\n")
    devices = probe_devices(cfg, max_index=args.max)
    for d in devices:
        marker = "*" if d.index == settings.input.deviceIndex else " "
        print(f" {marker} {d.describe()}")
    print("\n* = configured device. Select another with: studio.py config set input.deviceIndex N")
    return 0


def cmd_outputs(args) -> int:
    from .output import probe_outputs

    print("Checking virtual camera backends (stop OBS's own Virtual Camera first)...\n")
    for backend, ok, detail in probe_outputs():
        print(f"  {backend:<13} {'available' if ok else 'unavailable'}: {detail}")
    print("  window        available: OpenCV preview window (debug, no OBS needed)")
    return 0


def cmd_config(args) -> int:
    service = _service(args)
    action = args.action
    if action == "path":
        print(service.path)
        return 0
    if action == "show":
        settings = service.load()
        origin = "file" if service.exists() else "defaults, file not created yet"
        print(f"# {service.path} ({origin})")
        print(json.dumps(settings.to_dict(), indent=2))
        return 0
    if action == "validate":
        service.load()
        print(f"OK: {service.path}" if service.exists() else f"No file at {service.path}; defaults are valid")
        return 0
    if action == "init":
        if service.exists() and not args.force:
            print(f"{service.path} already exists (use --force to overwrite with defaults)")
            return 1
        print(f"Written {service.save(AppSettings())}")
        return 0
    if action == "reset":
        print(f"Defaults written to {service.save(AppSettings())}")
        return 0
    if action == "set":
        if not args.key or args.value is None:
            print("usage: studio.py config set section.key value")
            return 2
        settings = service.load().with_value(args.key, parse_cli_value(args.value))
        service.save(settings)
        section, key = args.key.split(".")
        print(f"{args.key} = {json.dumps(getattr(getattr(settings, section), key))}  ({service.path})")
        return 0
    return 2


def _apply_overrides(settings: AppSettings, args) -> AppSettings:
    overrides = {
        "input.deviceIndex": args.camera,
        "output.mode": args.mode,
        "output.backend": "window" if args.preview else args.output,
        "output.device": args.device,
    }
    for key, value in overrides.items():
        if value is not None:
            settings = settings.with_value(key, value)
    return settings


def cmd_run(args) -> int:
    from .engine import Engine, StartError

    settings = _apply_overrides(_load(args), args)
    engine = Engine()

    stop_requested = False

    def on_signal(signum, _frame):
        nonlocal stop_requested
        stop_requested = True
        engine.request_stop()  # wake the wait loop; cleanup happens below

    signal.signal(signal.SIGINT, on_signal)
    signal.signal(signal.SIGTERM, on_signal)
    if hasattr(signal, "SIGBREAK"):  # Ctrl+Break / console close on Windows
        signal.signal(signal.SIGBREAK, on_signal)

    try:
        status = engine.start(settings)
    except StartError as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        return 1

    i, o = settings.input, settings.output
    print(
        f"\nGesture Studio engine running\n"
        f"  webcam : index {i.deviceIndex} ({i.backend}) {status.camera_size[0]}x{status.camera_size[1]}"
        f"{' mirrored' if i.mirror else ''}\n"
        f"  output : {status.output_backend} -> {status.output_device}  {o.width}x{o.height} @ {o.fps} fps, "
        f"mode {o.mode}\n"
        f"  detect : up to {settings.detection.fps} fps\n"
        f"Press Ctrl+C to stop."
    )
    for w in status.warnings:
        print(f"  warning: {w}")

    last_print = 0.0
    last_state = None
    try:
        while not engine.wait(0.5):
            st = engine.status()
            now = time.monotonic()
            if st.state != last_state or (args.stats and now - last_print >= args.stats):
                extra = f"  [{st.camera_error}]" if st.camera_error else ""
                print(
                    f"[{st.state}] gesture={st.gesture:<16} capture={st.capture_fps:4.1f} "
                    f"detect={st.detection_fps:4.1f} output={st.output_fps:4.1f} fps{extra}",
                    flush=True,
                )
                last_print, last_state = now, st.state
    finally:
        final = engine.status()
        engine.stop()
    if final.error and not stop_requested:
        print(f"ERROR: {final.error}", file=sys.stderr)
        return 1
    print("Stopped. Webcam and virtual camera released.")
    return 0


# ---- entry point -----------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="studio.py", description="Gesture Studio engine console")
    p.add_argument("--config", help="settings JSON path (default: %%LOCALAPPDATA%%\\GestureStudio\\settings.json)")
    p.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    sub = p.add_subparsers(dest="command", required=True)

    d = sub.add_parser("devices", help="list webcams")
    d.add_argument("--max", type=int, default=5, help="highest index to probe + 1 (default 5)")
    d.add_argument("--backend", choices=("dshow", "msmf", "any"))
    d.set_defaults(func=cmd_devices)

    o = sub.add_parser("outputs", help="check virtual camera backends")
    o.set_defaults(func=cmd_outputs)

    c = sub.add_parser("config", help="show or edit settings")
    c.add_argument("action", choices=("path", "show", "init", "reset", "validate", "set"))
    c.add_argument("key", nargs="?")
    c.add_argument("value", nargs="?")
    c.add_argument("--force", action="store_true")
    c.set_defaults(func=cmd_config)

    r = sub.add_parser("run", help="start a headless session (overrides are not saved)")
    r.add_argument("--camera", type=int, help="webcam index")
    r.add_argument("--mode", choices=("content_only", "webcam_overlay"))
    r.add_argument("--output", choices=("obs", "unitycapture", "window"), help="output backend")
    r.add_argument("--device", help="virtual camera device name (backend specific)")
    r.add_argument("--preview", action="store_true", help="show the output in a window instead of a virtual camera")
    r.add_argument("--stats", type=float, default=0, metavar="SEC", help="print status every SEC seconds")
    r.set_defaults(func=cmd_run)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )
    try:
        return args.func(args)
    except SettingsError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
