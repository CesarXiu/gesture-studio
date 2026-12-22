"""Content loading and frame composition.

Modes:
  content_only    the gesture's media, centered and scaled without distortion
                  over a solid background (default, no webcam image leaves the PC)
  webcam_overlay  the prototype look: webcam with the meme in a red frame
"""

from __future__ import annotations

import time
from pathlib import Path

import cv2
import numpy as np

from .catalog import NEUTRAL_GESTURE
from .library import VIDEO_EXTENSIONS, ResolvedProfile
from .settings import OutputSettings, bgr_from_hex

# ---- webcam overlay look (from obs_overlay.py) ----------------------------
PADDING = 20                  # Padding from edges in pixels
BORDER_THICKNESS = 5          # Red frame border thickness in pixels
BORDER_COLOR = (0, 0, 255)    # Red in BGR format
CAT_HEIGHT_PERCENT = 0.75     # Target cat height as % of webcam height
MAX_WIDTH_PERCENT = 0.30      # Maximum cat width as % of webcam width (30%)


class ContentError(Exception):
    pass


def to_bgra(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        return cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
    if img.shape[2] == 3:
        return cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)
    return img


def compute_overlay_size(img_h, img_w, frame_h, frame_w):
    """Calculates overlay dimensions based on height % and width limits."""
    available_h = max(10, int(frame_h * CAT_HEIGHT_PERCENT) - (2 * PADDING))
    aspect = img_w / float(img_h)

    target_h = available_h
    target_w = int(target_h * aspect)

    max_w = max(10, int(frame_w * MAX_WIDTH_PERCENT) - (2 * PADDING))
    if target_w > max_w:
        target_w = max_w
        target_h = int(target_w / aspect)

    return target_w, target_h


def overlay_rgba_with_border(background, overlay_rgba, align_right=True):
    """Blends RGBA overlay onto background frame with a red bounding border."""
    bg_h, bg_w = background.shape[:2]
    h_ov, w_ov = overlay_rgba.shape[:2]

    target_w, target_h = compute_overlay_size(h_ov, w_ov, bg_h, bg_w)
    resized_ov = cv2.resize(overlay_rgba, (target_w, target_h), interpolation=cv2.INTER_AREA)

    y1, y2 = PADDING, PADDING + target_h
    if align_right:
        x1, x2 = bg_w - PADDING - target_w, bg_w - PADDING
    else:
        x1, x2 = PADDING, PADDING + target_w

    if y2 > bg_h or x2 > bg_w or x1 < 0 or y1 < 0:
        return background

    overlay_rgb = resized_ov[:, :, :3]
    alpha = (resized_ov[:, :, 3] / 255.0)[:, :, np.newaxis]

    roi = background[y1:y2, x1:x2]
    blended = (alpha * overlay_rgb + (1.0 - alpha) * roi).astype(np.uint8)
    background[y1:y2, x1:x2] = blended

    cv2.rectangle(
        background,
        (x1 - BORDER_THICKNESS, y1 - BORDER_THICKNESS),
        (x2 + BORDER_THICKNESS, y2 + BORDER_THICKNESS),
        BORDER_COLOR,
        BORDER_THICKNESS,
    )

    return background


def fit_on_canvas(img_bgra: np.ndarray, width: int, height: int, bg_bgr) -> np.ndarray:
    """Scale ``img`` to fit inside width x height keeping aspect ratio, center
    it and alpha-blend it over a solid background. Returns BGR."""
    canvas = np.empty((height, width, 3), np.uint8)
    canvas[:] = bg_bgr
    h, w = img_bgra.shape[:2]
    scale = min(width / w, height / h)
    nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
    interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
    resized = cv2.resize(img_bgra, (nw, nh), interpolation=interp)
    x, y = (width - nw) // 2, (height - nh) // 2
    roi = canvas[y:y + nh, x:x + nw]
    alpha = resized[:, :, 3:4].astype(np.float32) / 255.0
    roi[:] = (alpha * resized[:, :, :3] + (1.0 - alpha) * roi).astype(np.uint8)
    return canvas


class VideoClip:
    """Looping video decoded on demand, advanced by wall-clock time so its
    playback speed does not depend on the output frame rate."""

    def __init__(self, path: Path):
        self.path = path
        self._cap = cv2.VideoCapture(str(path))
        if not self._cap.isOpened():
            raise ContentError(f"Cannot open video: {path}")
        fps = self._cap.get(cv2.CAP_PROP_FPS)
        self.fps = fps if fps and fps > 0 else 30.0
        self._frame = None
        self._index = -1
        self._started = time.monotonic()

    def restart(self):
        self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        self._index = -1
        self._started = time.monotonic()

    def frame(self) -> np.ndarray | None:
        target = int((time.monotonic() - self._started) * self.fps)
        while self._index < target:
            ok, f = self._cap.read()
            if not ok:
                self.restart()
                ok, f = self._cap.read()
                if not ok:
                    return self._frame
                target = 0
            self._frame = to_bgra(f)
            self._index += 1
        return self._frame

    def close(self):
        self._cap.release()


def read_image(path: Path) -> np.ndarray | None:
    """cv2.imread that also works with non-ASCII Windows paths."""
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
    except OSError:
        return None
    return cv2.imdecode(data, cv2.IMREAD_UNCHANGED)


class ContentCache:
    """Media of one resolved profile, loaded once when the profile becomes
    active. Images shared by several gestures are loaded a single time."""

    def __init__(self, profile: ResolvedProfile):
        self.profile = profile
        self.images: dict[str, np.ndarray] = {}
        self.videos: dict[str, VideoClip] = {}
        failed = []
        for iid, path in profile.files.items():
            if path.suffix.lower() in VIDEO_EXTENSIONS:
                try:
                    self.videos[iid] = VideoClip(path)
                except ContentError:
                    failed.append(f"{iid}: {path}")
                continue
            img = read_image(path)
            if img is None:
                failed.append(f"{iid}: {path}")
            else:
                self.images[iid] = to_bgra(img)
        if failed:
            self.close()
            raise ContentError(
                f"Profile '{profile.id}': missing or unreadable media files:\n  " + "\n  ".join(failed)
            )

    def close(self):
        for clip in self.videos.values():
            clip.close()


class Renderer:
    """Turns the active gesture into output frames. Used only by the
    publishing thread; ``set_content`` swaps profiles between frames."""

    def __init__(self, cfg: OutputSettings, content: ContentCache):
        self.cfg = cfg
        self.content = content
        self.size = (cfg.width, cfg.height)
        self.bg = bgr_from_hex(cfg.backgroundColor)
        self._blank = np.empty((cfg.height, cfg.width, 3), np.uint8)
        self._blank[:] = self.bg
        self._gesture = None
        self.image_id: str | None = None
        self._canvas: np.ndarray | None = None  # pre-rendered content_only frame

    def set_content(self, content: ContentCache):
        """Switch to another profile's content; returns the previous cache."""
        old, self.content = self.content, content
        gesture, self._gesture = self._gesture, None
        self.set_gesture(gesture or NEUTRAL_GESTURE)
        return old

    def set_gesture(self, gesture: str):
        if gesture == self._gesture:
            return
        self._gesture = gesture
        bound = self.content.profile.image_for(gesture) if gesture != NEUTRAL_GESTURE else None
        if bound is not None:
            iid = bound
        else:  # neutral state, or a gesture without image in this profile
            iid = None if self.cfg.neutral == "background" else self.content.profile.neutral
        if iid != self.image_id and iid in self.content.videos:
            self.content.videos[iid].restart()
        self.image_id = iid
        self._canvas = None
        image = self.content.images.get(iid) if iid else None
        if image is not None and self.cfg.mode == "content_only":
            # static content: render once, reuse every output frame
            self._canvas = fit_on_canvas(image, *self.size, self.bg)

    def _current_content(self) -> np.ndarray | None:
        if self.image_id is None:
            return None
        clip = self.content.videos.get(self.image_id)
        if clip is not None:
            return clip.frame()
        return self.content.images.get(self.image_id)

    def render(self, webcam: np.ndarray | None = None, face_x: float | None = None) -> np.ndarray:
        if self.cfg.mode == "content_only":
            if self._canvas is not None:
                return self._canvas
            content = self._current_content()
            if content is None:
                return self._blank
            return fit_on_canvas(content, *self.size, self.bg)

        # webcam_overlay
        if webcam is None:
            frame = self._blank.copy()
        elif (webcam.shape[1], webcam.shape[0]) != self.size:
            frame = cv2.resize(webcam, self.size, interpolation=cv2.INTER_AREA)
        else:
            frame = webcam.copy()
        # prototype behaviour: the meme is shown while the face is tracked,
        # on the side opposite to the head
        if face_x is not None:
            content = self._current_content()
            if content is not None:
                frame = overlay_rgba_with_border(frame, content, align_right=face_x < 0.5)
        return frame
