"""Read action names and validate the labels shown alongside them."""
import re
import unicodedata

from model_package import require

CUSTOM_ID = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*")
ROLES = ("speaker", "listener", "any")


def expression_id(name):
    """Recover a production cue or custom ID and leave other expression names intact."""
    if not name.startswith("NOLANG_E_"):
        return name
    tag = name.removeprefix("NOLANG_E_")
    return tag if tag.startswith("custom_") else tag.removesuffix("_01")


def held_expressions(refs):
    """Switch between all expressions except effects marked as always on."""
    return [e["Name"] for e in refs.get("Expressions", []) if not e["Name"].startswith("NOLANG_P")]


def is_custom_id(value):
    return isinstance(value, str) and CUSTOM_ID.fullmatch(value) is not None


def _plain_text(value, path):
    require(isinstance(value, str) and value.strip(), path + " must be non-empty text")
    require(not any(unicodedata.category(ch) == "Cc" for ch in value.strip()),
            path + " cannot contain control characters such as line breaks or tabs")


def validate_entries(entries, key, *, motion=False):
    """Check structure without imposing the upload limits of a particular app."""
    require(isinstance(entries, dict), key + " must be an object")
    allowed = {"Label", "Description", "Role"} if motion else {"Label", "Description"}
    for tag, spec in entries.items():
        path = f"{key}.{tag}"
        require(is_custom_id(tag), f"{path}: invalid ID. Use lowercase letters and digits joined by single underscores")
        require(isinstance(spec, dict), path + " must be an object")
        extra = set(spec) - allowed
        require(not extra, f"{path}: unknown items {sorted(extra)}")
        labels = spec.get("Label")
        require(isinstance(labels, dict) and labels, path + ".Label needs display names per language")
        for lang, label in labels.items():
            _plain_text(label, f"{path}.Label.{lang}")
        if "Description" in spec:
            _plain_text(spec["Description"], path + ".Description")
        if motion:
            require(spec.get("Role", "any") in ROLES, path + ".Role must be speaker / listener / any")
    return entries
