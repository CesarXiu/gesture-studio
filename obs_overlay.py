import time
import cv2
import numpy as np
import pyvirtualcam

# Import components from original script
import gesture_meme as gm

# Overlay drawing lives in the gesture_studio package (imported via gesture_meme)
from gesture_studio.rendering import (  # noqa: E402,F401
    BORDER_COLOR,
    BORDER_THICKNESS,
    CAT_HEIGHT_PERCENT,
    MAX_WIDTH_PERCENT,
    PADDING,
    compute_overlay_size,
    overlay_rgba_with_border,
)

TARGET_FPS = 30


def load_memes_rgba():
    """Loads meme images with alpha channel intact."""
    cache = {}
    for gesture, files in gm.GESTURE_MEMES.items():
        if gesture in gm.VIDEO_GESTURES:
            continue
        imgs = []
        for name in files:
            file_path = str(gm.MEMES / name)
            img = cv2.imread(file_path, cv2.IMREAD_UNCHANGED)
            if img is None:
                raise FileNotFoundError(f"Missing meme file: {file_path}")

            if img.ndim == 2:
                img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGRA)
            elif img.shape[2] == 3:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2BGRA)

            imgs.append(img)
        cache[gesture] = imgs
    return cache


def main(camera_index=0):
    hand_landmarker = gm.HandLandmarker.create_from_options(
        gm.HandLandmarkerOptions(
            base_options=gm.BaseOptions(model_asset_path=str(gm.MODELS / "hand_landmarker.task")),
            running_mode=gm.RunningMode.VIDEO,
            num_hands=2,
        )
    )
    face_landmarker = gm.FaceLandmarker.create_from_options(
        gm.FaceLandmarkerOptions(
            base_options=gm.BaseOptions(model_asset_path=str(gm.MODELS / "face_landmarker.task")),
            running_mode=gm.RunningMode.VIDEO,
            num_faces=1,
            output_facial_transformation_matrixes=True,
        )
    )

    memes_rgba = load_memes_rgba()

    spin_video_path = str(gm.MEMES / gm.GESTURE_MEMES["spinCat"][0])
    spin_video_cap = cv2.VideoCapture(spin_video_path)
    if not spin_video_cap.isOpened():
        raise FileNotFoundError(f"Missing meme video file: {spin_video_path}")

    def get_next_spin_frame():
        ok, vframe = spin_video_cap.read()
        if not ok:
            spin_video_cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, vframe = spin_video_cap.read()
        if ok and vframe.shape[2] == 3:
            vframe = cv2.cvtColor(vframe, cv2.COLOR_BGR2BGRA)
        return vframe if ok else None

    cap = gm.open_webcam(camera_index, width=1280, height=720)

    vcam_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    vcam_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    state = gm.GestureState()
    current_gesture = "default"
    candidate_gesture = "default"
    candidate_streak = 0
    last_non_default_at = time.time() * 1000
    current_meme = gm.random.choice(memes_rgba["default"])
    prev_flow_gray = None
    start_time = time.time()

    # Initialize PyVirtualCam (using native CoreMediaIO DAL fallback)
    # Specifying PixelFormat.BGR avoids extra color conversion overhead before sending
    with pyvirtualcam.Camera(
        width=vcam_width,
        height=vcam_height,
        fps=TARGET_FPS,
        fmt=pyvirtualcam.PixelFormat.BGR,
    ) as cam:
        print(f"Virtual camera started on device: {cam.device}")
        print("Press Ctrl+C in terminal to stop.")

        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    continue

                frame = cv2.flip(frame, 1)

                magnitude, coherence, prev_flow_gray = gm.frame_flow_signal(frame, prev_flow_gray)
                state.update_flow(magnitude, coherence)

                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = gm.Image(image_format=gm.ImageFormat.SRGB, data=rgb)
                ts_ms = int((time.time() - start_time) * 1000)

                hand_result = hand_landmarker.detect_for_video(mp_image, ts_ms)
                face_result = face_landmarker.detect_for_video(mp_image, ts_ms)
                state.update_face(face_result)

                gesture = state.decide(hand_result)

                now = time.time() * 1000
                if gesture == candidate_gesture:
                    candidate_streak += 1
                else:
                    candidate_gesture = gesture
                    candidate_streak = 1

                if candidate_streak >= gm.STABLE_FRAMES_REQUIRED and gesture != current_gesture:
                    current_gesture = gesture
                    if gesture not in gm.VIDEO_GESTURES:
                        current_meme = gm.random.choice(memes_rgba[gesture])
                    elif gesture == "spinCat":
                        spin_video_cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

                if gesture != "default":
                    last_non_default_at = now
                elif now - last_non_default_at > gm.DEFAULT_FALLBACK_MS and current_gesture != "default":
                    current_gesture = "default"
                    current_meme = gm.random.choice(memes_rgba["default"])

                if state.last_face is not None and (now - state.last_face[4] < gm.FACE_STALE_MS):
                    head_x = state.last_face[0][0]
                    align_right = head_x < 0.5

                    if current_gesture == "spinCat":
                        active_overlay = get_next_spin_frame()
                    else:
                        active_overlay = current_meme

                    if active_overlay is not None:
                        frame = overlay_rgba_with_border(frame, active_overlay, align_right=align_right)

                # Send processed frame directly to Virtual Camera device
                cam.send(frame)
                
                # Precise frame timing handled internally by pyvirtualcam
                cam.sleep_until_next_frame()

        except KeyboardInterrupt:
            pass
        finally:
            cap.release()
            spin_video_cap.release()
            hand_landmarker.close()
            face_landmarker.close()


if __name__ == "__main__":
    main(gm.parse_camera_index())
