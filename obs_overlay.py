import time
import cv2
import numpy as np
import pyvirtualcam

# Import components from original script
import gesture_meme as gm

# --- Configuration Constants ---
PADDING = 20                  # Padding from edges in pixels
BORDER_THICKNESS = 5         # Red frame border thickness in pixels
BORDER_COLOR = (0, 0, 255)    # Red in BGR format
CAT_HEIGHT_PERCENT = 0.75     # Target cat height as % of webcam height
MAX_WIDTH_PERCENT = 0.30      # Maximum cat width as % of webcam width (30%)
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


def main():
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

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Could not open webcam (index 0)")

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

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
    main()