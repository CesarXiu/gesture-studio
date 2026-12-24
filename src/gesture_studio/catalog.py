"""Built-in gestures and the seed content of a new library.

The rule-based gestures of the reference prototype are the initial gesture
catalog; the files in ``memes/`` are the initial image library; and the
original gesture -> meme mapping becomes the initial "Original" profile.
"""

NEUTRAL_GESTURE = "default"

# Rule ids produced by ``rules.GestureState.decide`` (besides "default").
RULE_IDS = (
    "rockstar",
    "oneFingerUp",
    "fist",
    "shhh",
    "muehehe",
    "uwuCat",
    "handCoverFace",
    "twoHandsOnHead",
    "handStretchedOut",
    "sideEyeCat",
    "sideEyeCatFlip",
    "spinCat",
)

# Rules that read the face landmarks (the rest only need the hands).
FACE_RULES = frozenset({"shhh", "handCoverFace", "twoHandsOnHead", "sideEyeCat", "sideEyeCatFlip"})

# (gesture id, display name, rule id) - seed of the gesture catalog
BUILTIN_GESTURES = (
    ("rockstar", "Rockstar / shaka", "rockstar"),
    ("oneFingerUp", "Índice arriba", "oneFingerUp"),
    ("fist", "Puño", "fist"),
    ("shhh", "Silencio (índice en la boca)", "shhh"),
    ("muehehe", "Índices juntos", "muehehe"),
    ("uwuCat", "Índices juntos + pulgares arriba", "uwuCat"),
    ("handCoverFace", "Mano sobre la cara", "handCoverFace"),
    ("twoHandsOnHead", "Dos manos sobre la cabeza", "twoHandsOnHead"),
    ("handStretchedOut", "Palma abierta", "handStretchedOut"),
    ("sideEyeCat", "Mirada de reojo (derecha)", "sideEyeCat"),
    ("sideEyeCatFlip", "Mirada de reojo (izquierda)", "sideEyeCatFlip"),
)

# Rules the app no longer offers (the prototypes still use them): their
# built-in gesture is removed from existing libraries when they are loaded.
RETIRED_RULES = frozenset({"spinCat"})

# (image id, display name, file in memes/) - seed of the image library
SEED_IMAGES = (
    ("cat", "Cat", "cat.jpg"),
    ("pokercat", "Poker cat", "pokercat.jpg"),
    ("profcat", "Prof cat", "profcat.jpg"),
    ("professorcat", "Professor cat", "professorcat.jpg"),
    ("punchcat", "Punch cat", "punchcat.jpg"),
    ("shhcat", "Shh cat", "shhcat.jpg"),
    ("muehehe", "Muehehe", "fingers together muehehe .jpg"),
    ("uwucat", "UwU cat", "uwucat.jpg"),
    ("uwucatt", "UwU cat 2", "uwucatt.jpg"),
    ("hand-cover-face", "Hand cover face", "hand cover face .jpg"),
    ("two-hands-on-head", "Two hands on head", "two hands on head .jpg"),
    ("hand-stretched-out", "Hand stretched out", "hand stretched out, palm facing up .jpg"),
    ("side-eye-cat", "Side eye cat", "side eye cat.jpg"),
    ("side-eye-cat-flipped", "Side eye cat flipped", "side eye cat flipped.jpg"),
    ("laugh-and-point", "Laugh and point", "laugh and point .jpg"),
)

ORIGINAL_PROFILE_ID = "original"
ORIGINAL_PROFILE_NAME = "Original"
# A new library starts with the built-in gestures and no profile; the
# first-run assistant offers the store packs (see packsource). Libraries made
# by an earlier version start with this empty profile, which is removed when
# the first pack is installed from the assistant.
STARTER_PROFILE_ID = "mi-perfil"
STARTER_PROFILE_NAME = "Mi perfil"

# ``library init --original`` (and libraries created before packs existed)
# use the legacy memes/ profile, which is the "original" pack of the official store, so a newer
# version published there shows up as an update
ORIGINAL_PACK = {"id": "original", "version": "1.0.0", "source": "CesarXiu/gesture-studio-store"}
ORIGINAL_NEUTRAL_IMAGE = "pokercat"
# one image per gesture (the first variant of the prototype's random choice)
ORIGINAL_BINDINGS = {
    "rockstar": "cat",
    "oneFingerUp": "profcat",
    "fist": "punchcat",
    "shhh": "shhcat",
    "muehehe": "muehehe",
    "uwuCat": "uwucat",
    "handCoverFace": "hand-cover-face",
    "twoHandsOnHead": "two-hands-on-head",
    "handStretchedOut": "hand-stretched-out",
    "sideEyeCat": "side-eye-cat",
    "sideEyeCatFlip": "side-eye-cat-flipped",
}

# ---- legacy mapping used by the prototypes (gesture_meme.py, obs_overlay.py)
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

# gestures whose meme is a video, not a still image (prototypes)
VIDEO_GESTURES = {"spinCat"}
