"""Typed application settings and the JSON settings service.

The same ``SettingsService`` / ``AppSettings.validate`` pair is meant to be
used by the console tool now and by the desktop UI later, so both apply the
exact same defaults and validation rules.
"""

from __future__ import annotations

import copy
import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .paths import default_settings_path

SCHEMA_VERSION = 1

INPUT_BACKENDS = ("dshow", "msmf", "any")
OUTPUT_BACKENDS = ("obs", "unitycapture", "window")
OUTPUT_MODES = ("content_only", "webcam_overlay")
NEUTRAL_MODES = ("asset", "background")
FACE_MODES = ("auto", "on")  # auto: load the face model only when something uses it

_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class SettingsError(Exception):
    """Settings could not be read, parsed or validated."""

    def __init__(self, message: str, problems: list[str] | None = None):
        self.problems = problems or []
        detail = "".join(f"\n  - {p}" for p in self.problems)
        super().__init__(message + detail)


@dataclass
class InputSettings:
    deviceIndex: int = 0
    backend: str = "dshow"
    width: int = 1280
    height: int = 720
    fps: int = 30
    fourcc: str | None = "MJPG"
    mirror: bool = True


@dataclass
class OutputSettings:
    backend: str = "obs"
    device: str | None = None
    width: int = 1280
    height: int = 720
    fps: int = 30
    mode: str = "content_only"
    backgroundColor: str = "#000000"
    neutral: str = "asset"


@dataclass
class DetectionSettings:
    fps: int = 30
    stableFrames: int = 5
    neutralFallbackMs: int = 600
    maxWidth: int = 640           # frames are downscaled to this width for detection; 0 = full
    face: str = "auto"


@dataclass
class AppPreferences:
    """Desktop application behaviour (ignored by the console engine)."""

    startMinimized: bool = False        # open hidden in the tray
    startEngineOnLaunch: bool = False   # start the session when the app opens
    closeToTray: bool = True            # closing the window keeps the engine running
    launchAtLogin: bool = False         # start with Windows (current user)
    setupDone: bool = False             # first-run assistant completed
    sidebarWidth: int = 248             # side menu width in px; 80 = icons only
    # where the Packs page looks for gesture packs (see packsource.parse_source)
    packSources: list = field(default_factory=lambda: ["CesarXiu/gesture-studio-store"])
    streamerMode: str = "off"          # off, auto, always
    obsPort: int = 4455
    obsPassword: str = ""
    showPerformance: bool = False


SECTIONS = ("input", "output", "detection", "app")


@dataclass
class AppSettings:
    schemaVersion: int = SCHEMA_VERSION
    input: InputSettings = field(default_factory=InputSettings)
    output: OutputSettings = field(default_factory=OutputSettings)
    detection: DetectionSettings = field(default_factory=DetectionSettings)
    app: AppPreferences = field(default_factory=AppPreferences)

    # ---- (de)serialization -------------------------------------------------
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "AppSettings":
        """Build settings from a (possibly partial) dict. Missing keys take
        defaults; unknown keys or wrong types raise ``SettingsError``."""
        if not isinstance(data, dict):
            raise SettingsError("Settings root must be a JSON object")
        problems: list[str] = []
        sections = {"input": InputSettings, "output": OutputSettings, "detection": DetectionSettings,
                    "app": AppPreferences}

        for key in data:
            if key != "schemaVersion" and key not in sections:
                problems.append(f"unknown key '{key}'")

        built = {}
        for name, section_cls in sections.items():
            raw = data.get(name, {})
            if not isinstance(raw, dict):
                problems.append(f"'{name}' must be an object")
                raw = {}
            known = {f.name for f in fields(section_cls)}
            for key in raw:
                if key not in known:
                    problems.append(f"unknown key '{name}.{key}'")
            built[name] = section_cls(**{k: v for k, v in raw.items() if k in known})

        settings = cls(
            schemaVersion=data.get("schemaVersion", SCHEMA_VERSION),
            input=built["input"],
            output=built["output"],
            detection=built["detection"],
            app=built["app"],
        )
        problems.extend(settings.problems())
        if problems:
            raise SettingsError("Invalid settings", problems)
        return settings

    # ---- validation --------------------------------------------------------
    def problems(self) -> list[str]:
        p: list[str] = []

        def check_int(path, value, lo, hi):
            if isinstance(value, bool) or not isinstance(value, int):
                p.append(f"{path} must be an integer (got {value!r})")
            elif not lo <= value <= hi:
                p.append(f"{path} must be between {lo} and {hi} (got {value})")

        def check_choice(path, value, choices):
            if value not in choices:
                p.append(f"{path} must be one of {', '.join(choices)} (got {value!r})")

        if self.schemaVersion != SCHEMA_VERSION:
            p.append(f"schemaVersion {self.schemaVersion!r} is not supported (expected {SCHEMA_VERSION})")

        i = self.input
        check_int("input.deviceIndex", i.deviceIndex, 0, 63)
        check_choice("input.backend", i.backend, INPUT_BACKENDS)
        check_int("input.width", i.width, 160, 7680)
        check_int("input.height", i.height, 120, 4320)
        check_int("input.fps", i.fps, 1, 240)
        if i.fourcc is not None and (not isinstance(i.fourcc, str) or len(i.fourcc) != 4):
            p.append(f"input.fourcc must be a 4-character code or null (got {i.fourcc!r})")
        if not isinstance(i.mirror, bool):
            p.append(f"input.mirror must be true or false (got {i.mirror!r})")

        o = self.output
        check_choice("output.backend", o.backend, OUTPUT_BACKENDS)
        if o.device is not None and not isinstance(o.device, str):
            p.append(f"output.device must be a string or null (got {o.device!r})")
        check_int("output.width", o.width, 160, 3840)
        check_int("output.height", o.height, 120, 2160)
        check_int("output.fps", o.fps, 1, 120)
        check_choice("output.mode", o.mode, OUTPUT_MODES)
        if not isinstance(o.backgroundColor, str) or not _COLOR_RE.match(o.backgroundColor):
            p.append(f"output.backgroundColor must look like #RRGGBB (got {o.backgroundColor!r})")
        check_choice("output.neutral", o.neutral, NEUTRAL_MODES)

        d = self.detection
        check_int("detection.fps", d.fps, 1, 120)
        check_int("detection.stableFrames", d.stableFrames, 1, 120)
        check_int("detection.neutralFallbackMs", d.neutralFallbackMs, 0, 60000)
        if d.maxWidth != 0:
            check_int("detection.maxWidth", d.maxWidth, 320, 3840)
        check_choice("detection.face", d.face, FACE_MODES)
        check_int("app.sidebarWidth", self.app.sidebarWidth, 80, 360)
        src = self.app.packSources
        if not isinstance(src, list) or len(src) > 20 or not all(
                isinstance(x, str) and 0 < len(x.strip()) <= 300 for x in src):
            p.append("app.packSources must be a list of up to 20 links or user/repo texts")
        check_choice("app.streamerMode", self.app.streamerMode, ("off", "auto", "always"))
        check_int("app.obsPort", self.app.obsPort, 1, 65535)
        if not isinstance(self.app.obsPassword, str):
            p.append("app.obsPassword must be a string")

        for key in ("startMinimized", "startEngineOnLaunch", "closeToTray", "launchAtLogin", "setupDone", "showPerformance"):
            if not isinstance(getattr(self.app, key), bool):
                p.append(f"app.{key} must be true or false")
        return p

    def validate(self) -> "AppSettings":
        problems = self.problems()
        if problems:
            raise SettingsError("Invalid settings", problems)
        return self

    # ---- dotted-key helpers (console tool) --------------------------------
    def with_value(self, dotted_key: str, value) -> "AppSettings":
        """Return a validated copy with ``section.key`` set to ``value``."""
        data = copy.deepcopy(self.to_dict())
        parts = dotted_key.split(".")
        if len(parts) != 2 or parts[0] not in SECTIONS:
            raise SettingsError(f"Unknown setting '{dotted_key}' (use section.key, e.g. input.deviceIndex)")
        section, key = parts
        if key not in data[section]:
            raise SettingsError(f"Unknown setting '{dotted_key}'")
        data[section][key] = value
        return AppSettings.from_dict(data)


def parse_cli_value(text: str):
    """Interpret a console value: JSON literal if possible (1, true, null,
    "x"), otherwise the raw string."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def bgr_from_hex(color: str) -> tuple[int, int, int]:
    r, g, b = (int(color[k:k + 2], 16) for k in (1, 3, 5))
    return b, g, r


class SettingsService:
    """Load, validate and atomically save ``AppSettings`` as JSON."""

    def __init__(self, path: str | os.PathLike | None = None):
        self.path = Path(path) if path else default_settings_path()

    def exists(self) -> bool:
        return self.path.is_file()

    def load(self) -> AppSettings:
        """Load settings; a missing file yields defaults (not written)."""
        if not self.path.exists():
            return AppSettings()
        try:
            text = self.path.read_text(encoding="utf-8-sig")
        except OSError as exc:
            raise SettingsError(f"Could not read {self.path}: {exc}") from exc
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise SettingsError(
                f"{self.path} is not valid JSON (line {exc.lineno}, column {exc.colno}): {exc.msg}"
            ) from exc
        try:
            return AppSettings.from_dict(data)
        except SettingsError as exc:
            raise SettingsError(f"Invalid settings in {self.path}", exc.problems) from exc
        except TypeError as exc:
            raise SettingsError(f"Invalid settings in {self.path}: {exc}") from exc

    def save(self, settings: AppSettings) -> Path:
        """Validate and write atomically (temp file + replace)."""
        settings.validate()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(settings.to_dict(), indent=2) + "\n"
        fd, tmp = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=self.path.parent)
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
