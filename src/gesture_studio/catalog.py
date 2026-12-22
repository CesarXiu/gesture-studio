"""Built-in content catalog: gesture id -> media files (relative to ``memes/``).

This is the legacy reference pack. Packs with user-defined gestures arrive in
later phases; until then the engine consumes this mapping.
"""

NEUTRAL_GESTURE = "default"

GESTURE_MEMES = {
    "rockstar": ["cat.jpg"],
    "default": ["pokercat.jpg"],
    "oneFingerUp": ["profcat.jpg", "professorcat.jpg"],
    "fist": ["punchcat.jpg"],
    "shhh": ["shhcat.jpg"],
    # index tips touching, thumbs tucked -> muehehe
    "muehehe": ["fingers together muehehe .jpg"],
    # index tips touching AND both thumbs up -> uwu
    "uwuCat": ["uwucat.jpg", "uwucatt.jpg"],
    "handCoverFace": ["hand cover face .jpg"],
    "twoHandsOnHead": ["two hands on head .jpg"],
    "handStretchedOut": ["hand stretched out, palm facing up .jpg"],
    "sideEyeCat": ["side eye cat.jpg"],
    "sideEyeCatFlip": ["side eye cat flipped.jpg"],
    "spinCat": ["spin cat.mov"],
}

# gestures whose meme is a video, not a still image
VIDEO_GESTURES = {"spinCat"}
