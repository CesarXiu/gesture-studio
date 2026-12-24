"""Console tool for the engine (``python studio.py ...``).

  devices                 list webcams (probes indices, opens each briefly)
  outputs                 check which virtual camera backends can start
  config path|show|init|reset|validate
  config set KEY VALUE    e.g. config set input.deviceIndex 1
  library path|show|init  gesture catalog, image library and profiles
  gestures list|enable|disable|rename
  images list|add|remove|rename
  profiles list|show|create|delete|rename|use|bind|unbind|neutral
  packs export|inspect|import|store   gesture packs (.gesturepack)
  run [overrides]         start a headless session until Ctrl+C
"""

from __future__ import annotations

import argparse
import json
import logging
import signal
import sys
import time

from .catalog import NEUTRAL_GESTURE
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
        lib = service.seed(overwrite=True, original=args.original)
        print(f"Library created at {service.path}: {len(lib.gestures)} gestures, {len(lib.images)} images, "
              + (f"profile '{lib.activeProfileId}' active" if lib.activeProfileId else "no profile yet"))
        return 0
    lib = service.load()
    if args.action == "show":
        print(json.dumps(lib.to_dict(), indent=2, ensure_ascii=False))
    return 0


def cmd_gestures(args) -> int:
    service = _library(args)
    a = args.action
    if a == "list":
        lib = service.load()
        active = lib.profile(lib.activeProfileId) if lib.activeProfileId else None
        print(f"{'id':<18} {'on':<4} {'detector':<26} {'samples':<8} image in '{active.id if active else '-'}'   name")
        for g in lib.gestures:
            if g.detector.type == "rule":
                det, n = f"rule:{g.detector.rule}", "-"
            else:
                side = "" if g.detector.handedness == "any" else f" {g.detector.handedness}"
                det = f"examples:{g.detector.hands}h{side} x{g.detector.sensitivity:g}"
                n = str(len(lib.samples_of(g.id)))
            print(f"{g.id:<18} {'yes' if g.enabled else 'no':<4} {det:<26} {n:<8} "
                  f"{(active.bindings.get(g.id, '(neutral)') if active else '-'):<22} {g.name}")
        print(f"\nnegative samples: {len(lib.samples_of(NEUTRAL_GESTURE))}")
        return 0
    if a == "check":
        return _gestures_check(service)
    if a == "test":
        from . import live

        live.test(_load(args), service)
        return 0
    if a == "record-negative":
        from . import live

        live.record(_load(args), service, NEUTRAL_GESTURE, args.count or 20)
        return 0
    _need(args, "gesture")
    gid = args.gesture
    if a == "create":
        g = service.create_gesture(gid, args.name, hands=args.hands, handedness=args.handedness,
                                   sensitivity=args.sensitivity or 1.0)
        print(f"Gesture '{g.id}' created ({g.detector.hands} hand(s)). Next: studio.py gestures record {g.id}")
    elif a == "record":
        from . import live

        live.record(_load(args), service, gid, args.count or 20)
    elif a == "clear-samples":
        n = service.clear_samples(gid)
        print(f"Removed {n} samples of '{gid}'")
    elif a == "delete":
        unbound = service.delete_gesture(gid)
        print(f"Gesture '{gid}' deleted" + (f"; unbound from profiles: {', '.join(unbound)}" if unbound else ""))
    elif a in ("enable", "disable"):
        service.set_gesture_enabled(gid, a == "enable")
        print(f"Gesture '{gid}' {a}d")
    elif a == "rename":
        _need(args, "name")
        service.rename_gesture(gid, args.name)
        print(f"Gesture '{gid}' renamed to '{args.name}'")
    elif a == "sensitivity":
        if args.sensitivity is None:
            raise LibraryError("Missing --sensitivity VALUE (0.5-2, default 1; higher accepts more)")
        service.set_sensitivity(gid, args.sensitivity)
        print(f"Gesture '{gid}' sensitivity = {args.sensitivity:g}")
    return 0


def _gestures_check(service) -> int:
    """Sample counts, automatic thresholds, leave-one-out evaluation (each
    sample classified by a model that did not see it) and collisions."""
    from .examples import MIN_SAMPLES, ExampleClassifier
    from .features import FEATURE_VERSION

    lib = service.load()
    clf = ExampleClassifier.from_library(lib)
    examples = [g for g in lib.gestures if g.detector.type == "examples"]
    if not examples:
        print("No example gestures yet. Create one with: studio.py gestures create ID NAME --hands 1")
        return 0
    outdated = [s for s in lib.samples if s.featureVersion != FEATURE_VERSION]
    loo = clf.leave_one_out()
    models = {m.id: m for m in clf.models}
    print(f"{'gesture':<18} {'samples':<8} {'threshold':<10} {'leave-one-out (ok/wrong/rejected)':<34} notes")
    for g in examples:
        n = len(lib.samples_of(g.id))
        m = models.get(g.id)
        notes = []
        if not g.enabled:
            notes.append("disabled")
        if n < MIN_SAMPLES:
            notes.append(f"record at least {MIN_SAMPLES} samples")
        if not lib.activeProfileId or g.id not in lib.profile(lib.activeProfileId).bindings:
            notes.append("no image in the active profile")
        thr = f"{m.limit:.3f}" if m else "-"
        ok, wrong, rej = loo.get(g.id, (0, 0, 0))
        res = f"{ok}/{wrong}/{rej}" if m else "-"
        print(f"{g.id:<18} {n:<8} {thr:<10} {res:<34} {'; '.join(notes)}")
    print(f"\nnegative samples: {len(lib.samples_of(NEUTRAL_GESTURE))}")
    if outdated:
        print(f"{len(outdated)} samples use an old feature version and are ignored; record them again.")
    collisions = clf.collisions()
    for a, b, frac in collisions:
        print(f"similar: {frac:.0%} of the samples of '{a}' are within the limit of '{b}'. "
              f"If '{a}' activates '{b}' by mistake, record both more distinctly or lower the sensitivity "
              f"of '{b}'.")
    if not collisions and clf.models:
        print("No similar gestures.")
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


def cmd_packs(args) -> int:
    from . import packs

    a = args.action
    try:
        if a == "export":
            _need(args, "target", "file")
            out = packs.export_profile(_library(args), args.target, args.file, name=args.name,
                                       description=args.description or "", author=args.author or "",
                                       version=args.version or "1.0.0", pack_id=args.pack_id)
            info = packs.inspect_pack(out)
            print(f"Pack written: {out} ({info.size / 1e6:.1f} MB, {info.gestures} gestures, "
                  f"{info.images} images, {info.samples} samples)")
        elif a == "inspect":
            _need(args, "target")
            info = packs.inspect_pack(args.target)
            print(f"{info.name} {info.version}  (id {info.id}){'  by ' + info.author if info.author else ''}\n"
                  f"  {info.gestures} gestures ({info.rule_gestures} rule, {info.example_gestures} examples), "
                  f"{info.images} images, {info.samples} samples, {info.size / 1e6:.1f} MB\n"
                  f"  {info.description}")
        elif a == "import":
            _need(args, "target")
            r = packs.import_pack(_library(args), args.target, activate=args.activate)
            print(f"Profile '{r.profile_id}' ({r.profile_name}) added: {r.images_added} new images, "
                  f"{r.images_reused} reused, new gestures: {', '.join(r.gestures_created) or 'none'}")
            for w in r.warnings:
                print(f"  ! {w}")
        elif a == "store":
            _need(args, "target")
            index = packs.build_store(args.target, title=args.name or "", base_url=args.base_url or "")
            print(f"index.json written with {len(index['packs'])} pack(s); previews in previews/. "
                  "Commit and push the folder to publish it.")
    except packs.PackError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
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
        f"  detect : up to {settings.detection.fps} fps at "
        f"{settings.detection.maxWidth or 'full'} px wide, face model {'on' if status.face_tracking else 'off'}\n"
        f"  profile: {status.profile_id} ({status.profile_name})  [{library.path}]\n"
        f"  custom : {status.example_gestures} example gesture(s)\n"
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
                if st.example_gestures and st.match_gesture:
                    extra += f"  closest={st.match_gesture} {st.match_similarity:.0%} ({st.match_reason})"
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
    lb.add_argument("--original", action="store_true",
                    help="init: include the legacy memes/ profile (the 'original' pack) instead of starting empty")
    lb.set_defaults(func=cmd_library)

    g = sub.add_parser(
        "gestures", help="gesture catalog and example-based gestures",
        description=(
            "list | create ID [NAME] [--hands 1|2] [--handedness any|left|right] | record ID [--count N] | "
            "record-negative [--count N] | clear-samples ID | check | test | sensitivity ID --sensitivity X | "
            "enable ID | disable ID | rename ID NAME | delete ID"
        ),
    )
    g.add_argument("action", choices=(
        "list", "create", "record", "record-negative", "clear-samples", "check", "test",
        "sensitivity", "enable", "disable", "rename", "delete",
    ))
    g.add_argument("gesture", nargs="?")
    g.add_argument("name", nargs="?")
    g.add_argument("--hands", type=int, choices=(1, 2), default=1)
    g.add_argument("--handedness", choices=("any", "left", "right"), default="any")
    g.add_argument("--sensitivity", type=float)
    g.add_argument("--count", type=int, help="samples to record (default 20)")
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

    pk = sub.add_parser(
        "packs", help="gesture packs (.gesturepack): share profiles",
        description=(
            "export PROFILE FILE [--name N --author A --version V --description D --id PACK_ID] | inspect FILE | "
            "import FILE [--activate] | store FOLDER [--name TITLE] [--base-url URL]  "
            "(store: FOLDER/packs/*.gesturepack -> writes FOLDER/index.json and FOLDER/previews/)"
        ),
    )
    pk.add_argument("action", choices=("export", "inspect", "import", "store"))
    pk.add_argument("target", nargs="?", help="profile id (export), pack file or store folder")
    pk.add_argument("file", nargs="?", help="output .gesturepack (export)")
    pk.add_argument("--name")
    pk.add_argument("--author")
    pk.add_argument("--version")
    pk.add_argument("--description")
    pk.add_argument("--base-url", dest="base_url")
    pk.add_argument("--id", dest="pack_id", help="export: pack id (default: the id of the pack the profile came from, "
                                               "or one made from the name); keep it to publish updates")
    pk.add_argument("--activate", action="store_true")
    pk.set_defaults(func=cmd_packs)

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
    from .capture import CaptureError

    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )
    try:
        return args.func(args)
    except (SettingsError, LibraryError, CaptureError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
