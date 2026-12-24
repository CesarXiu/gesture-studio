"""Where packs come from: the Gesture Studio store on GitHub, other GitHub
repositories, an ``index.json`` anywhere, or a direct link to a pack.

Accepted source texts (``parse_source``)::

    CesarXiu/gesture-studio-store                     GitHub repo
    https://github.com/user/repo                      GitHub repo
    https://github.com/user/repo/tree/main/carpeta    a folder of a repo
    https://github.com/user/repo/releases             only its releases
    https://example.com/algo/index.json               a pack index
    https://.../pack.gesturepack                      a single pack

For a GitHub repo the app reads ``index.json`` at the root; if there is none
it lists the ``.gesturepack`` files of ``packs/`` (or the root), and if there
are none, the ``.gesturepack`` assets of its releases. A folder source reads
``index.json`` in that folder or lists its packs.

Only HTTPS is used, downloads have a size limit and are checked against the
SHA-256 published in the index when there is one. Nothing is sent but the
requests themselves (generic User-Agent, no account, no personal data).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from . import __version__
from .packs import EXTENSION, MAX_TOTAL_BYTES

DEFAULT_SOURCE = "CesarXiu/gesture-studio-store"
USER_AGENT = f"GestureStudio/{__version__}"
TIMEOUT_S = 15
MAX_INDEX_BYTES = 2 * 1024 * 1024
MAX_PACK_BYTES = MAX_TOTAL_BYTES
GITHUB_API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"

_NAME = r"[A-Za-z0-9_.-]+"
_SHORT_RE = re.compile(rf"^({_NAME})/({_NAME})$")


class SourceError(Exception):
    pass


@dataclass(frozen=True)
class Source:
    kind: str          # github | folder | releases | index | file
    text: str          # what the user typed (normalized), stored in settings
    owner: str = ""
    repo: str = ""
    ref: str = ""      # branch/tag for folder sources ("" = default branch)
    path: str = ""     # folder inside the repo
    url: str = ""      # index / file sources

    @property
    def label(self) -> str:
        if self.kind == "github":
            return f"{self.owner}/{self.repo}"
        if self.kind == "folder":
            return f"{self.owner}/{self.repo}/{self.path}" if self.path else f"{self.owner}/{self.repo}"
        if self.kind == "releases":
            return f"{self.owner}/{self.repo} (releases)"
        return urllib.parse.urlsplit(self.url).netloc + "/…/" + PurePosixPath(urllib.parse.urlsplit(self.url).path).name


def parse_source(text: str) -> Source:
    """Understand a source written by the user. Raises ``SourceError``."""
    t = (text or "").strip().rstrip("/")
    if not t:
        raise SourceError("Escribe un enlace o usuario/repositorio.")
    if t.endswith(".git"):
        t = t[:-4]
    m = _SHORT_RE.match(t)
    if m:
        return Source("github", f"{m[1]}/{m[2]}", m[1], m[2])
    if t.lower().startswith("http://"):
        raise SourceError("Solo se admiten enlaces seguros (https://).")
    if not t.lower().startswith("https://"):
        raise SourceError("Usa un enlace https:// o el formato usuario/repositorio.")
    parts = urllib.parse.urlsplit(t)
    host = parts.netloc.lower()
    segs = [urllib.parse.unquote(s) for s in parts.path.split("/") if s]
    if host in ("github.com", "www.github.com") and len(segs) >= 2:
        owner, repo = segs[0], segs[1]
        if not re.fullmatch(_NAME, owner) or not re.fullmatch(_NAME, repo):
            raise SourceError("Ese enlace de GitHub no es válido.")
        rest = segs[2:]
        if not rest:
            return Source("github", f"{owner}/{repo}", owner, repo)
        if rest[0] == "releases":
            if len(rest) >= 4 and rest[1] == "download" and rest[-1].lower().endswith(EXTENSION):
                return Source("file", t, owner, repo, url=t)
            return Source("releases", f"https://github.com/{owner}/{repo}/releases", owner, repo)
        if rest[0] in ("tree", "blob", "raw") and len(rest) >= 2:
            ref, path = rest[1], "/".join(rest[2:])
            if path.lower().endswith(EXTENSION):
                return Source("file", t, owner, repo, ref, path, url=f"{RAW}/{owner}/{repo}/{ref}/{_q(path)}")
            if path.lower().endswith(".json"):
                return Source("index", t, owner, repo, ref, path, url=f"{RAW}/{owner}/{repo}/{ref}/{_q(path)}")
            return Source("folder", t, owner, repo, ref, path)
        raise SourceError("No entiendo ese enlace de GitHub: usa el del repositorio, una carpeta o las releases.")
    path = parts.path.lower()
    if path.endswith(EXTENSION):
        return Source("file", t, url=t)
    return Source("index", t, url=t)


def _q(path: str) -> str:
    return "/".join(urllib.parse.quote(p) for p in path.split("/"))


# ---- HTTP -----------------------------------------------------------------------
def _request(url: str, accept: str = "*/*"):
    if not url.lower().startswith("https://"):
        raise SourceError(f"Enlace no seguro: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": accept})
    try:
        resp = urllib.request.urlopen(req, timeout=TIMEOUT_S)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise FileNotFoundError(url) from exc
        if exc.code in (403, 429) and "api.github.com" in url:
            raise SourceError("GitHub limitó las consultas por ahora (unas 60 por hora); prueba más tarde.") from exc
        raise SourceError(f"El servidor respondió {exc.code} para {url}") from exc
    except urllib.error.URLError as exc:
        raise SourceError(f"No se pudo conectar ({exc.reason}). ¿Hay internet?") from exc
    except TimeoutError as exc:
        raise SourceError("La conexión tardó demasiado.") from exc
    if not resp.geturl().lower().startswith("https://"):
        resp.close()
        raise SourceError("El enlace redirigió a una dirección no segura.")
    return resp


def _get_json(url: str, accept: str = "application/json"):
    with _request(url, accept) as resp:
        data = resp.read(MAX_INDEX_BYTES + 1)
    if len(data) > MAX_INDEX_BYTES:
        raise SourceError(f"El índice es demasiado grande: {url}")
    try:
        return json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SourceError(f"No es un JSON válido: {url}") from exc


def download(url: str, dest: str | os.PathLike, sha256: str | None = None, progress=None,
             max_bytes: int = MAX_PACK_BYTES) -> Path:
    """Download ``url`` to ``dest``; ``progress(done, total)`` is optional."""
    dest = Path(dest)
    h = hashlib.sha256()
    done = 0
    with _request(url, "application/octet-stream") as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        if total > max_bytes:
            raise SourceError("El paquete es demasiado grande.")
        with open(dest, "wb") as fh:
            while True:
                chunk = resp.read(1 << 16)
                if not chunk:
                    break
                done += len(chunk)
                if done > max_bytes:
                    raise SourceError("El paquete es demasiado grande.")
                h.update(chunk)
                fh.write(chunk)
                if progress:
                    progress(done, total)
    if sha256 and h.hexdigest() != sha256.lower():
        dest.unlink(missing_ok=True)
        raise SourceError("La descarga no coincide con la huella (sha256) publicada; se descartó.")
    return dest


# ---- listing ----------------------------------------------------------------------
def list_packs(source: Source) -> list[dict]:
    """Packs offered by ``source``. Raises ``SourceError``."""
    try:
        if source.kind == "github":
            return _github_repo(source)
        if source.kind == "folder":
            return _github_folder(source, source.path, source.ref, required=True)
        if source.kind == "releases":
            return _github_releases(source, required=True)
        if source.kind == "index":
            return _index(source, source.url)
        return [_entry(source, {"name": _stem(source.url), "url": source.url})]
    except FileNotFoundError as exc:
        raise SourceError(f"No se encontró: {exc}") from exc


def _github_repo(src: Source) -> list[dict]:
    try:
        return _index(src, f"{RAW}/{src.owner}/{src.repo}/HEAD/index.json")
    except FileNotFoundError:
        pass
    for folder in ("packs", ""):
        found = _github_folder(src, folder, "", required=False)
        if found:
            return found
    found = _github_releases(src, required=False)
    if found is None:
        raise SourceError(f"No existe el repositorio {src.owner}/{src.repo} o es privado.")
    return found


def _github_folder(src: Source, path: str, ref: str, required: bool) -> list[dict]:
    if path:
        base = f"{RAW}/{src.owner}/{src.repo}/{ref or 'HEAD'}/{_q(path)}"
        try:
            return _index(src, base + "/index.json")
        except FileNotFoundError:
            pass
    url = f"{GITHUB_API}/repos/{src.owner}/{src.repo}/contents/{_q(path)}"
    if ref:
        url += "?ref=" + urllib.parse.quote(ref)
    try:
        items = _get_json(url, "application/vnd.github+json")
    except FileNotFoundError:
        if required:
            raise SourceError(f"No existe la carpeta «{path or '/'}» en {src.owner}/{src.repo}.")
        return []
    if not isinstance(items, list):
        if required:
            raise SourceError("Ese enlace no apunta a una carpeta.")
        return []
    return [_entry(src, {"name": _stem(i["name"]), "url": i["download_url"], "size": i.get("size")})
            for i in items if isinstance(i, dict) and i.get("type") == "file"
            and str(i.get("name", "")).lower().endswith(EXTENSION) and i.get("download_url")]


def _github_releases(src: Source, required: bool) -> list[dict] | None:
    try:
        releases = _get_json(f"{GITHUB_API}/repos/{src.owner}/{src.repo}/releases?per_page=30",
                             "application/vnd.github+json")
    except FileNotFoundError:
        if required:
            raise SourceError(f"No existe el repositorio {src.owner}/{src.repo} o es privado.")
        return None
    out, seen = [], set()
    for rel in releases if isinstance(releases, list) else []:
        if not isinstance(rel, dict) or rel.get("draft"):
            continue
        for a in rel.get("assets") or []:
            name = str(a.get("name", ""))
            if not name.lower().endswith(EXTENSION) or name.lower() in seen:
                continue  # newest release first: keep the latest copy of each pack
            seen.add(name.lower())
            out.append(_entry(src, {"name": _stem(name), "url": a.get("browser_download_url"),
                                    "size": a.get("size"), "version": rel.get("tag_name") or ""}))
    return out


def _index(src: Source, url: str) -> list[dict]:
    data = _get_json(url)
    if not isinstance(data, dict) or data.get("format") != "gesturepack-index" or not isinstance(data.get("packs"), list):
        raise SourceError(f"{url} no es un índice de paquetes de Gesture Studio.")
    out = []
    for p in data["packs"][:500]:
        if not isinstance(p, dict) or not isinstance(p.get("url"), str):
            continue
        entry = dict(p)
        entry["url"] = urllib.parse.urljoin(url, p["url"])
        if isinstance(p.get("preview"), str):
            entry["preview"] = urllib.parse.urljoin(url, p["preview"])
        out.append(_entry(src, entry))
    return out


def _stem(name_or_url: str) -> str:
    name = PurePosixPath(urllib.parse.unquote(urllib.parse.urlsplit(name_or_url).path)).name
    return name[: -len(EXTENSION)] if name.lower().endswith(EXTENSION) else name


def _text(v, limit: int) -> str:
    return v.strip()[:limit] if isinstance(v, str) else ""


def _entry(src: Source, p: dict) -> dict:
    url = p.get("url") or ""
    preview = p.get("preview") if isinstance(p.get("preview"), str) and p["preview"].lower().startswith("https://") else ""
    sha = p.get("sha256") if isinstance(p.get("sha256"), str) and re.fullmatch(r"[0-9a-fA-F]{64}", p["sha256"]) else ""
    size = p.get("size") if isinstance(p.get("size"), int) and p["size"] >= 0 else 0
    return {
        "id": _text(p.get("id"), 64), "name": _text(p.get("name"), 80) or _stem(url),
        "description": _text(p.get("description"), 600), "author": _text(p.get("author"), 80),
        "version": _text(p.get("version"), 32), "url": url, "sha256": sha.lower(), "size": size,
        "preview": preview, "gestures": p.get("gestures") if isinstance(p.get("gestures"), int) else 0,
        "images": p.get("images") if isinstance(p.get("images"), int) else 0,
        "source": src.text, "sourceLabel": src.label,
        "safe": url.lower().startswith("https://"),
    }
