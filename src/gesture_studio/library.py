"""Gesture catalog, image library and profiles.

Data model (``library.json`` in the user data directory):

  gestures   global catalog of signals the engine can detect
  images     global library of media files, copied into ``media/``
  profiles   named sets of bindings gesture -> image. Inside one profile a
             gesture has at most one image; an image may be reused by any
             number of gestures and profiles (many-to-many overall).
  samples    examples of the ``examples`` gestures (feature vectors, never
             images); samples labelled ``default`` are negative/neutral poses
  activeProfileId   the profile the engine uses

A gesture that has no binding in the active profile (or is disabled) shows
the profile's neutral image, like "no gesture".
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import catalog
from .paths import MEMES, user_data_dir

SCHEMA_VERSION = 1
LIBRARY_FILE = "library.json"
MEDIA_DIR = "media"

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
VIDEO_EXTENSIONS = {".mov", ".mp4", ".webm", ".avi", ".mkv"}
MEDIA_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS
DETECTOR_TYPES = ("rule", "examples")
HANDEDNESS = ("any", "left", "right")

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class LibraryError(Exception):
    def __init__(self, message: str, problems: list[str] | None = None):
        self.problems = problems or []
        super().__init__(message + "".join(f"\n  - {p}" for p in self.problems))


def slugify(text: str) -> str:
    import unicodedata

    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()  # «á» -> «a»
    slug = re.sub(r"[^A-Za-z0-9]+", "-", ascii_text.strip()).strip("-").lower()
    return slug[:64] or "item"


# ---- entities ----------------------------------------------------------------
@dataclass
class Detector:
    type: str = "rule"
    rule: str | None = None        # rule detectors
    hands: int | None = None       # examples: 1 or 2
    handedness: str | None = None  # examples, 1 hand: any | left | right
    sensitivity: float | None = None  # examples: x auto threshold (higher = easier)

    def to_dict(self) -> dict:
        if self.type == "rule":
            return {"type": "rule", "rule": self.rule}
        return {"type": "examples", "hands": self.hands, "handedness": self.handedness,
                "sensitivity": self.sensitivity}


@dataclass
class Sample:
    id: str
    gestureId: str            # an examples gesture, or "default" (negative)
    featureVersion: int
    hands: int
    labels: list[str]         # MediaPipe handedness of each hand
    vector: list[float]
    capturedAt: str


@dataclass
class Gesture:
    id: str
    name: str
    detector: Detector
    enabled: bool = True


@dataclass
class ImageAsset:
    id: str
    name: str
    file: str  # path relative to the media directory

    @property
    def is_video(self) -> bool:
        return Path(self.file).suffix.lower() in VIDEO_EXTENSIONS


@dataclass
class Profile:
    id: str
    name: str
    neutralImageId: str | None = None
    bindings: dict[str, str] = field(default_factory=dict)  # gestureId -> imageId
    pack: dict | None = None  # origin when imported: {"id", "version", "source"}


@dataclass
class ResolvedProfile:
    """What the engine needs from the active profile, with absolute paths."""

    id: str
    name: str
    bindings: dict[str, str]          # enabled gestureId -> imageId
    neutral: str | None               # imageId
    files: dict[str, Path]            # imageId -> absolute file
    rule_to_gesture: dict[str, str]   # rule id -> enabled gestureId

    def image_for(self, gesture_id: str) -> str | None:
        return self.bindings.get(gesture_id)


@dataclass
class Library:
    schemaVersion: int = SCHEMA_VERSION
    activeProfileId: str | None = None
    gestures: list[Gesture] = field(default_factory=list)
    images: list[ImageAsset] = field(default_factory=list)
    profiles: list[Profile] = field(default_factory=list)
    samples: list[Sample] = field(default_factory=list)

    # ---- lookup --------------------------------------------------------------
    def gesture(self, gid: str) -> Gesture:
        for g in self.gestures:
            if g.id == gid:
                return g
        raise LibraryError(f"Unknown gesture '{gid}'")

    def image(self, iid: str) -> ImageAsset:
        for i in self.images:
            if i.id == iid:
                return i
        raise LibraryError(f"Unknown image '{iid}'")

    def profile(self, pid: str) -> Profile:
        for p in self.profiles:
            if p.id == pid:
                return p
        raise LibraryError(f"Unknown profile '{pid}'")

    def image_references(self, iid: str) -> list[str]:
        """Human-readable list of places where an image is used."""
        refs = []
        for p in self.profiles:
            if p.neutralImageId == iid:
                refs.append(f"{p.id}: neutral")
            refs.extend(f"{p.id}: {g}" for g, i in p.bindings.items() if i == iid)
        return refs

    # ---- (de)serialization -----------------------------------------------------
    def samples_of(self, gid: str) -> list[Sample]:
        return [s for s in self.samples if s.gestureId == gid]

    def to_dict(self) -> dict:
        data = asdict(self)
        for g, gd in zip(self.gestures, data["gestures"]):
            gd["detector"] = g.detector.to_dict()
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Library":
        if not isinstance(data, dict):
            raise LibraryError("Library root must be a JSON object")
        try:
            lib = cls(
                schemaVersion=data.get("schemaVersion", SCHEMA_VERSION),
                activeProfileId=data.get("activeProfileId"),
                gestures=[
                    Gesture(
                        id=g["id"],
                        name=g.get("name", g["id"]),
                        detector=Detector(**g.get("detector", {})),
                        enabled=g.get("enabled", True),
                    )
                    for g in data.get("gestures", [])
                ],
                images=[ImageAsset(id=i["id"], name=i.get("name", i["id"]), file=i["file"])
                        for i in data.get("images", [])],
                profiles=[
                    Profile(
                        id=p["id"],
                        name=p.get("name", p["id"]),
                        neutralImageId=p.get("neutralImageId"),
                        bindings=dict(p.get("bindings", {})),
                        pack=p.get("pack"),
                    )
                    for p in data.get("profiles", [])
                ],
                samples=[Sample(**s) for s in data.get("samples", [])],
            )
        except (KeyError, TypeError, AttributeError) as exc:
            raise LibraryError(f"Malformed library entry: {exc!r}") from exc
        return lib

    # ---- validation ----------------------------------------------------------
    def problems(self) -> list[str]:
        p: list[str] = []
        if self.schemaVersion != SCHEMA_VERSION:
            p.append(f"schemaVersion {self.schemaVersion!r} is not supported (expected {SCHEMA_VERSION})")

        def check_ids(kind, items):
            seen = set()
            for item in items:
                if not isinstance(item.id, str) or not _ID_RE.match(item.id):
                    p.append(f"{kind} id {item.id!r} is invalid (letters, digits, '-' or '_', max 64)")
                if item.id in seen:
                    p.append(f"duplicate {kind} id '{item.id}'")
                seen.add(item.id)
                if not isinstance(item.name, str) or not item.name.strip():
                    p.append(f"{kind} '{item.id}' needs a name")
            return seen

        gesture_ids = check_ids("gesture", self.gestures)
        if catalog.NEUTRAL_GESTURE in gesture_ids:
            p.append(f"gesture id '{catalog.NEUTRAL_GESTURE}' is reserved for the neutral state")
        image_ids = check_ids("image", self.images)
        profile_ids = check_ids("profile", self.profiles)

        rules_used = {}
        for g in self.gestures:
            det = g.detector
            if det.type not in DETECTOR_TYPES:
                p.append(f"gesture '{g.id}': detector type must be one of {', '.join(DETECTOR_TYPES)}")
            elif det.type == "examples":
                if det.hands not in (1, 2):
                    p.append(f"gesture '{g.id}': hands must be 1 or 2")
                if det.handedness not in HANDEDNESS or (det.hands == 2 and det.handedness != "any"):
                    p.append(f"gesture '{g.id}': handedness must be any/left/right (any for two hands)")
                if (isinstance(det.sensitivity, bool) or not isinstance(det.sensitivity, (int, float))
                        or not 0.5 <= det.sensitivity <= 2):
                    p.append(f"gesture '{g.id}': sensitivity must be a number between 0.5 and 2")
            elif g.detector.rule not in catalog.RULE_IDS:
                p.append(f"gesture '{g.id}': unknown rule {g.detector.rule!r}")
            elif g.detector.rule in rules_used:
                p.append(f"gestures '{rules_used[g.detector.rule]}' and '{g.id}' use the same rule")
            else:
                rules_used[g.detector.rule] = g.id
            if not isinstance(g.enabled, bool):
                p.append(f"gesture '{g.id}': enabled must be true or false")

        for i in self.images:
            rel = Path(i.file) if isinstance(i.file, str) else None
            if rel is None or rel.is_absolute() or ".." in rel.parts or not i.file.strip():
                p.append(f"image '{i.id}': file must be a relative path inside the media folder")
            elif rel.suffix.lower() not in MEDIA_EXTENSIONS:
                p.append(f"image '{i.id}': unsupported file type '{rel.suffix}'")

        for prof in self.profiles:
            if prof.pack is not None and not (
                isinstance(prof.pack, dict) and all(isinstance(v, str) for v in prof.pack.values())
            ):
                p.append(f"profile '{prof.id}': pack must be an object of strings or null")
            if prof.neutralImageId is not None and prof.neutralImageId not in image_ids:
                p.append(f"profile '{prof.id}': neutral image '{prof.neutralImageId}' does not exist")
            if not isinstance(prof.bindings, dict):
                p.append(f"profile '{prof.id}': bindings must be an object gestureId -> imageId")
                continue
            for gid, iid in prof.bindings.items():
                if gid not in gesture_ids:
                    p.append(f"profile '{prof.id}': gesture '{gid}' does not exist")
                if iid not in image_ids:
                    p.append(f"profile '{prof.id}': image '{iid}' (for '{gid}') does not exist")

        from .examples import expected_dim  # local import: examples imports numpy only
        from .features import FEATURE_VERSION

        examples = {g.id: g for g in self.gestures if g.detector.type == "examples"}
        sample_ids = set()
        for smp in self.samples:
            if smp.id in sample_ids:
                p.append(f"duplicate sample id '{smp.id}'")
            sample_ids.add(smp.id)
            if smp.gestureId != catalog.NEUTRAL_GESTURE and smp.gestureId not in examples:
                p.append(f"sample '{smp.id}': gesture '{smp.gestureId}' is not an examples gesture")
                continue
            if smp.hands not in (1, 2):
                p.append(f"sample '{smp.id}': hands must be 1 or 2")
                continue
            g = examples.get(smp.gestureId)
            if g is not None and g.detector.hands != smp.hands:
                p.append(f"sample '{smp.id}': has {smp.hands} hand(s), gesture '{g.id}' needs {g.detector.hands}")
            if not isinstance(smp.vector, list) or (
                smp.featureVersion == FEATURE_VERSION and len(smp.vector) != expected_dim(smp.hands)
            ):
                p.append(f"sample '{smp.id}': feature vector has the wrong size")

        if self.activeProfileId is not None and self.activeProfileId not in profile_ids:
            p.append(f"active profile '{self.activeProfileId}' does not exist")
        return p

    def validate(self) -> "Library":
        problems = self.problems()
        if problems:
            raise LibraryError("Invalid library", problems)
        return self


class LibraryService:
    """Load/save ``library.json`` atomically and manage the media folder.

    Every mutating method loads the current file, applies the change,
    validates and saves, so several processes (console, running engine,
    future UI) always see a consistent file."""

    def __init__(self, data_dir: str | os.PathLike | None = None):
        self.data_dir = Path(data_dir) if data_dir else user_data_dir()
        self.path = self.data_dir / LIBRARY_FILE
        self.media_dir = self.data_dir / MEDIA_DIR

    # ---- persistence -----------------------------------------------------------
    def exists(self) -> bool:
        return self.path.is_file()

    def mtime(self) -> float | None:
        try:
            return self.path.stat().st_mtime_ns
        except OSError:
            return None

    def load(self, create: bool = True) -> Library:
        """Load the library; if it does not exist yet, seed it (default)."""
        if not self.path.exists():
            if not create:
                raise LibraryError(f"No library at {self.path} (run 'studio.py library init')")
            return self.seed()
        try:
            data = json.loads(self.path.read_text(encoding="utf-8-sig"))
        except OSError as exc:
            raise LibraryError(f"Could not read {self.path}: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise LibraryError(
                f"{self.path} is not valid JSON (line {exc.lineno}, column {exc.colno}): {exc.msg}"
            ) from exc
        lib = Library.from_dict(data)
        for prof in lib.profiles:  # libraries created before packs existed
            if prof.id == catalog.ORIGINAL_PROFILE_ID and prof.pack is None:
                prof.pack = dict(catalog.ORIGINAL_PACK)
        retired = {g.id for g in lib.gestures if g.detector.type == "rule" and g.detector.rule in catalog.RETIRED_RULES}
        if retired:  # in memory only; written with the next change
            lib.gestures = [g for g in lib.gestures if g.id not in retired]
            for prof in lib.profiles:
                prof.bindings = {gid: iid for gid, iid in prof.bindings.items() if gid not in retired}
        problems = lib.problems()
        if problems:
            raise LibraryError(f"Invalid library in {self.path}", problems)
        return lib

    def save(self, lib: Library) -> Path:
        lib.validate()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(lib.to_dict(), indent=2, ensure_ascii=False) + "\n"
        fd, tmp = tempfile.mkstemp(prefix=".library-", suffix=".tmp", dir=self.data_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        return self.path

    def seed(self, overwrite: bool = False, original: bool = False) -> Library:
        """Create a new library: only the built-in gestures, no profile
        (profiles come from packs or are created by the user). With
        ``original``, also copy ``memes/`` and the original mapping, as the
        "original" pack of the store."""
        if self.path.exists() and not overwrite:
            raise LibraryError(f"{self.path} already exists")
        self.media_dir.mkdir(parents=True, exist_ok=True)
        gestures = [Gesture(gid, name, Detector("rule", rule)) for gid, name, rule in catalog.BUILTIN_GESTURES]
        if not original:
            lib = Library(gestures=gestures)  # no profile until a pack is installed or one is created
            self.save(lib)
            return lib
        images = []
        missing = []
        for iid, name, source in catalog.SEED_IMAGES:
            src = MEMES / source
            if not src.is_file():
                missing.append(str(src))
                continue
            target = f"{iid}{src.suffix.lower()}"
            shutil.copy2(src, self.media_dir / target)
            images.append(ImageAsset(iid, name, target))
        if missing:
            raise LibraryError("Seed media files are missing", missing)
        lib = Library(
            activeProfileId=catalog.ORIGINAL_PROFILE_ID,
            gestures=gestures,
            images=images,
            profiles=[
                Profile(
                    catalog.ORIGINAL_PROFILE_ID,
                    catalog.ORIGINAL_PROFILE_NAME,
                    catalog.ORIGINAL_NEUTRAL_IMAGE,
                    dict(catalog.ORIGINAL_BINDINGS),
                    dict(catalog.ORIGINAL_PACK),
                )
            ],
        )
        self.save(lib)
        return lib

    def _mutate(self, fn):
        lib = self.load()
        result = fn(lib)
        self.save(lib)
        return result

    # ---- engine view -----------------------------------------------------------
    def resolve(self, lib: Library, profile_id: str | None = None) -> ResolvedProfile:
        """Resolve a profile (default: the active one) into absolute files,
        checking that every file it uses exists."""
        enabled = {g.id: g for g in lib.gestures if g.enabled}
        rules = {g.detector.rule: g.id for g in enabled.values() if g.detector.type == "rule"}
        if not (profile_id or lib.activeProfileId):  # no profile yet: neutral output only
            return ResolvedProfile("", "", {}, None, {}, rules)
        prof = lib.profile(profile_id or lib.activeProfileId)
        enabled = {g.id: g for g in lib.gestures if g.enabled}
        bindings = {gid: iid for gid, iid in prof.bindings.items() if gid in enabled}
        used = set(bindings.values()) | ({prof.neutralImageId} if prof.neutralImageId else set())
        files, missing = {}, []
        for iid in used:
            path = self.media_dir / lib.image(iid).file
            if not path.is_file():
                missing.append(f"{iid}: {path}")
            files[iid] = path
        if missing:
            raise LibraryError(f"Profile '{prof.id}' uses missing media files", missing)
        return ResolvedProfile(
            id=prof.id,
            name=prof.name,
            bindings=bindings,
            neutral=prof.neutralImageId,
            files=files,
            rule_to_gesture=rules,
        )

    # ---- images ----------------------------------------------------------------
    def add_image(self, source: str | os.PathLike, image_id: str | None = None, name: str | None = None) -> ImageAsset:
        src = Path(source)
        if not src.is_file():
            raise LibraryError(f"File not found: {src}")
        ext = src.suffix.lower()
        if ext not in MEDIA_EXTENSIONS:
            raise LibraryError(f"Unsupported file type '{ext}' (use {', '.join(sorted(MEDIA_EXTENSIONS))})")
        self._check_readable(src)

        def apply(lib: Library):
            iid = image_id or self._unique_id(slugify(src.stem), {i.id for i in lib.images})
            if any(i.id == iid for i in lib.images):
                raise LibraryError(f"Image '{iid}' already exists")
            target = f"{iid}{ext}"
            self.media_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, self.media_dir / target)
            asset = ImageAsset(iid, name or src.stem.strip(), target)
            lib.images.append(asset)
            return asset

        return self._mutate(apply)

    def remove_image(self, image_id: str, force: bool = False) -> list[str]:
        """Remove an image. Refuses while it is used unless ``force``, which
        also removes those bindings / neutral references."""

        def apply(lib: Library):
            asset = lib.image(image_id)
            refs = lib.image_references(image_id)
            if refs and not force:
                raise LibraryError(f"Image '{image_id}' is still used (use --force to unbind it)", refs)
            for p in lib.profiles:
                if p.neutralImageId == image_id:
                    p.neutralImageId = None
                p.bindings = {g: i for g, i in p.bindings.items() if i != image_id}
            lib.images.remove(asset)
            return refs, asset.file

        refs, file = self._mutate(apply)
        try:
            (self.media_dir / file).unlink()
        except OSError:
            pass
        return refs

    def rename_image(self, image_id: str, name: str):
        self._mutate(lambda lib: setattr(lib.image(image_id), "name", name))

    # ---- gestures ----------------------------------------------------------------
    def set_gesture_enabled(self, gesture_id: str, enabled: bool):
        self._mutate(lambda lib: setattr(lib.gesture(gesture_id), "enabled", enabled))

    def rename_gesture(self, gesture_id: str, name: str):
        self._mutate(lambda lib: setattr(lib.gesture(gesture_id), "name", name))

    def create_gesture(self, gesture_id: str, name: str | None = None, hands: int = 1,
                       handedness: str = "any", sensitivity: float = 1.0) -> Gesture:
        """Create a gesture recognized by examples (record samples next)."""
        def apply(lib: Library):
            if any(g.id == gesture_id for g in lib.gestures):
                raise LibraryError(f"Gesture '{gesture_id}' already exists")
            g = Gesture(gesture_id, name or gesture_id,
                        Detector("examples", hands=hands, handedness=handedness, sensitivity=float(sensitivity)))
            lib.gestures.append(g)
            return g

        return self._mutate(apply)

    def delete_gesture(self, gesture_id: str) -> list[str]:
        """Delete an examples gesture with its samples and bindings. Rule
        gestures are built in: disable them instead."""
        def apply(lib: Library):
            g = lib.gesture(gesture_id)
            if g.detector.type == "rule":
                raise LibraryError(f"'{gesture_id}' is a built-in rule gesture; disable it instead")
            lib.gestures.remove(g)
            lib.samples = [s for s in lib.samples if s.gestureId != gesture_id]
            unbound = []
            for p in lib.profiles:
                if p.bindings.pop(gesture_id, None) is not None:
                    unbound.append(p.id)
            return unbound

        return self._mutate(apply)

    def set_sensitivity(self, gesture_id: str, sensitivity: float):
        def apply(lib: Library):
            g = lib.gesture(gesture_id)
            if g.detector.type != "examples":
                raise LibraryError(f"'{gesture_id}' is a rule gesture; sensitivity applies to example gestures")
            g.detector.sensitivity = float(sensitivity)

        self._mutate(apply)

    def add_samples(self, gesture_id: str, samples: list[Sample]) -> int:
        """Append samples (``gesture_id`` may be ``default`` for negatives).
        Returns the gesture's total sample count."""
        def apply(lib: Library):
            if gesture_id != catalog.NEUTRAL_GESTURE:
                g = lib.gesture(gesture_id)
                if g.detector.type != "examples":
                    raise LibraryError(f"'{gesture_id}' is a rule gesture; only example gestures take samples")
            taken = {s.id for s in lib.samples}
            for smp in samples:
                smp.gestureId = gesture_id
                smp.id = self._unique_id(smp.id, taken)
                taken.add(smp.id)
                lib.samples.append(smp)
            return len(lib.samples_of(gesture_id))

        return self._mutate(apply)

    def clear_samples(self, gesture_id: str) -> int:
        def apply(lib: Library):
            if gesture_id != catalog.NEUTRAL_GESTURE:
                lib.gesture(gesture_id)
            before = len(lib.samples)
            lib.samples = [s for s in lib.samples if s.gestureId != gesture_id]
            return before - len(lib.samples)

        return self._mutate(apply)

    # ---- profiles ----------------------------------------------------------------
    def create_profile(self, profile_id: str, name: str | None = None, copy_from: str | None = None) -> Profile:
        def apply(lib: Library):
            if any(p.id == profile_id for p in lib.profiles):
                raise LibraryError(f"Profile '{profile_id}' already exists")
            if copy_from:
                src = lib.profile(copy_from)
                prof = Profile(profile_id, name or profile_id, src.neutralImageId, copy.deepcopy(src.bindings))
            else:
                prof = Profile(profile_id, name or profile_id)
            lib.profiles.append(prof)
            if lib.activeProfileId is None:  # the first profile becomes the active one
                lib.activeProfileId = profile_id
            return prof

        return self._mutate(apply)

    def delete_profile(self, profile_id: str):
        def apply(lib: Library):
            prof = lib.profile(profile_id)
            if lib.activeProfileId == profile_id:
                raise LibraryError(f"Profile '{profile_id}' is active; activate another one first")
            lib.profiles.remove(prof)

        self._mutate(apply)

    def rename_profile(self, profile_id: str, name: str):
        self._mutate(lambda lib: setattr(lib.profile(profile_id), "name", name))

    def set_active_profile(self, profile_id: str):
        def apply(lib: Library):
            lib.profile(profile_id)
            lib.activeProfileId = profile_id

        self._mutate(apply)

    def bind(self, profile_id: str, gesture_id: str, image_id: str):
        """Set the image of a gesture in a profile (replaces any previous one)."""
        def apply(lib: Library):
            lib.gesture(gesture_id)
            lib.image(image_id)
            lib.profile(profile_id).bindings[gesture_id] = image_id

        self._mutate(apply)

    def unbind(self, profile_id: str, gesture_id: str):
        def apply(lib: Library):
            prof = lib.profile(profile_id)
            if gesture_id not in prof.bindings:
                raise LibraryError(f"Gesture '{gesture_id}' has no image in profile '{profile_id}'")
            del prof.bindings[gesture_id]

        self._mutate(apply)

    def set_neutral(self, profile_id: str, image_id: str | None):
        def apply(lib: Library):
            if image_id is not None:
                lib.image(image_id)
            lib.profile(profile_id).neutralImageId = image_id

        self._mutate(apply)

    # ---- helpers -----------------------------------------------------------------
    @staticmethod
    def _unique_id(base: str, taken: set[str]) -> str:
        candidate, n = base, 2
        while candidate in taken:
            candidate = f"{base}-{n}"
            n += 1
        return candidate

    @staticmethod
    def _check_readable(path: Path):
        import cv2

        if path.suffix.lower() in VIDEO_EXTENSIONS:
            cap = cv2.VideoCapture(str(path))
            ok = cap.isOpened() and cap.read()[0]
            cap.release()
        else:
            data = path.read_bytes()
            import numpy as np

            ok = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED) is not None
        if not ok:
            raise LibraryError(f"Cannot decode media file: {path}")
