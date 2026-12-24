"""Gesture packs (``.gesturepack``): share a profile with its gestures,
samples and media.

A pack is a ZIP file with this layout (nothing else is accepted)::

    manifest.json        metadata + gestures, images, samples, profile
    preview.jpg          optional thumbnail (the neutral image)
    media/<file>         images and videos used by the profile

``manifest.json``::

    {"format": "gesturepack", "formatVersion": 1,
     "id": "memes-gatos", "name": "...", "description": "...",
     "author": "...", "version": "1.0.0", "createdAt": "...",
     "app": "Gesture Studio 0.1.0", "featureVersion": 1,
     "profile":  {"neutralImage": "img-id" | null, "bindings": {"gesture-id": "img-id"}},
     "gestures": [{"id", "name", "detector": {...}}],   # rule or examples
     "images":   [{"id", "name", "file": "media/x.png", "sha256": "..."}],
     "samples":  [{"gesture", "hands", "labels", "vector", "featureVersion"}]}

Only data travels in a pack: no paths of the author's machine, no settings,
no code. Samples are hand-landmark feature vectors, never images. Importing
always creates a new profile; example gestures get new ids if needed, rule
gestures map to the local gesture with the same rule, and media identical
to a file already in the library is reused instead of copied.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from . import __version__, catalog
from .library import (
    DETECTOR_TYPES, HANDEDNESS, MEDIA_EXTENSIONS, VIDEO_EXTENSIONS, Detector, Gesture, ImageAsset,
    Library, LibraryError, LibraryService, Profile, Sample, slugify,
)

FORMAT = "gesturepack"
FORMAT_VERSION = 1
EXTENSION = ".gesturepack"

# limits checked before anything is extracted
MAX_ENTRIES = 300
MAX_MANIFEST_BYTES = 8 * 1024 * 1024
MAX_FILE_BYTES = 200 * 1024 * 1024
MAX_TOTAL_BYTES = 600 * 1024 * 1024
MAX_RATIO = 200          # uncompressed / compressed, for entries above 1 MB
MAX_TEXT = 2000          # description length
PREVIEW_NAMES = ("preview.jpg", "preview.png", "preview.webp")
_MEDIA_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ -]{0,120}$")
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class PackError(Exception):
    def __init__(self, message: str, problems: list[str] | None = None):
        self.problems = problems or []
        super().__init__(message + "".join(f"\n  - {p}" for p in self.problems))


@dataclass
class PackInfo:
    """What a pack contains, read from its manifest (no media extracted)."""

    id: str
    name: str
    description: str
    author: str
    version: str
    gestures: int
    rule_gestures: int
    example_gestures: int
    images: int
    samples: int
    size: int
    manifest: dict = field(repr=False, default_factory=dict)


@dataclass
class ImportResult:
    profile_id: str
    profile_name: str
    gestures_created: list[str]
    images_added: int
    images_reused: int
    warnings: list[str]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---- export ------------------------------------------------------------------
def export_profile(service: LibraryService, profile_id: str, dest: str | os.PathLike, *,
                   name: str | None = None, description: str = "", author: str = "",
                   version: str = "1.0.0", pack_id: str | None = None) -> Path:
    """Write ``profile_id`` as a ``.gesturepack`` at ``dest`` (atomically)."""
    from .features import FEATURE_VERSION

    lib = service.load()
    prof = lib.profile(profile_id)
    if pack_id is None and prof.pack and prof.pack.get("id"):
        pack_id = prof.pack["id"]  # re-publishing a pack keeps its identity
    if pack_id is not None and not _ID_RE.match(pack_id):
        raise PackError("id del paquete no válido (letras, números, '-' o '_', máximo 64)")
    dest = Path(dest)
    if dest.suffix.lower() != EXTENSION:
        dest = dest.with_suffix(EXTENSION)
    name = (name or prof.name).strip()
    _check_meta(name, description, author, version)

    gestures, samples = [], []
    for gid in prof.bindings:
        g = lib.gesture(gid)
        gestures.append({"id": g.id, "name": g.name, "detector": g.detector.to_dict()})
        if g.detector.type == "examples":
            samples += [{"gesture": g.id, "hands": s.hands, "labels": list(s.labels),
                         "vector": list(s.vector), "featureVersion": s.featureVersion}
                        for s in lib.samples_of(g.id)]
    used = list(dict.fromkeys(list(prof.bindings.values()) + ([prof.neutralImageId] if prof.neutralImageId else [])))
    images, files = [], {}
    for iid in used:
        asset = lib.image(iid)
        src = service.media_dir / asset.file
        if not src.is_file():
            raise PackError(f"Falta el archivo de la imagen «{asset.name}»: {src}")
        arc = f"media/{iid}{src.suffix.lower()}"
        files[arc] = src
        images.append({"id": iid, "name": asset.name, "file": arc, "sha256": sha256_file(src)})

    manifest = {
        "format": FORMAT, "formatVersion": FORMAT_VERSION,
        "id": pack_id or slugify(name), "name": name, "description": description.strip(),
        "author": author.strip(), "version": version.strip(),
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "app": f"Gesture Studio {__version__}", "featureVersion": FEATURE_VERSION,
        "profile": {"neutralImage": prof.neutralImageId, "bindings": dict(prof.bindings)},
        "gestures": gestures, "images": images, "samples": samples,
    }
    preview = _preview_jpeg(service.media_dir / lib.image(prof.neutralImageId).file) if prof.neutralImageId else None

    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".pack-", suffix=".tmp", dir=dest.parent)
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w") as zf:
            zf.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False),
                        compress_type=zipfile.ZIP_DEFLATED)
            if preview:
                zf.writestr("preview.jpg", preview, compress_type=zipfile.ZIP_STORED)
            for arc, src in files.items():  # media is already compressed
                zf.write(src, arc, compress_type=zipfile.ZIP_STORED)
        os.replace(tmp, dest)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return dest


def _preview_jpeg(path: Path, side: int = 320) -> bytes | None:
    import cv2
    import numpy as np

    if path.suffix.lower() in VIDEO_EXTENSIONS:
        cap = cv2.VideoCapture(str(path))
        ok, img = cap.read()
        cap.release()
        if not ok:
            return None
    else:
        img = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_UNCHANGED)
        if img is None:
            return None
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    elif img.shape[2] == 4:  # flatten transparency on the app background colour
        alpha = img[:, :, 3:4] / 255.0
        img = (img[:, :, :3] * alpha + np.array([39, 15, 17]) * (1 - alpha)).astype(np.uint8)
    h, w = img.shape[:2]
    scale = min(1.0, side / max(h, w))
    if scale < 1:
        img = cv2.resize(img, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return buf.tobytes() if ok else None


def _check_meta(name, description, author, version):
    problems = []
    if not isinstance(name, str) or not name.strip() or len(name) > 80:
        problems.append("el nombre es obligatorio (máximo 80 caracteres)")
    if not isinstance(description, str) or len(description) > MAX_TEXT:
        problems.append(f"la descripción admite hasta {MAX_TEXT} caracteres")
    if not isinstance(author, str) or len(author) > 80:
        problems.append("el autor admite hasta 80 caracteres")
    if not isinstance(version, str) or not version.strip() or len(version) > 32:
        problems.append("la versión es obligatoria (máximo 32 caracteres, por ejemplo 1.0.0)")
    if problems:
        raise PackError("Datos del paquete no válidos", problems)


# ---- reading / validation -------------------------------------------------------
def _open_checked(path: Path) -> tuple[zipfile.ZipFile, dict, dict[str, zipfile.ZipInfo]]:
    """Open a pack, check the ZIP structure and limits, parse the manifest.
    Returns the open ZipFile, the manifest and the media entries by name."""
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise PackError(f"No es un paquete válido (ZIP dañado o ilegible): {exc}") from exc
    try:
        infos = zf.infolist()
        if len(infos) > MAX_ENTRIES:
            raise PackError(f"El paquete tiene demasiados archivos ({len(infos)}; máximo {MAX_ENTRIES})")
        media: dict[str, zipfile.ZipInfo] = {}
        problems, total, manifest_info = [], 0, None
        for info in infos:
            name = info.filename
            if info.is_dir():
                if name.rstrip("/") not in ("media",):
                    problems.append(f"carpeta no permitida: {name}")
                continue
            pure = PurePosixPath(name)
            if "\\" in name or pure.is_absolute() or ".." in pure.parts or ":" in name:
                problems.append(f"ruta no permitida: {name}")
                continue
            if info.flag_bits & 0x1:
                problems.append(f"archivo cifrado: {name}")
                continue
            if info.file_size > MAX_FILE_BYTES:
                problems.append(f"archivo demasiado grande: {name}")
            if info.file_size > 1 << 20 and info.compress_size and info.file_size / info.compress_size > MAX_RATIO:
                problems.append(f"compresión sospechosa: {name}")
            total += info.file_size
            if name == "manifest.json":
                manifest_info = info
            elif name in PREVIEW_NAMES:
                pass
            elif len(pure.parts) == 2 and pure.parts[0] == "media" and _MEDIA_NAME_RE.match(pure.name) \
                    and pure.suffix.lower() in MEDIA_EXTENSIONS:
                media[name] = info
            else:
                problems.append(f"archivo no permitido: {name}")
        if total > MAX_TOTAL_BYTES:
            problems.append(f"el contenido descomprimido supera {MAX_TOTAL_BYTES // (1024 * 1024)} MB")
        if manifest_info is None:
            problems.append("falta manifest.json")
        elif manifest_info.file_size > MAX_MANIFEST_BYTES:
            problems.append("manifest.json es demasiado grande")
        if problems:
            raise PackError("El paquete no es válido", problems)
        try:
            manifest = json.loads(zf.read("manifest.json").decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PackError(f"manifest.json no es JSON válido: {exc}") from exc
        _check_manifest(manifest, media)
        return zf, manifest, media
    except BaseException:
        zf.close()
        raise


def _check_manifest(m, media: dict[str, zipfile.ZipInfo]):
    from .examples import expected_dim
    from .features import FEATURE_VERSION

    if not isinstance(m, dict) or m.get("format") != FORMAT:
        raise PackError("El archivo no es un paquete de Gesture Studio (format ≠ gesturepack)")
    if m.get("formatVersion") != FORMAT_VERSION:
        raise PackError(f"Versión de paquete {m.get('formatVersion')!r} no compatible "
                        f"(esta app lee la {FORMAT_VERSION}); actualiza Gesture Studio")
    p: list[str] = []
    try:
        _check_meta(m.get("name"), m.get("description", ""), m.get("author", ""), m.get("version"))
    except PackError as exc:
        p += exc.problems
    if not isinstance(m.get("id"), str) or not _ID_RE.match(m["id"]):
        p.append("id del paquete no válido (letras, números, '-' o '_')")

    gestures = m.get("gestures")
    images = m.get("images")
    samples = m.get("samples", [])
    profile = m.get("profile")
    if not isinstance(gestures, list) or not isinstance(images, list) or not isinstance(samples, list) \
            or not isinstance(profile, dict):
        raise PackError("El paquete no es válido", p + ["faltan gestures, images, samples o profile"])

    gids, examples = set(), {}
    for g in gestures:
        if not isinstance(g, dict) or not isinstance(g.get("id"), str) or not _ID_RE.match(g["id"]):
            p.append(f"gesto con id no válido: {g!r:.80}")
            continue
        if g["id"] in gids or g["id"] == catalog.NEUTRAL_GESTURE:
            p.append(f"gesto repetido o reservado: {g['id']}")
        gids.add(g["id"])
        if not isinstance(g.get("name"), str) or not g["name"].strip() or len(g["name"]) > 80:
            p.append(f"gesto '{g['id']}': nombre no válido")
        det = g.get("detector")
        if not isinstance(det, dict) or det.get("type") not in DETECTOR_TYPES:
            p.append(f"gesto '{g['id']}': detector no válido")
        elif det["type"] == "rule":
            if det.get("rule") not in catalog.RULE_IDS:
                p.append(f"gesto '{g['id']}': regla desconocida {det.get('rule')!r}")
        else:
            hands, hd, sens = det.get("hands"), det.get("handedness"), det.get("sensitivity")
            if hands not in (1, 2) or hd not in HANDEDNESS or (hands == 2 and hd != "any") \
                    or isinstance(sens, bool) or not isinstance(sens, (int, float)) or not 0.5 <= sens <= 2:
                p.append(f"gesto '{g['id']}': detector por ejemplos no válido")
            else:
                examples[g["id"]] = hands

    iids = set()
    for i in images:
        if not isinstance(i, dict) or not isinstance(i.get("id"), str) or not _ID_RE.match(i["id"]):
            p.append(f"imagen con id no válido: {i!r:.80}")
            continue
        if i["id"] in iids:
            p.append(f"imagen repetida: {i['id']}")
        iids.add(i["id"])
        if not isinstance(i.get("name"), str) or not i["name"].strip() or len(i["name"]) > 120:
            p.append(f"imagen '{i['id']}': nombre no válido")
        if i.get("file") not in media:
            p.append(f"imagen '{i['id']}': el archivo {i.get('file')!r} no está en el paquete")
        sha = i.get("sha256")
        if sha is not None and (not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha)):
            p.append(f"imagen '{i['id']}': sha256 no válido")

    neutral = profile.get("neutralImage")
    bindings = profile.get("bindings")
    if neutral is not None and neutral not in iids:
        p.append(f"la imagen neutral '{neutral}' no está en el paquete")
    if not isinstance(bindings, dict):
        p.append("profile.bindings debe ser un objeto gesto → imagen")
    else:
        for gid, iid in bindings.items():
            if gid not in gids:
                p.append(f"la asignación usa un gesto que no está en el paquete: {gid}")
            if iid not in iids:
                p.append(f"la asignación de '{gid}' usa una imagen que no está en el paquete: {iid}")

    for n, s in enumerate(samples):
        if not isinstance(s, dict) or s.get("gesture") not in examples:
            p.append(f"muestra {n}: gesto por ejemplos desconocido")
            continue
        vec, hands = s.get("vector"), s.get("hands")
        if hands != examples[s["gesture"]]:
            p.append(f"muestra {n}: número de manos distinto al del gesto")
        elif not isinstance(vec, list) or not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in vec):
            p.append(f"muestra {n}: vector no válido")
        elif s.get("featureVersion") == FEATURE_VERSION and len(vec) != expected_dim(hands):
            p.append(f"muestra {n}: vector de tamaño incorrecto")
        if not isinstance(s.get("labels", []), list) or not isinstance(s.get("featureVersion"), int):
            p.append(f"muestra {n}: labels o featureVersion no válidos")
        if len(p) > 40:
            break
    if p:
        raise PackError("El paquete no es válido", p[:40])


def inspect_pack(path: str | os.PathLike) -> PackInfo:
    """Validate a pack and describe it, without touching the library."""
    path = Path(path)
    zf, m, _ = _open_checked(path)
    zf.close()
    kinds = [g["detector"]["type"] for g in m["gestures"]]
    return PackInfo(
        id=m["id"], name=m["name"], description=m.get("description", ""), author=m.get("author", ""),
        version=m["version"], gestures=len(kinds), rule_gestures=kinds.count("rule"),
        example_gestures=kinds.count("examples"), images=len(m["images"]), samples=len(m["samples"]),
        size=path.stat().st_size, manifest=m,
    )


# ---- import --------------------------------------------------------------------
def import_pack(service: LibraryService, path: str | os.PathLike, *, source: str = "",
                activate: bool = False, replace_profile: str | None = None) -> ImportResult:
    """Validate ``path`` and add it to the library as a new profile, or, with
    ``replace_profile``, update that profile in place (its bindings, neutral
    image and origin; id, name and active state are kept). Images and
    gestures of the previous version stay in the library."""
    from .features import FEATURE_VERSION

    path = Path(path)
    zf, m, media = _open_checked(path)
    copied: list[Path] = []
    try:
        with tempfile.TemporaryDirectory(prefix="gesturepack-") as tmpdir:
            # extract + decode every media file first (outside the library)
            extracted: dict[str, Path] = {}
            for img in m["images"]:
                info = media[img["file"]]
                target = Path(tmpdir) / f"{len(extracted)}{PurePosixPath(info.filename).suffix.lower()}"
                with zf.open(info) as src, open(target, "wb") as dst:
                    _copy_limited(src, dst, info.file_size)
                if img.get("sha256") and sha256_file(target) != img["sha256"]:
                    raise PackError(f"La imagen «{img['name']}» está dañada (sha256 no coincide)")
                try:
                    LibraryService._check_readable(target)
                except LibraryError as exc:
                    raise PackError(f"La imagen «{img['name']}» no se puede abrir") from exc
                extracted[img["id"]] = target

            lib = service.load()
            warnings: list[str] = []
            reuse = _existing_media_index(service, lib)

            # images: reuse identical files, copy the rest with fresh ids
            image_map, added, reused = {}, 0, 0
            taken_images = {i.id for i in lib.images}
            new_assets = []
            service.media_dir.mkdir(parents=True, exist_ok=True)
            for img in m["images"]:
                src = extracted[img["id"]]
                digest = sha256_file(src)
                hit = reuse.get((src.stat().st_size, digest))
                if hit:
                    image_map[img["id"]] = hit
                    reused += 1
                    continue
                iid = service._unique_id(slugify(img["id"]), taken_images)
                taken_images.add(iid)
                file = f"{iid}{src.suffix}"
                dest = service.media_dir / file
                shutil.copy2(src, dest)
                copied.append(dest)
                new_assets.append(ImageAsset(iid, img["name"].strip(), file))
                reuse[(src.stat().st_size, digest)] = iid
                image_map[img["id"]] = iid
                added += 1

            # gestures: rules map to the local rule gesture, examples are created
            gesture_map, created, reused_gestures = {}, [], set()
            taken_gestures = {g.id for g in lib.gestures} | {catalog.NEUTRAL_GESTURE}
            names = {g.name for g in lib.gestures}
            new_gestures, new_samples = [], []
            by_rule = {g.detector.rule: g for g in lib.gestures if g.detector.type == "rule"}
            # an example gesture already in the library with the very same
            # samples (e.g. the pack was imported before) is reused
            by_samples = {}
            for g in lib.gestures:
                if g.detector.type == "examples":
                    fp = _fingerprint([(s.hands, s.vector) for s in lib.samples_of(g.id)])
                    if fp:
                        by_samples.setdefault(fp, g)
            pack_samples = {}
            for s in m["samples"]:
                pack_samples.setdefault(s["gesture"], []).append((s["hands"], s["vector"]))
            for g in m["gestures"]:
                det = g["detector"]
                if det["type"] == "rule":
                    local = by_rule.get(det["rule"])
                    if local is None:
                        warnings.append(f"El gesto «{g['name']}» no existe en esta versión; se omite")
                        continue
                    if not local.enabled:
                        warnings.append(f"El gesto «{local.name}» está desactivado; actívalo desde Perfiles (toca el gesto) para usarlo")
                    gesture_map[g["id"]] = local.id
                    continue
                same = by_samples.get(_fingerprint(pack_samples.get(g["id"], [])))
                if same is not None:
                    gesture_map[g["id"]] = same.id
                    reused_gestures.add(g["id"])
                    continue
                gid = service._unique_id(slugify(g["id"]), taken_gestures)
                taken_gestures.add(gid)
                name = g["name"].strip()
                if name in names:
                    name = f"{name} ({m['name']})"[:80]
                names.add(name)
                new_gestures.append(Gesture(gid, name, Detector(
                    "examples", hands=det["hands"], handedness=det["handedness"], sensitivity=float(det["sensitivity"]))))
                gesture_map[g["id"]] = gid
                created.append(name)
            outdated = 0
            taken_samples = {s.id for s in lib.samples}
            stamp = time.strftime("%Y-%m-%dT%H:%M:%S")
            for s in m["samples"]:
                gid = gesture_map.get(s["gesture"])
                if gid is None or s["gesture"] in reused_gestures:
                    continue
                if s["featureVersion"] != FEATURE_VERSION:
                    outdated += 1
                sid = service._unique_id(f"{gid}-pack-{len(new_samples) + 1}", taken_samples)
                taken_samples.add(sid)
                new_samples.append(Sample(sid, gid, int(s["featureVersion"]), int(s["hands"]),
                                          [str(x) for x in s.get("labels", [])][:2],
                                          [float(x) for x in s["vector"]], stamp))
            if outdated:
                warnings.append(f"{outdated} ejemplo(s) son de otra versión; graba nuevos ejemplos para esos gestos")

            bindings = {gesture_map[g]: image_map[i] for g, i in m["profile"]["bindings"].items() if g in gesture_map}
            neutral = image_map.get(m["profile"].get("neutralImage"))
            origin = {"id": m["id"], "version": m["version"]}
            if source:
                origin["source"] = source[:300]

            lib.images += new_assets
            lib.gestures += new_gestures
            lib.samples += new_samples
            if replace_profile:
                target = lib.profile(replace_profile)
                if target.pack and target.pack.get("id") not in (None, m["id"]):
                    raise PackError(f"El perfil «{target.name}» viene de otro paquete; no se puede actualizar con este")
                target.bindings, target.neutralImageId, target.pack = bindings, neutral, origin
                pid, pname = target.id, target.name
            else:  # always a new profile
                prof_names = {p.name for p in lib.profiles}
                pname, n = m["name"], 2
                while pname in prof_names:
                    pname, n = f"{m['name']} ({n})", n + 1
                pid = service._unique_id(slugify(m["id"]), {p.id for p in lib.profiles})
                lib.profiles.append(Profile(pid, pname, neutral, bindings, origin))
            if activate or lib.activeProfileId is None:  # the first profile becomes active
                lib.activeProfileId = pid
            service.save(lib)  # validates the whole library; nothing is written if it fails
            return ImportResult(pid, pname, created, added, reused, warnings)
    except BaseException:
        for f in copied:
            try:
                f.unlink()
            except OSError:
                pass
        raise
    finally:
        zf.close()


def version_key(version: str) -> tuple:
    """Comparable key for versions like "1.2.0", "v2", "1.10b" (numbers
    compare numerically; anything else is ignored)."""
    return tuple(int(n) for n in re.findall(r"\d+", version or ""))


def is_newer(candidate: str, installed: str) -> bool:
    return bool(candidate) and version_key(candidate) > version_key(installed or "")


def next_version(version: str) -> str:
    """1.0.0 -> 1.0.1 (suggested when exporting an update)."""
    nums = list(version_key(version)) or [1, 0, -1]
    while len(nums) < 3:
        nums.append(0)
    nums[-1] += 1
    return ".".join(str(n) for n in nums)


def _fingerprint(samples) -> str:
    """Order-independent hash of (hands, vector) pairs; "" when empty."""
    if not samples:
        return ""
    rows = sorted(f"{h}:" + ",".join(f"{float(x):.5f}" for x in v) for h, v in samples)
    return hashlib.sha256("\n".join(rows).encode()).hexdigest()


def _copy_limited(src, dst, expected: int):
    """Copy at most ``expected`` bytes (the size declared in the ZIP)."""
    left = expected
    while True:
        chunk = src.read(min(1 << 20, left + 1))
        if not chunk:
            break
        left -= len(chunk)
        if left < 0:
            raise PackError("Un archivo del paquete es más grande de lo que declara")
        dst.write(chunk)


def _existing_media_index(service: LibraryService, lib: Library) -> dict[tuple[int, str], str]:
    out = {}
    for asset in lib.images:
        f = service.media_dir / asset.file
        try:
            out.setdefault((f.stat().st_size, sha256_file(f)), asset.id)
        except OSError:
            pass
    return out


# ---- publishing ------------------------------------------------------------------
def build_store(folder: str | os.PathLike, *, title: str = "", base_url: str = "") -> dict:
    """Prepare a store folder for publishing (e.g. a GitHub repository)::

        folder/packs/*.gesturepack   the packs (put them here)
        folder/previews/<pack>.jpg   written: thumbnails for the app
        folder/index.json            written: the catalog the app reads

    URLs are relative to ``index.json`` unless ``base_url`` is given (for
    packs published somewhere else, e.g. as GitHub release assets)."""
    folder = Path(folder)
    pack_dir = folder / "packs"
    files = sorted(pack_dir.glob(f"*{EXTENSION}"), key=lambda p: p.name.lower())
    if not files:
        raise PackError(f"No hay paquetes en {pack_dir}")
    previews = folder / "previews"
    previews.mkdir(exist_ok=True)
    base = (base_url.rstrip("/") + "/") if base_url else "packs/"
    entries, ids = [], {}
    for f in files:
        info = inspect_pack(f)
        if info.id in ids:
            raise PackError(f"{f.name} y {ids[info.id]} tienen el mismo id «{info.id}»; cambia el nombre de uno al exportarlo")
        ids[info.id] = f.name
        entry = {
            "id": info.id, "name": info.name, "description": info.description, "author": info.author,
            "version": info.version, "url": base + urllib_quote(f.name), "sha256": sha256_file(f),
            "size": info.size, "gestures": info.gestures, "images": info.images,
        }
        if extract_preview(f, previews / f"{f.stem}.jpg"):
            entry["preview"] = "previews/" + urllib_quote(f"{f.stem}.jpg")
        entries.append(entry)
    index = {"format": "gesturepack-index", "formatVersion": 1, "name": title, "packs": entries}
    (folder / "index.json").write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return index


def urllib_quote(name: str) -> str:
    from urllib.parse import quote

    return quote(name)


def extract_preview(pack: str | os.PathLike, dest: str | os.PathLike) -> Path | None:
    """Save the pack's preview image (for publishing next to ``index.json``)."""
    zf, _, _ = _open_checked(Path(pack))
    try:
        for name in PREVIEW_NAMES:
            if name in zf.namelist():
                data = zf.read(name)
                dest = Path(dest)
                dest.write_bytes(data)
                return dest
    finally:
        zf.close()
    return None


def read_preview(pack: str | os.PathLike) -> bytes | None:
    zf, _, _ = _open_checked(Path(pack))
    try:
        for name in PREVIEW_NAMES:
            if name in zf.namelist():
                return zf.read(name)
    finally:
        zf.close()
    return None


__all__ = [
    "EXTENSION", "FORMAT_VERSION", "ImportResult", "PackError", "PackInfo", "build_store",
    "export_profile", "extract_preview", "import_pack", "inspect_pack", "read_preview", "sha256_file",
]
