# Virtual Meow Cat Cam

This project watches your webcam, recognizes a set of face and hand gestures, and overlays matching cat memes directly on the live frame. The processed frame is then sent through a virtual camera so you can use it in OBS, Zoom, Discord, or other apps that accept a webcam input.

The current main app is `obs_overlay.py`, which runs a live webcam pipeline and outputs to a virtual camera device. It also shows a debug HUD in the frame so you can tune gestures for your own lighting and camera setup.

## What it does

- Detects hand landmarks and face pose from your webcam
- Chooses a meme based on the current recognized gesture
- Blends the meme into the live frame with a red border and padding
- Sends the final image to a virtual camera for streaming or video calls
- Supports a few expressive cat reactions such as muehehe, uwu, side-eye, spinning, and head gestures

## Supported gestures

The app checks gestures in a practical order, and the first matching result wins. The current detection logic includes:

| Gesture | Trigger |
|---|---|
| `muehehe` | Both hands up with index fingertips touching, thumbs tucked down |
| `uwuCat` | Same base pose as above, but both thumbs are raised up |
| `twoHandsOnHead` | Both hands near the face and above the top of the head |
| `oneFingerUp` | One hand with index finger extended and the others curled |
| `fist` | One hand in a fist/punch pose |
| `shhh` | Index finger only, held near the mouth |
| `handCoverFace` | Hand covering the face |
| `handStretchedOut` | Open palm, stretched outward |
| `sideEyeCat` | Head turned to the right past the yaw threshold |
| `sideEyeCatFlip` | Head turned to the left past the yaw threshold |
| `spinCat` | Fast motion / spin detection |
| `default` | No strong gesture detected |

Meme files live in the `memes/` folder. Some gestures randomly choose between multiple images.

## Running it

### Easiest option on macOS

Double-click the launcher script:

- `Launch Virtual Cam.command`

On first run, it creates a local `.venv`, installs dependencies, and starts the virtual camera app. After that, it launches much faster.

> If macOS blocks it as an unidentified app, right-click the file, choose Open, and confirm the dialog. This is normal for downloaded scripts.

### Manual setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 obs_overlay.py
```

This starts the webcam/gesture loop and publishes the processed frame to the virtual camera device created by `pyvirtualcam`.

### Using it in OBS or another app

1. Start the app.
2. In OBS, add a Video Capture Device.
3. Select the generated virtual camera from the list.
4. Your cat meme overlay should appear as the webcam feed.

## Legacy files

The repository still contains earlier prototype files such as:

- `gesture_meme.py` — the original desktop gesture detector
- `app.js` and `index.html` — browser-based prototype / experimentation files

Those are useful as references, but the active virtual-camera path is `obs_overlay.py`.

## Android implementation

The native Android implementation is under `androidVersion/`. It uses Kotlin, CameraX, and MediaPipe Tasks Vision, and packages the hand/face models plus the meme assets. The processed output is separated behind a `ProcessedFrameSink` so the in-app preview can later share the same frames with a device-specific virtual-camera adapter.

The original `memes/spin cat.mov` is bundled unchanged as an Android asset. Its frame-by-frame playback still needs to be connected to the Android renderer; MOV codec/container support varies by device, so playback must be checked on the target phone rather than assuming MP4 support.

System-wide camera publication is not available to a regular Android APK through the public SDK. It requires a target-device-specific Camera HAL/provider integration, a privileged/rooted module, or an Android-to-desktop bridge. The in-app processed preview is the reference fallback until that output path is selected.

## Live debug HUD

The camera feed includes a small overlay in the top-left corner with things like:

```text
gesture: sideEyeCat
yaw: +18.4 deg  (side-eye thr +/-30.0)
flow mag: 0.12  (thr 0.15)
thumb rise: L +0.41 UP | R +0.02 --  (thr 0.30; both UP = uwu, else muehehe)
```

This is useful for tuning thresholds in `gesture_meme.py` if the detection is too sensitive or not sensitive enough for your face, lighting, or hand position.

## Project layout

```text
gesture_meme.py   original desktop gesture detector
obs_overlay.py    active virtual-camera overlay app
Launch Virtual Cam.command   one-click launcher for macOS
app.js            browser prototype
index.html        browser UI shell
memes/            meme images and videos
models/           MediaPipe .task files
requirements.txt  Python dependencies
README.md         project overview
```
