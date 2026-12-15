"""Optional held expressions for this skill. Nothing is registered on import."""
from pathlib import Path
from make_motion import read, relative, number


# Same order and neutral conventions as features._expressions. Only these
# channels may be written. Gaze X/Y, blinks and lip opening remain live.
_AXES = (
    "ParamMouthForm", "ParamMouthSize", "ParamEyeLSmile", "ParamEyeRSmile",
    "ParamBrowY", "ParamBrowAngle", "ParamBrowAsymmetry", "ParamIrisScale",
    "ParamEyeLook", "ParamPupilSize", "ParamEyeLight", "ParamEyeLLower",
    "ParamEyeRLower", "ParamTongueY",
)

_PRESETS = {
    "proud": (
        "Raises one eyebrow, firms the mouth and smiles proudly",
        (.78, -.20, .22, .69, .06, -.64, .86, -.10, .12, -.16, .30, .16, .53, .10),
    ),
    "confused": (
        "Shifts the eyebrows unevenly and purses the lips in confusion",
        (-.63, -.78, .42, -.49, .31, .72, -.95, -.36, -.38, -.47, -.18, .32, -.19, -.23),
    ),
    "amused": (
        "Narrows the eyes, raises the lower eyelids and laughs with a wide mouth",
        (.93, .84, 1., .98, .04, .71, -.14, .07, .05, -.10, .26, .89, .86, .73),
    ),
    "excited": (
        "Raises the eyebrows and laughs with big shining eyes, bouncing with joy",
        (.91, .30, -.65, -.65, .93, -.17, .08, .61, 0., .72, .87, -.17, -.17, .41),
    ),
}


def available() -> dict[str, str]:
    return {tag: desc for tag, (desc, _) in _PRESETS.items()}


def generate(build: Path, tag: str) -> dict:
    """Build one exp3 object. Adapt to available layers and measured ranges."""
    if tag not in _PRESETS:
        raise ValueError(f"Unsupported held expression {tag}")
    build = Path(build)
    model, = (build / "export").glob("*.model3.json")
    doc = read(model)
    refs = doc["FileReferences"]
    active = {p["Id"] for p in relative(model, refs["DisplayInfo"])["Parameters"]}
    bounds = {p["id"]: p for p in read(build / "ranges.json")["parameters"]}
    # A reduced rig may have a one-piece eye, no separate tongue or no brow.
    # Never simulate missing features by driving a blink or lip-sync channel.
    for group in doc.get("Groups", []):
        if group["Name"] in ("LipSync", "EyeBlink", "LipSyncConflictParameters"):
            active.difference_update(group["Ids"])
    for group, entries in refs.get("Motions", {}).items():
        if group in ("Idle", "Motion", "Gesture", "Emotion"):
            for entry in entries:
                motion = relative(model, entry["File"])
                active.difference_update(c["Id"] for c in motion["Curves"] if c["Target"] == "Parameter")

    out = []
    expressive = False
    strengths = dict(zip(_AXES, _PRESETS[tag][1], strict=True))
    if (build/"project.json").is_file():
        from .features import _fit_pose
        features = read(build/"project.json").get("features", {})
        if features.get("expression_guide") is not None:
            strengths["ParamLidSlant"] = 0.
            _fit_pose(features, tag, strengths)
    for axis, strength in strengths.items():
        if axis not in active or axis not in bounds:
            continue
        p = bounds[axis]
        lo, rest, hi = (number(p[k], axis) for k in ("minimum", "default", "maximum"))
        if not lo <= rest <= hi:
            raise ValueError(f"The default of {axis} is outside its range")
        if lo == hi:
            continue
        # Scale from the art's neutral position, allowing asymmetric ranges.
        limit = hi if strength >= 0 else lo
        value = min(hi, max(lo, rest + abs(strength) * (limit - rest)))
        expressive |= value != rest
        out.append(dict(Id=axis, Value=value, Blend="Overwrite"))
    if not expressive:
        raise ValueError(f"There are no independent face axes usable for {tag}")
    return dict(Type="Live2D Expression", FadeInTime=.22, FadeOutTime=.24, Parameters=out)
