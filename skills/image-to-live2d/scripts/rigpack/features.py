"""Bind artboard-space facial layers. Positive screen Y is down. L/R belong to the actor."""
from math import isfinite
import warnings
from . import eye_effects

# Blend the smiling closure between these two expression keys.
_SMILE_START, _SMILE_FULL = .68, .95
_NOSE_VIEWS = ("front", "left", "right")


def _number(v, label):
    if type(v) not in (int, float) or not isfinite(v):
        raise ValueError(f"features: {label} must be finite numbers")
    return v


def _points(points, label, pair=False):
    if (not isinstance(points, (list, tuple)) or len(points) < 2 or
            (pair and len(points) != 2) or
            any(not isinstance(p, (tuple, list)) or len(p) != 2 for p in points)):
        raise ValueError(f"features: {label} must be {'2 points' if pair else 'a list'} of [x,y]")
    for x, y in points:
        _number(x, label)
        _number(y, label)
    if any(b[0] <= a[0] for a, b in zip(points, points[1:])):
        raise ValueError(f"features: order {label} from screen left to right")
    return points


def _sample(points, x):
    for (a, b), (c, d) in zip(points, points[1:]):
        if x < c:
            return b + (d-b) * max(0, (x-a)/(c-a))
    return points[-1][1]


class _Span:
    """Chord between two corners, and the optional artist-traced closed seam."""
    def __init__(self, item, label, bend):
        (l, t), (r, b) = _points(item.get("corners"), label+".corners", True)
        self.width = r-l
        self.slope = (b-t)/self.width
        self.cx, self.cy = (l+r)*.5, (t+b)*.5
        self.curve = _points(item["seal"], label+".seal") if "seal" in item else None
        self.bend = bend * self.width
        self.step = item.get("step", max(1, round(self.width / 24)))
        if type(self.step) is not int or self.step < 1:
            raise ValueError(f"features: {label}.step must be an integer of 1 or more")

    def at(self, x):
        u = (x-self.cx)*2/self.width
        mid = max(0, 1-u*u)
        chord = self.cy + (x-self.cx)*self.slope
        seam = _sample(self.curve, x) if self.curve else chord+self.bend*mid
        return mid, seam


# With expression_guide, the measured profile uses a wider travel on the expression axes.
# Without it, and on unmeasured channels, the poses keep their default travel.
_BROW_Y, _BROW_TILT, _SLANT, _BEND = .38, .23, .36, .34


def _fit_pose(features, tag, pose):
    guide = features.get("expression_guide")
    if guide is None:
        return pose
    label = "expression_guide." + tag
    sample = guide["poses"].get(tag, {})
    base = guide["neutral"]
    if not isinstance(sample, dict) or set(sample) - {"mouth", "brow", "lid"}:
        raise ValueError(label+" takes the mouth, brow and lid measurements")

    def pair(items, key):
        vals = items.get(key)
        if not isinstance(vals, (list, tuple)) or len(vals) != 2:
            raise ValueError(label+"."+key+" needs 2 numbers")
        return tuple(_number(z, label+"."+key) for z in vals)

    def positive(n, key):
        if _number(n, label+"."+key) <= 0:
            raise ValueError(label+"."+key+" must be positive")
        return n

    def put(k, v):
        if k in pose:
            pose[k] = max(-1., min(1., v))
            if abs(v) > 1 + 1e-6:
                warnings.warn(f"{label}: {k} exceeded its range, so {v:.3g} was limited to {pose[k]:g}. Check the references and the preview")

    # Invert the wider range for unmeasured channels. Form also changes width.
    for k, factor in (("ParamBrowY", .085/_BROW_Y), ("ParamBrowAngle", .064/_BROW_TILT),
                      ("ParamBrowAsymmetry", .085/_BROW_Y)):
        if k in pose:
            pose[k] *= factor
    if "mouth" in sample:
        if "mouth" not in features:
            raise ValueError(label+": there is no matching mouth material")
        span = _Span(features["mouth"], "mouth", .025)
        if not span.curve:
            raise ValueError(label+": mouth.seal is needed to apply the curve")
        w, bend = pair(sample, "mouth")
        normal = positive(base.get("mouth_width"), "mouth_width")
        scale = positive(w, "mouth") / normal
        # Work relative to the artwork's actual seam, including a smile at rest.
        rest = (span.at(span.cx)[1] - span.cy)/span.width
        put("ParamMouthForm", (bend/normal - rest)/_BEND)
        put("ParamMouthSize", (scale - 1 - .075*pose["ParamMouthForm"])/.3)
    elif "ParamMouthForm" in pose:
        old = pose["ParamMouthForm"]
        pose["ParamMouthForm"] *= .13/_BEND
        put("ParamMouthSize", pose["ParamMouthSize"] + .075*(old-pose["ParamMouthForm"])/.3)
    if "brow" in sample or "lid" in sample:
        width = positive(base.get("eye_width"), "eye_width")
    if "brow" in sample:
        if not any("brow" in eye for eye in features.get("eyes", {}).values()):
            raise ValueError(label+": the measurement needs split eyebrows")
        inner, outer = [(v-u)/width for v,u in zip(pair(sample,"brow"), pair(base,"brow"))]
        put("ParamBrowY", -(inner+outer)/2/_BROW_Y)
        put("ParamBrowAngle", (outer-inner)/2/_BROW_TILT)
    if "lid" in sample:
        high, slope = pair(sample, "lid")
        normal, flat = pair(base, "lid")
        shrink = 1 - positive(high, "lid")/positive(normal, "neutral.lid")
        put("ParamLidSlant", (flat-slope)*2/width/_SLANT)
        for side, item in features.get("eyes", {}).items():
            if "lower" not in item:
                continue
            span = _Span(item, "eyes."+side, .055)
            size = (_sample(item["bottom"], span.cx)-_sample(item["top"], span.cx))/span.width
            # Keep a normal blink even when the open upper lid comes down.
            smile = min(_SMILE_START, max(-1., 4*shrink))
            put("ParamEye"+side+"Smile", smile)
            put("ParamEye"+side+"Lower", max(.22, size)*(shrink-.25*smile)/.058)
    return pose


def _lash_scale(outside, lift_arc):
    """Taper an outer wing without detaching the roots from the rim."""
    wing = min(1, max(0, (outside-.22)*5))
    return .58-.34*wing + lift_arc*(.23-.09*wing)


def _eye(side, item, add, parent, fit=False, slant=False, effects=(), smile_lift=False):
    label = f"eyes.{side}"
    span = _Span(item, label, .055)
    width = span.width
    opened, smile = f"ParamEye{side}Open", f"ParamEye{side}Smile"
    gaze = ["ParamEyeBallX", "ParamEyeBallY", "ParamEyeLook"]
    lids = [opened, smile] + (["ParamLidSlant"] if slant else [])
    split = "white" in item
    curve = None
    if "smile_seal" in item:
        if not split or "smile_lash" in item:
            raise ValueError(f"features: {label}.smile_seal needs split lashes without a separate smile_lash")
        curve = _points(item["smile_seal"], label+".smile_seal")
    if split:
        top = _points(item.get("top"), label+".top")
        center = item.get("iris_center", (span.cx, span.cy))
        if not isinstance(center, (list, tuple)) or len(center) != 2:
            raise ValueError(f"features: {label}.iris_center must be [x,y]")
        cx, cy = (_number(v, label+".iris_center") for v in center)
    lower = "lower" in item
    moving_lids = lids + (["ParamSmileLift"] if smile_lift and lower else [])
    if lower:
        bottom = _points(item.get("bottom"), label+".bottom")
        lift = f"ParamEye{side}Lower"
    travel = item.get("travel", [width*.065, width*.035] if split else [width*.04, width*.02])
    if (not isinstance(travel, (list, tuple)) or len(travel) != 2 or
            any(not 0 <= _number(a, label+".travel") <= width*.25 for a in travel)):
        raise ValueError(f"features: {label}.travel must be [horizontal px, vertical px], up to 1/4 of the eye width")

    def look(p):
        aim = p["ParamEyeLook"]
        dx = travel[0]*(p["ParamEyeBallX"]*(1-abs(aim))+aim)
        dy = travel[1]*(.4*abs(aim)-(1-.4*abs(aim))*p["ParamEyeBallY"])
        return dx, dy+span.slope*dx

    def joy(p):
        return min(1., max(0., (p[smile]-_SMILE_START)/(_SMILE_FULL-_SMILE_START)))

    def lid(x, y, p, edge=None):
        a, s = p[opened], p[smile]
        mid, seam = span.at(x)
        shut = seam - s*.135*width*mid
        # Carry the same lashes, sclera and lower rim towards one closed curve.
        lift_arc = joy(p) if curve else 0.
        if lift_arc:
            shut += lift_arc*(_sample(curve,x)-shut)
        if edge == "upper":
            # Taper the outer wing at closure, leaving the free edge attached.
            thickness = .8
            if lower:
                outside = (1 if side == "L" else -1)*(x-span.cx)/width
                thickness = _lash_scale(outside, lift_arc)
            closed = shut + (y-_sample(top, x))*thickness
        elif edge == "lower":
            closed = shut + (y-_sample(bottom, x))*.46
        else:
            closed = shut + .015*(y-seam)
        bend = .038*width-.25*(y-seam)
        full = y + s*mid*bend
        if smile_lift and lower:
            # Keep the resting upper arc and lift the lower rim in proportion
            # to the painted opening. The closed seam remains independent.
            full -= p["ParamSmileLift"]*mid*(_SMILE_FULL*bend + .16*(y-_sample(top, x)))
        if slant:
            # Shear both rims and their mask equally. A blink returns to the seal.
            u=max(-.5,min(.5,(x-span.cx)/width))
            full += (1 if side=="L" else -1)*_SLANT*u*width*p["ParamLidSlant"]
        if lower and edge != "upper":
            # Move the sclera and its lower rim together. The upper boundary stays fixed.
            high = _sample(top, x)
            weight = min(1, max(0, (y-high)/max(.22*width, _sample(bottom, x)-high)))
            full -= .058*width*mid*p[lift]*weight
        return x, full + (closed-full)*(1-a)

    def one_piece(x, y, p):
        # A small local displacement keeps the corners pinned on unsplit art.
        dx, dy = look(p)
        mid, _ = span.at(x)
        return lid(x+mid*mid*dx, y+mid*mid*dy, p)

    def iris(x, y, p, layer="iris"):
        dx, dy = look(p)
        scale = .12*p["ParamIrisScale"]
        if layer == "pupil":
            scale += .26*p["ParamPupilSize"]
        elif layer == "glint":
            # A reflection travels less than the pupil across the cornea.
            dx *= .78
            dy = .78*dy-.023*width*p["ParamEyeLight"]
        return x+dx+scale*(x-cx), y+dy+scale*(y-cy)

    def stroke(x, y, p):
        mid, _ = span.at(x)
        return x, y-p[smile]*width*.135*mid

    def visible(p):
        return min(1, p[opened]/.16)

    def closed_line(p):
        return max(0, 1-p[opened]/.32)

    def smiling(p):
        if "smile_lash" not in item:
            return 0.
        return joy(p) * (1-visible(p) if split else closed_line(p))

    if split:
        aperture = moving_lids+[lift] if lower else moving_lids
        add(item["white"], aperture, lid, opacity=visible, step=span.step, par=parent)
        pupil = gaze+[opened, "ParamIrisScale"]
        add(item["iris"], pupil, iris, opacity=visible,
            mask=item["white"], step=span.step*2, par=parent)
        dull, star = "ParamEyeDull", "ParamEyeStar"
        if "dull" in effects:
            add(item["dull_iris"], pupil+[dull], iris, opacity=lambda p: visible(p)*p[dull],
                mask=item["white"], step=span.step*2, par=parent)
        def normal(p):
            return visible(p) * (1-p.get(dull, 0)) * (1-p.get(star, 0))
        switches = [eye_effects.AXES[k][0] for k in effects if k in ("dull", "star")]
        for layer, axis in (("pupil", "ParamPupilSize"), ("glint", "ParamEyeLight")):
            if layer in item:
                add(item[layer], pupil+[axis]+switches, lambda x, y, p, k=layer: iris(x, y, p, k),
                    opacity=normal, mask=item["white"], step=span.step*2, par=parent)
        if "dull" in effects:
            add(item["dull_pupil"], pupil+["ParamPupilSize", dull],
                lambda x, y, p: iris(x, y, p, "pupil"), opacity=lambda p: visible(p)*p[dull],
                mask=item["white"], step=span.step*2, par=parent)
        if "star" in effects:
            add(item["star"], pupil+[star], iris, opacity=lambda p: visible(p)*p[star],
                mask=item["white"], step=span.step*2, par=parent)
        if lower:
            add(item["lower"], aperture, lambda x, y, p: lid(x, y, p, "lower"),
                opacity=visible, step=span.step, par=parent)
        if "tears" in effects:
            def water(x, y, p):
                rim = _sample(bottom, x)
                # The meniscus follows the lower lid. The pool grows down from it.
                u, v = lid(x, rim, p, "lower")
                return u, v + (y-rim)*(.34 + .66*p["ParamTears"])
            add(item["tears"], aperture+["ParamTears"], water,
                opacity=lambda p: p["ParamTears"]*p[opened], step=span.step, par=parent)
        if "crease" in item:
            def crease(x,y,p):
                top_y=_sample(top,x)
                _,moving=lid(x,top_y,p,"upper")
                return x,y+(moving-top_y)/2
            def fold(p):
                return p[opened]+.38*joy(p)*(1-p[opened]) if curve else p[opened]
            add(item["crease"],moving_lids,crease,opacity=fold,step=span.step,par=parent)
        add(item["lash"], moving_lids, lambda x, y, p: lid(x, y, p, "upper"),
            opacity=lambda p: 1-smiling(p), step=span.step, par=parent)
    else:
        add(item["open"], lids+gaze, one_piece, opacity=visible, step=span.step, par=parent)
        add(item["closed"], lids, stroke, opacity=lambda p: closed_line(p)-smiling(p),
            step=span.step, par=parent)
    if "smile_lash" in item:
        # Already drawn in the closed pose. Only inherit the head warp.
        add(item["smile_lash"], lids, opacity=smiling, step=span.step, par=parent)

    if "brow" in item:
        def brow(x, y, p):
            u = max(-1, min(1, (x-span.cx)*2/width))
            direction = 1 if side == "L" else -1
            lift = p["ParamBrowY"] + direction*.6*p["ParamBrowAsymmetry"]
            tilt = direction*u*p["ParamBrowAngle"]
            if fit:
                return x, y+width*(_BROW_TILT*tilt-_BROW_Y*lift)
            return x, y+width*(.064*tilt-.085*lift)

        add(item["brow"], ["ParamBrowY", "ParamBrowAngle", "ParamBrowAsymmetry"],
            brow, step=span.step*2, par=parent)


def _mouth(item, model, add, parent, fit=False):
    span = _Span(item, "mouth", .025)
    original = _number(item.get("open_at", 1), "mouth.open_at")
    rest = _number(item.get("rest", 0), "mouth.rest")
    if not .35 <= original <= 1 or not 0 <= rest <= 1:
        raise ValueError("features: mouth.open_at must be 0.35 to 1, and mouth.rest 0 to 1")
    opened, form, size = "ParamMouthOpenY", "ParamMouthForm", "ParamMouthSize"
    ids = [opened, form, size]
    # Opacity handoff finishes before the key carrying the unmodified open art.
    fade = .28*original
    opaque = .12*original
    # Keep distinct key positions in the 32-bit runtime, even for rounded inputs.
    keys = [0, opaque, fade, original]
    if original < 1-1e-6:
        keys.append(1)
    else:
        original = keys[-1] = 1
    closest = min(keys, key=lambda v: abs(v-rest))
    if abs(rest-closest) < 1e-6:
        rest = closest
    else:
        keys.append(rest)
    model.param(opened, sorted(keys), rest)
    model.param(form, [-1, 0, 1], 0)
    model.param(size, [-1, 0, 1], 0)

    def lips(x, y, p, line=False):
        mid, seam = span.at(x)
        s = p[form]
        dx = (x-span.cx)*(.075*s+.3*p[size])
        if fit:
            dy = span.slope*dx + s*span.width*_BEND*(mid-.10/.13)
        else:
            dy = span.slope*dx + s*span.width*(.13*mid-.10)
        if not line:
            # Scale only distance to the seam. Neutral corners and angle stay put.
            dy += (y-seam)*(max(.012, p[opened]/original)-1)
        return x+dx, y+dy

    def visible(p):
        return min(1, p[opened]/opaque)

    add(item["open"], ids, lips, opacity=visible, step=span.step, par=parent)
    if "tongue" in item:
        axis = "ParamTongueY"
        model.param(axis, [-1, 0, 1], 0)
        floor = _points(item["bottom"], "mouth.bottom") if "bottom" in item else None

        def tongue(x, y, p):
            u, v = lips(x, y, p)
            mid, _ = span.at(x)
            a = p[opened]/original
            # Let the tongue drop behind the lip as the mouth closes.
            if floor:
                mid *= min(1, max(0, (_sample(floor, x)-y)/(.32*span.width)))
            return u, v + mid*span.width*a*(.15*(1-a)-.085*p[axis])

        add(item["tongue"], ids+[axis], tongue, opacity=visible,
            mask=item["open"], step=span.step, par=parent)
    if "rim" in item:
        add(item["rim"], ids, lips, opacity=visible, step=span.step, par=parent)
    add(item["closed"], ids, lambda x, y, p: lips(x, y, p, True),
        opacity=lambda p: max(0, 1-p[opened]/fade), step=span.step, par=parent)


def _expressions(active):
    def pose(form, size, smile, brow, tilt, asym=0, iris=0, look=0, cheek=0):
        values = dict(ParamMouthForm=form, ParamMouthSize=size,
                      ParamEyeLSmile=smile, ParamEyeRSmile=smile,
                      ParamBrowY=brow, ParamBrowAngle=tilt,
                      ParamBrowAsymmetry=asym, ParamIrisScale=iris, ParamEyeLook=look,
                      ParamPupilSize=iris*.76, ParamEyeLight=brow*.7,
                      ParamEyeLLower=.34*smile+.16*asym, ParamEyeRLower=.34*smile-.16*asym,
                      ParamTongueY=.56*form, ParamCheek=cheek)
        return {k: v for k, v in values.items() if k in active}

    # Leave blink, lip sync and idle gaze free even with a sustained expression.
    return {
        "happy":       pose(1, .48, _SMILE_FULL, .48, .1, iris=.24, cheek=.45),
        "gentle":      pose(.45, .02, .36, .15, .24, iris=.15, cheek=.18),
        "surprise":    pose(-.15, -.9, -.95, 1, 0, iris=-.85),
        "sad":         pose(-.95, -.25, .3, -.1, 1, iris=.25),
        "serious":     pose(-.32, -.14, .08, -.46, -.45, iris=-.15),
        "embarrassed": pose(.08, -.48, .68, .17, .44, -.36, .36, .65, cheek=1),
        "thinking":    pose(-.24, -.42, .18, .18, .22, .84, 0, -.75),
        "angry":       pose(-.86, .3, .5, -.54, -1, iris=-.4),
    }


def source_hidden(cfg):
    """Draw the original face in the composite and editable PSD."""
    hidden = {item[k] for item in cfg.get("eyes", {}).values()
              for k in ("closed", "smile_lash", "lid_skin") if k in item}
    if "nose" in cfg:
        hidden.update(cfg["nose"][k] for k in ("left", "right"))
    if "blush" in cfg:
        hidden.add(cfg["blush"])
    hidden.update(cfg.get("shade",{}).values())
    if cfg.get("eye_shadow"):
        hidden.add(cfg["eye_shadow"])
    for effect in eye_effects.configure(cfg):
        for eye in cfg["eyes"].values():
            hidden.update(eye[k] for k in eye_effects.LAYERS[effect])
    mouth = cfg["mouth"]
    state = mouth.get("source_state", "open")
    if state not in ("open", "closed"):
        raise ValueError("mouth.source_state must be open or closed")
    hidden.add(mouth["closed" if state == "open" else "open"])
    if state == "closed":
        hidden.update(mouth[k] for k in ("tongue","rim") if k in mouth)
    return hidden


def build(cfg, model, add, parent):
    """Register parameters and ordered layers. Callbacks are evaluated after build()."""
    if not isinstance(cfg, dict):
        raise ValueError("features must be an object")
    eyes = cfg.get("eyes", {})
    if not isinstance(eyes, dict) or set(eyes) - {"L", "R"}:
        raise ValueError("The keys of features.eyes are L / R")
    effects = eye_effects.configure(cfg)
    items = []
    for side, item in eyes.items():
        if not isinstance(item, dict):
            raise ValueError(f"features.eyes.{side} must be an object")
        detail = [k for k in ("pupil", "glint", "lower", "crease") if k in item]
        split = bool(detail) or any(k in item for k in ("white", "iris", "lash", "top", "bottom", "iris_center"))
        if split and ("open" in item or "closed" in item):
            raise ValueError(f"features.eyes.{side} mixes the split and single versions")
        keys = ["white", "iris", "lash"]+detail if split else ["open", "closed"]
        keys.extend(key for effect in effects for key in eye_effects.LAYERS[effect])
        if "lid_skin" in item and (not split or "skin" not in cfg):
            raise ValueError("lid_skin needs a split eye and features.skin")
        items.append((item, keys + [k for k in ("smile_lash", "lid_skin", "brow") if k in item], "eyes."+side))
    if "mouth" in cfg:
        mouth = cfg["mouth"]
        if not isinstance(mouth, dict):
            raise ValueError("features.mouth must be an object")
        items.append((mouth, ["open", "closed"]+[k for k in ("tongue", "rim") if k in mouth], "mouth"))
    if "nose" in cfg:
        if not isinstance(cfg["nose"], dict) or set(cfg["nose"]) != set(_NOSE_VIEWS):
            raise ValueError("Give the 3 pictures front, left and right in features.nose")
        items.append((cfg["nose"], _NOSE_VIEWS, "nose"))
    shade=cfg.get("shade",{})
    if not isinstance(shade,dict) or set(shade)-{"left","right","up","down"} or (shade and "skin" not in cfg):
        raise ValueError("features.shade is the extra left-right and up-down shading laid over skin")
    items.append((shade, list(shade), "shade"))
    if "eye_shadow" in cfg and "skin" not in cfg:
        raise ValueError("features.eye_shadow needs features.skin for clipping")
    items.append((cfg, [k for k in ("skin", "blush", "eye_shadow") if k in cfg], ""))
    used = set()
    for item, keys, label in items:
        for key in keys:
            name = item.get(key) if isinstance(item, dict) else None
            if not isinstance(name, str) or not name.strip() or name in used:
                path = ".".join(filter(None, [label, key]))
                raise ValueError(f"features.{path} needs part names with no duplicates")
            used.add(name)

    if "skin" in cfg:
        add(cfg["skin"], par=parent)
        for side, eye in eyes.items():
            if "lid_skin" in eye:
                opened = f"ParamEye{side}Open"
                add(eye["lid_skin"], [opened], opacity=lambda p, k=opened: min(1., 2*(1-p[k])),
                    mask=cfg["skin"], par=parent)
    for view,key in shade.items():
        axis="ParamAngleX" if view in ("left","right") else "ParamAngleY"
        sign=1 if view in ("right","up") else -1
        add(key,[axis],opacity=lambda p,k=axis,s=sign: max(0,min(1,s*p[k]/(20 if k=="ParamAngleX" else 30))),
            mask=cfg["skin"],par=parent)
    if "nose" in cfg:
        # Screen left is negative. Angle keys are owned by the head deformer.
        for view, sign in zip(_NOSE_VIEWS, (0, -1, 1)):
            def weight(p, direction=sign):
                yaw = max(-1, min(1, p["ParamAngleX"]/20))
                return max(0, direction*yaw) if direction else 1-abs(yaw)
            add(cfg["nose"][view], ["ParamAngleX"], opacity=weight, par=parent)
    active = set()
    if eyes:
        active.update(["ParamEyeBallX", "ParamEyeBallY", "ParamEyeLook"])
    if any("white" in item for item in eyes.values()):
        active.add("ParamIrisScale")
    for side, item in eyes.items():
        if "pupil" in item:
            active.add("ParamPupilSize")
        if "glint" in item:
            active.add("ParamEyeLight")
        if "lower" in item:
            active.add(f"ParamEye{side}Lower")
    if any("brow" in item for item in eyes.values()):
        active.update(["ParamBrowY", "ParamBrowAngle", "ParamBrowAsymmetry"])
    guide = cfg.get("expression_guide")
    fit = guide is not None
    slant = False
    if fit:
        from .extra_faces import available
        if not isinstance(guide, dict) or not isinstance(guide.get("neutral"), dict) or not isinstance(guide.get("poses"), dict):
            raise ValueError("features.expression_guide needs neutral and poses")
        samples = guide["poses"]
        if not samples or set(samples) - set(_expressions(set())) - set(available()):
            raise ValueError("Give supported expression names in expression_guide.poses")
        slant = any(isinstance(v, dict) and "lid" in v for v in samples.values())
        if slant and not any("lower" in item for item in eyes.values()):
            raise ValueError("The eyelid measurement needs lower and bottom")
    if slant:
        active.add("ParamLidSlant")
    for pid in sorted(active):
        model.param(pid, [-1, 0, 1], 0)
    if "blush" in cfg:
        model.param("ParamCheek", [0, 1], 0)
        active.add("ParamCheek")
        add(cfg["blush"], ["ParamCheek"], opacity=lambda p: p["ParamCheek"], par=parent)
    for effect in effects:
        axis, label = eye_effects.AXES[effect]
        model.param(axis, [0, 1], 0, label=label)
    smile_lift = cfg.get("smile_lift", False)
    if type(smile_lift) is not bool:
        raise ValueError("features.smile_lift must be true or false")
    smile_lift = smile_lift and any("lower" in item for item in eyes.values())
    if smile_lift:
        model.param("ParamSmileLift", [0, 1], 0, label="笑顔の目元")
    for side, item in eyes.items():
        smile = f"ParamEye{side}Smile"
        active.add(smile)
        model.param(f"ParamEye{side}Open", [0, .16, .32, 1], 1)
        keys = [-1, 0, _SMILE_START, _SMILE_FULL, 1] if "smile_lash" in item or "smile_seal" in item else [-1, 0, 1]
        model.param(smile, keys, 0)
        _eye(side, item, add, parent, fit, slant and "lower" in item, effects, smile_lift)
    if cfg.get("eye_shadow"):
        axis = "ParamEyeShadow"
        model.param(axis, [0, 1], 0, label="目元の影")
        add(cfg["eye_shadow"], [axis], opacity=lambda p: p["ParamEyeShadow"],
            step=6, mask=cfg["skin"], par=parent)
        model.multiply_layers = {"ArtMesh" + cfg["eye_shadow"]}
    if "mouth" in cfg:
        _mouth(cfg["mouth"], model, add, parent, fit)
        active.update(["ParamMouthForm", "ParamMouthSize"])
        if "tongue" in cfg["mouth"]:
            active.add("ParamTongueY")
    poses = _expressions(active) if active else {}
    if fit:
        for tag, values in poses.items():
            if slant:
                values["ParamLidSlant"] = 0.
            _fit_pose(cfg, tag, values)
    if smile_lift and not (fit and "lid" in samples.get("happy", {})):
        poses["happy"]["ParamSmileLift"] = 1
    return poses
