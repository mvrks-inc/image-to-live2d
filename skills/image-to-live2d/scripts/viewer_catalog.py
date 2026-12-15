"""What the viewer lists, read from the model itself: expressions, gestures, reactions and idles from the
.model3.json, parameter names from the .cdi3.json, and the controls shown up front (the page adds
standard names for the remaining parameter IDs, which only the Core knows).

Nothing here fixes how many expressions or gestures a model has. A model with added gestures,
expressions or motion groups shows them all. Names come from the model's labels and display
info, then from the tables below for standard tags and IDs, and last from the name or file.
"""
import re
from pathlib import PurePosixPath

from acting_set import MOTION_TAGS as REACTION_TAGS
from model_package import motion_name

EXPRESSION_KEYS = "1234567890"            # the first is the normal face
GESTURE_KEYS = "QWERTYUIOPASDFGHJKLZXCVBNM"

# Standard expression and gesture tags.
TAGS = {
    "happy": ("笑顔", "Happy"), "amused": ("楽しい", "Amused"), "proud": ("得意げ", "Proud"),
    "sad": ("悲しみ", "Sad"), "disappointed": ("がっかり", "Disappointed"), "angry": ("怒り", "Angry"),
    "annoyed": ("いらいら", "Annoyed"), "fear": ("こわい", "Fear"), "surprise": ("驚き", "Surprise"),
    "disgust": ("いや", "Disgust"), "gentle": ("穏やか", "Gentle"), "excited": ("大喜び", "Excited"),
    "thinking": ("考え中", "Thinking"), "embarrassed": ("照れ", "Embarrassed"), "confused": ("困惑", "Confused"),
    "tired": ("疲れ", "Tired"), "serious": ("真剣", "Serious"), "love": ("好き", "Love"),
    "sweating": ("焦り", "Sweating"),
    "point": ("指さし", "Point"), "nod": ("うなずく", "Nod"), "shake_head": ("首を振る", "Head shake"),
    "bow": ("お辞儀", "Bow"), "wave": ("手を振る", "Wave"), "clap": ("拍手", "Clap"),
    "thumbs_up": ("いいね", "Thumbs up"), "thumbs_down": ("だめ", "Thumbs down"),
    "fist_pump": ("ガッツポーズ", "Fist pump"), "facepalm": ("頭を抱える", "Facepalm"),
    "head_tilt": ("首かしげ", "Head tilt"), "jump": ("ジャンプ", "Jump"), "spin": ("回る", "Spin"),
    "shrug": ("肩をすくめる", "Shrug"), "emphasize": ("強調", "Emphasize"),
}
IDLES = {"S": ("話す時", "While speaking"), "L": ("聞く時", "While listening"),
         "SL": ("話す時・聞く時", "Speaking and listening")}

# The controls shown up front, in groups. Only the IDs the model has are shown.
LAYOUT = [
    {"title": ("顔", "Face"),
     "pads": [[("顔の向き", "Head"), "ParamAngleX", "ParamAngleY"], [("視線", "Gaze"), "ParamEyeBallX", "ParamEyeBallY"]],
     "sliders": ["ParamAngleZ"]},
    {"title": ("目と口", "Eyes and mouth"),
     "sliders": ["ParamEyeLOpen", "ParamEyeROpen", "ParamEyeLSmile", "ParamEyeRSmile", "ParamBrowY", "ParamBrowAngle",
                 "ParamMouthOpenY", "ParamMouthForm", "ParamIrisScale", "ParamCheek"]},
    {"title": ("体と髪", "Body and hair"),
     "sliders": ["ParamBodyAngleX", "ParamLean", "ParamTurn", "ParamShrug", "ParamBreath", "ParamSkirtLag"]},
]


def pair(ja, en):
    return {"ja": ja, "en": en}


def declarations(settings, key):
    """Read labels from either model format, preferring the plain key."""
    result = {}
    for field in ("Nolang" + key, key):
        if isinstance(settings.get(field), dict):
            result.update(settings[field])
    return result


def label(declared, tag, fallback):
    """A {ja, en} name: the model's Label declaration, then the standard tag, then the fallback."""
    lab = declared.get(tag, {}).get("Label") if isinstance(declared.get(tag), dict) else None
    if isinstance(lab, dict):
        names = {k: v.strip() for k, v in lab.items() if isinstance(v, str) and v.strip()}
        if names:
            ja = names.get("ja") or names.get("en") or next(iter(names.values()))
            return pair(ja, names.get("en") or ja)
    if tag in TAGS:
        return pair(*TAGS[tag])
    return pair(fallback, fallback)


def stem(path):
    return re.sub(r"\.(motion3|exp3)\.json$", "", PurePosixPath(path).name, flags=re.I)


def expression_tag(name, declared):
    """Use the original name, or resolve a tagged name with a variant suffix."""
    if name.startswith("NOLANG_P"):
        return None
    if not name.startswith("NOLANG_E_"):
        return name
    rest = name.removeprefix("NOLANG_E_")
    for tag in sorted(declared, key=len, reverse=True):
        if rest == tag or rest.startswith(tag + "_"):
            return tag
    return rest.split("_")[0] if rest.split("_")[0] in TAGS else rest


def readable(tag):
    """Turn an expression ID into a button label without changing its playback name."""
    text = re.sub(r"[_-]+", " ", tag.removeprefix("custom_")).strip()
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return text[:1].upper() + text[1:] if text else tag


# Words in file names that tell apart several files of one tag (point, point_left, point_right).
WORDS = {"left": ("左", "left"), "right": ("右", "right"), "l": ("左", "left"), "r": ("右", "right"),
         "up": ("上", "up"), "down": ("下", "down"), "front": ("前", "front"), "back": ("後ろ", "back"),
         "big": ("大きく", "big"), "small": ("小さく", "small"), "fast": ("速く", "fast"), "slow": ("ゆっくり", "slow"),
         "long": ("長く", "long"), "short": ("短く", "short"), "brief": ("短く", "brief"),
         "soft": ("弱く", "soft"), "strong": ("強く", "strong")}


def suffix(item):
    """("", "") for the plain file of a tag, a {ja, en} pair the file name tells, or None if it tells nothing."""
    s, tag = stem(item["file"]), item.get("tag") or ""
    rest = s[len(tag):] if tag and s.lower().startswith(tag.lower()) else s
    words = [w for w in re.split(r"[_\-\s.]+", rest) if w]
    if not words:
        return ("", "")
    if all(w.isdigit() for w in words):
        return (" ".join(words), " ".join(words))
    if all(w.lower() in WORDS for w in words):
        return ("・".join(WORDS[w.lower()][0] for w in words), " ".join(WORDS[w.lower()][1] for w in words))
    return None


def unique(items):
    """Tells apart labels that would otherwise repeat, in the page's words: left and right and the like
    from the file name, else a number. No English is added to a Japanese label."""
    seen = {}
    for it in items:
        seen.setdefault(it["label"]["ja"], []).append(it)
    for same in seen.values():
        if len(same) < 2:
            continue
        tells = [suffix(it) for it in same]
        plain = [i for i, t in enumerate(tells) if t == ("", "")]
        n = 2 if len(plain) == 1 else 1
        for i, (it, t) in enumerate(zip(same, tells)):
            if t == ("", "") and len(plain) == 1:
                continue
            if not t or t == ("", "") or [x for x in tells if x == t][1:]:
                t, n = (str(n), str(n)), n + 1
            ja, en = it["label"]["ja"], it["label"]["en"]
            it["label"] = pair(f"{ja}（{t[0]}）", f"{en} ({t[1]})")
    return items


def catalog(settings, cdi=None):
    """Everything the viewer lists for this model, with names and keys."""
    refs = settings.get("FileReferences") or {}
    exp_decl = declarations(settings, "CustomExpressions")
    mot_decl = declarations(settings, "CustomMotions")
    expressions = []
    for i, e in enumerate(refs.get("Expressions") or []):
        if not isinstance(e, dict) or not isinstance(e.get("File"), str):
            continue
        name = e.get("Name")
        if not isinstance(name, str) or not name.strip():
            name = stem(e["File"])
        tag = expression_tag(name, exp_decl) or stem(e["File"])
        expressions.append({"index": i, "name": name, "file": e["File"], "tag": tag,
                            "label": label(exp_decl, tag, readable(tag))})
    unique(expressions)
    for k, x in enumerate(expressions):
        x["key"] = EXPRESSION_KEYS[k + 1] if k + 1 < len(EXPRESSION_KEYS) else ""

    idles, gestures = [], []
    for group, entries in (refs.get("Motions") or {}).items():
        for i, e in enumerate(entries or []):
            if not isinstance(e, dict) or not isinstance(e.get("File"), str):
                continue
            tag = motion_name(e)
            item = {"group": group, "index": i, "file": e["File"], "tag": tag}
            if group.lower() == "idle":
                item["label"] = pair(*IDLES[tag]) if tag in IDLES else pair(tag, tag)
                idles.append(item)
            else:
                item["label"] = label(mot_decl, tag, tag)
                item["reaction"] = tag in REACTION_TAGS
                gestures.append(item)
    unique(gestures)
    for k, g in enumerate(gestures):
        g["key"] = GESTURE_KEYS[k] if k < len(GESTURE_KEYS) else ""

    names, groups = {}, {}
    for g in (cdi or {}).get("ParameterGroups") or []:
        if isinstance(g, dict) and g.get("Id") and g.get("Name"):
            groups[g["Id"]] = g["Name"]
    member = {}
    for p in (cdi or {}).get("Parameters") or []:
        if not isinstance(p, dict) or not p.get("Id"):
            continue
        if p.get("Name") and p["Name"] != p["Id"]:
            # A display info file is written in one language: use its name for that language.
            lang = "ja" if re.search(r"[\u3040-\u30ff\u3400-\u9fff]", p["Name"]) else "en"
            names[p["Id"]] = {lang: p["Name"]}
        if p.get("GroupId") in groups:
            member[p["Id"]] = groups[p["GroupId"]]
    layout = [{"title": pair(*g["title"]),
               "pads": [{"label": pair(*lab), "x": x, "y": y} for lab, x, y in g.get("pads", [])],
               "sliders": list(g["sliders"])} for g in LAYOUT]
    return {"normal": {"key": EXPRESSION_KEYS[0], "label": pair("ふつう", "Normal")},
            "expressions": expressions, "idles": idles, "gestures": gestures,
            "params": {"names": names, "groups": member, "layout": layout}}

