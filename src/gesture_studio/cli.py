"""Console tool for the engine (``python studio.py ...``).

  devices                 list webcams (probes indices, opens each briefly)
  outputs                 check which virtual camera backends can start
  config path|show|init|reset|validate
  config set KEY VALUE    e.g. config set input.deviceIndex 1
  library path|show|init  gesture catalog, image library and profiles
  gestures list|enable|disable|rename
  images list|add|remove|rename
  profiles list|show|create|delete|rename|use|bind|unbind|neutral
  run [overrides]         start a headless session until Ctrl+C
"""

from __future__ import annotations

import argparse
import json
import logging
import signal
import sys
import time

from .library import LibraryError, LibraryService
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


def _library(args) -> LibraryService:
    return LibraryService(args.data_dir)


def _need(args, *names):
    missing = [n for n in names if getattr(args, n, None) in (None, "")]
    if missing:
        raise LibraryError(f"Missing argument(s): {', '.join(missing)}")


def cmd_library(args) -> int:
    service = _library(args)
    if args.action == "path":
        print(service.path)
        print(service.media_dir)
        return 0
    if args.action == "init":
        if service.exists() and not args.force:
            print(f"{service.path} already exists (use --force to recreate it from the built-in catalog)")
            return 1
        lib = service.seed(overwrite=True)
        print(f"Library created at {service.path}: {len(lib.gestures)} gestures, {len(lib.images)} images, "
              f"profile '{lib.activeProfileId}' active")
        return 0
    lib = service.load()
    if args.action == "show":
        print(json.dumps(lib.to_dict(), indent=2, ensure_ascii=False))
    return 0


def cmd_gestures(args) -> int:
    service = _library(args)
    if args.action == "list":
        lib = service.load()
        active = lib.profile(lib.activeProfileId)
        print(f"{'id':<18} {'enabled':<8} {'detector':<22} image in '{active.id}'  name")
        for g in lib.gestures:
            det = f"{g.detector.type}:{g.detector.rule}" if g.detector.type == "rule" else g.detector.type
            print(f"{g.id:<18} {'yes' if g.enabled else 'no':<8} {det:<22} "
                  f"{active.bindings.get(g.id, '(neutral)'):<{len(active.id) + 12}}  {g.name}")
        return 0
    _need(args, "gesture")
    if args.action in ("enable", "disable"):
        service.set_gesture_enabled(args.gesture, args.action == "enable")
        print(f"Gesture '{args.gesture}' {args.action}d")
    elif args.action == "rename":
        _need(args, "name")
        service.rename_gesture(args.gesture, args.name)
        print(f"Gesture '{args.gesture}' renamed to '{args.name}'")
    return 0


def cmd_images(args) -> int:
    service = _library(args)
    if args.action == "list":
        lib = service.load()
        print(f"{'id':<24} {'file':<30} used by / name")
        for i in lib.images:
            refs = lib.image_references(i.id)
            print(f"{i.id:<24} {i.file:<30} {', '.join(refs) or '-'}  ({i.name})")
        print(f"\nmedia folder: {service.media_dir}")
        return 0
    if args.action == "add":
        _need(args, "target")
        asset = service.add_image(args.target, image_id=args.id, name=args.name)
        print(f"Image '{asset.id}' added ({service.media_dir / asset.file})")
    elif args.action == "remove":
        _need(args, "target")
        refs = service.remove_image(args.target, force=args.force)
        print(f"Image '{args.target}' removed" + (f"; unbound from: {', '.join(refs)}" if refs else ""))
    elif args.action == "rename":
        _need(args, "target", "name")
        service.rename_image(args.target, args.name)
        print(f"Image '{args.target}' renamed to '{args.name}'")
    return 0


def cmd_profiles(args) -> int:
    service = _library(args)
    a = args.action
    if a == "list":
        lib = service.load()
        for prof in lib.profiles:
            mark = "*" if prof.id == lib.activeProfileId else " "
            print(f" {mark} {prof.id:<20} {len(prof.bindings):>2} gestures  neutral={prof.neutralImageId or '-'}  "
                  f"({prof.name})")
        print("\n* = active profile")
        return 0
    _need(args, "profile")
    if a == "show":
        lib = service.load()
        prof = lib.profile(args.profile)
        active = " (active)" if prof.id == lib.activeProfileId else ""
        print(f"{prof.id}: {prof.name}{active}\n  neutral -> {prof.neutralImageId or '(background color)'}")
        for g in lib.gestures:
            state = "" if g.enabled else "  [gesture disabled]"
            print(f"  {g.id:<18} -> {prof.bindings.get(g.id, '(neutral)')}{state}")
    elif a == "create":
        prof = service.create_profile(args.profile, name=args.name, copy_from=args.copy_from)
        print(f"Profile '{prof.id}' created with {len(prof.bindings)} bindings")
    elif a == "delete":
        service.delete_profile(args.profile)
        print(f"Profile '{args.profile}' deleted")
    elif a == "rename":
        name = args.name or args.gesture
        if not name:
            raise LibraryError("Missing argument(s): name")
        service.rename_profile(args.profile, name)
        print(f"Profile '{args.profile}' renamed to '{name}'")
    elif a == "use":
        service.resolve(service.load(), args.profile)  # report missing media before activating
        service.set_active_profile(args.profile)
        print(f"Active profile: '{args.profile}' (a running engine applies it within ~1 s)")
    elif a == "bind":
        _need(args, "gesture", "image")
        service.bind(args.profile, args.gesture, args.image)
        print(f"{args.profile}: {args.gesture} -> {args.image}")
    elif a == "unbind":
        _need(args, "gesture")
        service.unbind(args.profile, args.gesture)
        print(f"{args.profile}: {args.gesture} -> (neutral)")
    elif a == "neutral":
        _need(args, "gesture")  # positional slot holds the image id or 'none'
        image = None if args.gesture.lower() == "none" else args.gesture
        service.set_neutral(args.profile, image)
        print(f"{args.profile}: neutral -> {image or '(background color)'}")
    return 0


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
    library = _library(args)
    if args.profile:
        library.set_active_profile(args.profile)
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
        status = engine.start(settings, library)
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
        f"  profile: {status.profile_id} ({status.profile_name})  [{library.path}]\n"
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
            key = (st.state, st.profile_id, st.library_error)
            if key != last_state or (args.stats and now - last_print >= args.stats):
                extra = f"  [{st.camera_error}]" if st.camera_error else ""
                if st.library_error:
                    extra += f"  [{st.library_error}]"
                print(
                    f"[{st.state}] profile={st.profile_id} gesture={st.gesture:<16} image={st.image_id or '-':<20} "
                    f"capture={st.capture_fps:4.1f} detect={st.detection_fps:4.1f} output={st.output_fps:4.1f} fps"
                    f"{extra}",
                    flush=True,
                )
                last_print, last_state = now, key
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
    p.add_argument("--data-dir", help="library/media folder (default: %%LOCALAPPDATA%%\\GestureStudio)")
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

    lb = sub.add_parser("library", help="gesture/image/profile library (library.json)")
    lb.add_argument("action", choices=("path", "show", "init"))
    lb.add_argument("--force", action="store_true", help="init: recreate from the built-in catalog")
    lb.set_defaults(func=cmd_library)

    g = sub.add_parser("gestures", help="gesture catalog")
    g.add_argument("action", choices=("list", "enable", "disable", "rename"))
    g.add_argument("gesture", nargs="?")
    g.add_argument("name", nargs="?")
    g.set_defaults(func=cmd_gestures)

    im = sub.add_parser("images", help="image library",
                        description="add FILE [NAME] [--id ID] | remove ID [--force] | rename ID NAME")
    im.add_argument("action", choices=("list", "add", "remove", "rename"))
    im.add_argument("target", nargs="?", help="file (add) or image id")
    im.add_argument("name", nargs="?", help="display name (add/rename)")
    im.add_argument("--id", help="add: image id (default: from file name)")
    im.add_argument("--force", action="store_true", help="remove: also unbind it from every profile")
    im.set_defaults(func=cmd_images)

    pr = sub.add_parser(
        "profiles", help="profiles: gesture -> image bindings",
        description=(
            "list | show P | create P [--name N] [--copy-from Q] | delete P | rename P NAME | use P | "
            "bind P GESTURE IMAGE | unbind P GESTURE | neutral P IMAGE|none"
        ),
    )
    pr.add_argument("action", choices=("list", "show", "create", "delete", "rename", "use", "bind", "unbind", "neutral"))
    pr.add_argument("profile", nargs="?")
    pr.add_argument("gesture", nargs="?", help="gesture id (bind/unbind), image id (neutral) or name (rename)")
    pr.add_argument("image", nargs="?")
    pr.add_argument("--name")
    pr.add_argument("--copy-from", dest="copy_from")
    pr.set_defaults(func=cmd_profiles)

    r = sub.add_parser("run", help="start a headless session (overrides are not saved)")
    r.add_argument("--camera", type=int, help="webcam index")
    r.add_argument("--mode", choices=("content_only", "webcam_overlay"))
    r.add_argument("--output", choices=("obs", "unitycapture", "window"), help="output backend")
    r.add_argument("--device", help="virtual camera device name (backend specific)")
    r.add_argument("--preview", action="store_true", help="show the output in a window instead of a virtual camera")
    r.add_argument("--profile", help="activate this profile before starting (saved)")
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
    except (SettingsError, LibraryError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
