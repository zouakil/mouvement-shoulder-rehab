"""Transparent 3D guide silhouette drawn over the camera view.

A 3D body (pre-rendered by tools/silhouette_frames/render_frames.py) is blended see-through
over the video. The frames in assets/silhouette/ come from body-1/Male-low.OBJ (the default,
"classic"); Phase 11 adds CC0 MakeHuman bodies, a woman and a man, in sub-folders of the same
format, chosen in the physio settings until one is approved as the default. The silhouette shows where to stand (a fixed,
well-framed position) and performs the abduction at a slow, steady rhythm the patient can
follow. When the pose model sees the patient, its outline turns green once the shoulders line
up with the silhouette's. It is a visual aid only: nothing here feeds counting or scoring.

Half body: the abduction needs the head, shoulders, elbows and hips, not the legs, so the
silhouette stops at the hands' reach and fills the picture from there to the head. The patient
stands about a quarter closer to the screen than with the whole body (27 Nov).

Side-on (arm forward, camera beside the patient, 13 Dec): each body also has frames seen in
profile in a side/ sub-folder, the working arm nearest the camera rising forward. They are
placed by the trunk (shoulder to hip), the length a side-on patient shows the camera, and turn
to face the way the patient does.
"""
from dataclasses import dataclass
import json
import math
from pathlib import Path
import time

import cv2
import numpy as np

from src.geometry import PoseLandmarkIndex as I
from src.user_profile import SILHOUETTE_BODIES
from src.willy import exercise_screen_side

ASSET_DIR = Path(__file__).resolve().parents[1] / "assets" / "silhouette"
DEFAULT_BODY = "classic"

# Body proportions, in shoulder widths (distance between the shoulder joints), measured on the frames.
HEAD_ABOVE_SHOULDERS = .89    # top of the head, above the shoulder joints
REACH_BELOW_SHOULDERS = 1.65  # fingertips of a hanging arm: where the half body stops
FADE = .15                    # the cut fades out over this height
ARM_REACH_SIDE = 2.0          # hand of the raised arm (90-100 deg), from the middle of the body
OTHER_SIDE = .75              # the hanging arm, on the other side
# Ideal framing: the head 5% below the top of the picture, the hands' reach at 98%.
TOP, BOTTOM, EDGE = .05, .98, .02     # x frame height, x frame height, x frame width
SHOULDER_WIDTH = (BOTTOM - TOP) / (HEAD_ABOVE_SHOULDERS + REACH_BELOW_SHOULDERS)  # x frame height (.37)
SHOULDER_Y = TOP + HEAD_ABOVE_SHOULDERS * SHOULDER_WIDTH                           # x frame height (.38)
# The hips (1.14 shoulder widths below the shoulders) must stay well inside the picture: the app
# measures the arm against the shoulder-hip line, and without the hips falls back to a rougher
# angle. Closer than 1.15x the ideal size, or shoulders more than .3 shoulder width too high or
# too low, the patient is asked to step back or to move the camera.
HIPS_BELOW_SHOULDERS = 1.14
TOO_CLOSE = 1.15
HEIGHT_TOLERANCE = .3


@dataclass(frozen=True)
class Proportions:
    """A body's proportions in shoulder widths, measured on its frames (silhouette.json).

    The defaults are the classic body's. Bodies rendered with tools/silhouette_frames
    --body store theirs under "proportions"; the framing follows them, so a body with narrower
    shoulders for its height is shown a little smaller and still fits the picture.
    """
    head: float = HEAD_ABOVE_SHOULDERS
    reach: float = REACH_BELOW_SHOULDERS
    hips: float = HIPS_BELOW_SHOULDERS
    arm_side: float = ARM_REACH_SIDE
    other_side: float = OTHER_SIDE

    @classmethod
    def from_meta(cls, meta):
        values = meta.get("proportions") or {}
        return cls(**{name: float(values[name]) for name in cls.__dataclass_fields__ if name in values})

    @property
    def shoulder_width(self):
        """Shoulder width in frame heights: head to hands' reach between TOP and BOTTOM."""
        return (BOTTOM - TOP) / (self.head + self.reach)

    @property
    def shoulder_y(self):
        return TOP + self.head * self.shoulder_width


SIDE = "side"   # sub-folder of each body: the frames seen side-on (arm forward)


@dataclass(frozen=True)
class SideProportions:
    """A body seen side-on, in trunk lengths: shoulder joint to hip joint, which a side-on patient
    shows the camera (the shoulders overlap, so their width cannot be measured). The defaults are
    the classic body's; side/silhouette.json stores each body's own."""
    head: float = .774     # top of the head, above the shoulder joint
    reach: float = 1.422   # fingertips of the hanging arm, below it: where the half body stops
    front: float = 1.422   # hand of the arm raised forward (up to 100 deg), ahead of the shoulder
    back: float = .206     # the back of the body, behind the shoulder

    @classmethod
    def from_meta(cls, meta):
        values = meta.get("proportions") or {}
        return cls(**{name: float(values[name]) for name in cls.__dataclass_fields__ if name in values})


FILL = (214, 122, 24)             # BGR: crisp blue body (male / classic)
FILL_FEMALE = (176, 98, 228)       # BGR: warm rose-pink body (female)
OUTLINE_IDLE = (255, 220, 130)     # light blue rim
OUTLINE_IDLE_FEMALE = (232, 194, 255)  # soft light pink rim
OUTLINE_GOOD = (80, 200, 75)       # green
OUTLINE_ADJUST = (45, 165, 250)    # orange


# Fitted on the patient (BGR fill, rim): green when tracked well, amber when part of them would
# leave the picture, a soft grey "sit here" outline while nobody is seen.
TONES = {
    "tracked": ((92, 178, 64), (120, 235, 110)),
    "adjust": ((40, 150, 230), (60, 190, 255)),
    "placeholder": ((150, 150, 150), (225, 225, 225)),
}


def body_palette(name=None):
    """(fill_bgr, idle_rim_bgr) for the selected silhouette body."""
    if (name or _BODY) == "makehuman-female":
        return FILL_FEMALE, OUTLINE_IDLE_FEMALE
    return FILL, OUTLINE_IDLE


class SilhouetteGuide:
    def __init__(self):
        self.elapsed = 0.
        self._last = None
        self.guided_angle = 0.
        self._phase_label = "Repos"
        self.rest_idle_sec = 0.

    def advance(self, mode, now=None, phase=None, angle=None, target=90., hold=1., tracking_ok=True):
        """Demo before Start; once running, wait at rest until the patient lifts, then pace slowly with them."""
        now = time.monotonic() if now is None else now
        if self._last is None or now - self._last > .75:
            dt = 0.
            self.elapsed = 0.  # just switched on: start from the resting position
            self.guided_angle = 0.
            self.rest_idle_sec = 0.
        elif mode in ("ready", "running"):
            dt = max(0., now - self._last)
            self.elapsed += dt
        else:
            dt = 0.
        self._last = now

        if phase is None or mode == "ready":
            # Pre-session preview (or standalone cycle): smooth demo cycle.
            self.guided_angle = demonstration_angle(self.elapsed, target, hold)
            self.rest_idle_sec = 0.
            return self.elapsed

        if mode != "running":
            self.rest_idle_sec = 0.
            return self.elapsed

        # During an active session: stay synchronized with the patient instead of lapping ahead.
        from src.state_machine import ExercisePhase
        speed = max(20., float(target) / 2.5)  # ideal slow ~2.5s concentric / eccentric tempo
        user = max(0., float(angle)) if angle is not None else 0.
        if not tracking_ok or phase == ExercisePhase.REST:
            self.guided_angle = max(0., self.guided_angle - speed * 1.4 * dt)
            self._phase_label = "Repos"
            self.rest_idle_sec = (self.rest_idle_sec + dt) if tracking_ok else 0.
        elif phase == ExercisePhase.RISING:
            self.rest_idle_sec = 0.
            # Lead gently ahead of the arm at the ideal slow tempo without jumping to the top early.
            desired = min(float(target), max(user + 10., self.guided_angle + speed * dt))
            if self.guided_angle < desired:
                self.guided_angle = min(desired, self.guided_angle + max(speed, (desired - self.guided_angle) * 4.) * dt)
            else:
                self.guided_angle = max(desired, self.guided_angle - speed * dt)
            self._phase_label = "Levez"
        elif phase == ExercisePhase.HOLD:
            self.rest_idle_sec = 0.
            step_to = speed * 1.5 * dt
            if abs(self.guided_angle - target) <= step_to:
                self.guided_angle = float(target)
            elif self.guided_angle < target:
                self.guided_angle += step_to
            else:
                self.guided_angle -= step_to
            self._phase_label = "Maintenez"
        elif phase == ExercisePhase.LOWERING:
            self.rest_idle_sec = 0.
            desired = max(0., min(user, self.guided_angle - speed * dt))
            self.guided_angle = max(0., self.guided_angle - max(speed, (self.guided_angle - desired) * 3.) * dt)
            self._phase_label = "Redescendez"
        return self.elapsed

    def ghost_angle(self, target=90., hold=1.):
        """Angle of the translucent target/demo ghost arm inside or sweeping toward the slice."""
        if self.rest_idle_sec > 2.0:
            return demonstration_angle(self.rest_idle_sec - 2.0 + 1.5, target, hold)
        return float(target)

    def step(self, target=90., hold=1., reactive=False):
        """Current angle and the matching instruction."""
        if reactive:
            return self.guided_angle, self._phase_label
        hold = max(.5, hold)
        t = self.elapsed % (6.5 + hold)
        angle = demonstration_angle(self.elapsed, target, hold)
        label = "Repos" if t < 1.5 else "Levez" if t < 4. else "Maintenez" if t < 4. + hold else "Redescendez"
        return angle, label



def demonstration_angle(elapsed, target=90., hold=1.):
    """A slow rest / raise / hold / lower cycle, in degrees: 1.5 s at rest, a 2.5 s raise, the
    hold, then a 2.5 s return (moved here from the 3D coach, removed on 13 Dec)."""
    hold = max(.5, hold)
    t = max(0., elapsed) % (6.5 + hold)
    if t < 1.5:
        return 0.
    if t < 4.:
        return target * (.5 - .5 * math.cos(math.pi * (t - 1.5) / 2.5))
    if t < 4. + hold:
        return target
    return target * (.5 + .5 * math.cos(math.pi * (t - 4. - hold) / 2.5))


def layout(width, height, side=None, body=None, seated=False):
    """Pixel anchors of the ideal position in the displayed (possibly mirrored) frame.

    `side` is the screen side of the raised arm ("R" or "L"). The body is centred, unless the
    raised hand would leave a narrow (4:3) picture: then it moves to the other side, just enough.
    "both" (both arms raised, Phase 10.1): centred, and smaller when both hands would not fit
    across the picture, so the patient stands a little further back.
    `seated`: upper-body / laptop framing cropped cleanly above lap height.
    """
    body = body or _frames().proportions
    if seated:
        # Seated at desk: chest/belly fills lower edge smoothly with room for overhead raise.
        seated_span = body.head + 0.96
        sw = (0.86 - 0.08) * height / seated_span
        sw = min(sw, width * 0.28)
        cx = width / 2
        arm_limit, other_limit = width * (1 - EDGE) - body.arm_side * sw, width * EDGE + body.other_side * sw
        if side == "R":
            cx = max(min(cx, arm_limit), other_limit)
        elif side == "L":
            cx = min(max(cx, width - arm_limit), width - other_limit)
        return {"cx": cx, "sy": 0.14 * height + body.head * sw, "sw": sw}
    sw = body.shoulder_width * height
    cx = width / 2
    if side == "both":
        sw = min(sw, width * (1 - 2 * EDGE) / (2 * body.arm_side))
        return {"cx": cx, "sy": TOP * height + body.head * sw, "sw": sw}
    arm_limit, other_limit = width * (1 - EDGE) - body.arm_side * sw, width * EDGE + body.other_side * sw
    if side == "R":
        cx = max(min(cx, arm_limit), other_limit)
    elif side == "L":
        cx = min(max(cx, width - arm_limit), width - other_limit)
    return {"cx": cx, "sy": body.shoulder_y * height, "sw": sw}


def side_facing(arm, mirror=True):
    """The screen side a side-on patient faces, the working `arm` nearest the camera. In the raw
    camera picture the right arm toward the camera means facing the picture's right; the mirror
    view swaps it. (The opposite of `exercise_screen_side`, the side the arm shows from the front.)"""
    return "L" if (arm == "right") == bool(mirror) else "R"


def layout_side(width, height, facing="L", body=None, seated=False):
    """Ideal side-on position (arm forward): the shoulder joint's pixel and the trunk's length.

    When `seated`, trims lower lap reach and scales cleanly for laptop desk sitting distance.
    """
    body = body or _side_frames().proportions
    if seated:
        trunk = (0.86 - 0.12) * height / (body.head + 0.92)
        trunk = min(trunk, width * (1 - 2 * EDGE) / (body.front + body.back))
        ahead = (body.front - body.back) / 2 * trunk
        return {"cx": width / 2 + (ahead if facing == "L" else -ahead), "sy": 0.12 * height + body.head * trunk,
                "trunk": trunk}
    trunk = (BOTTOM - TOP) * height / (body.head + body.reach)
    trunk = min(trunk, width * (1 - 2 * EDGE) / (body.front + body.back))
    ahead = (body.front - body.back) / 2 * trunk
    return {"cx": width / 2 + (ahead if facing == "L" else -ahead), "sy": TOP * height + body.head * trunk,
            "trunk": trunk}


def _cut_below(channels, reach, fade):
    """Coverage faded out over `fade` pixels above row `reach`, and the rows under it dropped."""
    rows = np.arange(channels.shape[0], dtype=np.float32)
    t = np.clip((reach - rows) / fade, 0., 1.)
    keep = t * t * (3 - 2 * t)  # smoothstep: a soft edge, not a hard cut
    out = channels[:int(np.ceil(reach)) + 1].copy()
    out[..., 2] = (out[..., 2] * keep[:len(out), None]).astype(np.uint8)
    return out


def half_body(channels, shoulders, reach_below=REACH_BELOW_SHOULDERS):
    """Coverage faded out below the hands' reach, and the rows under it dropped."""
    (lx, ly), (rx, ry) = shoulders
    width = float(np.hypot(rx - lx, ry - ly))
    return _cut_below(channels, (ly + ry) / 2 + reach_below * width, FADE * width)


def patient_alignment(landmarks, width, height, mirror=True, min_visibility=.5, side=None,
                      min_scale=.78, max_scale=TOO_CLOSE, seated=False):
    """Compare the patient's shoulders with the silhouette's; None when they are not both visible.

    Returns (is_aligned, advice) with advice phrased from the patient's own point of view.
    `side` is the screen side of the exercising arm, as for `layout`.
    """
    if not landmarks or len(landmarks) <= max(I.LEFT_SHOULDER, I.RIGHT_SHOULDER):
        return None
    left, right = landmarks[I.LEFT_SHOULDER], landmarks[I.RIGHT_SHOULDER]
    if min(getattr(left, "visibility", 1.), getattr(right, "visibility", 1.)) < min_visibility:
        return None
    xs = [p.x * width for p in (left, right)]
    if mirror:
        xs = [width - x for x in xs]
    mid_x, mid_y = sum(xs) / 2, (left.y + right.y) / 2 * height
    span = math.hypot(xs[0] - xs[1], (left.y - right.y) * height)
    ideal = layout(width, height, side, seated=seated)
    sw = ideal["sw"]
    scale, dx, dy = span / sw, (mid_x - ideal["cx"]) / sw, (mid_y - ideal["sy"]) / sw
    if scale < min_scale:
        return False, "Approchez-vous un peu"
    if scale > max_scale:
        return False, "Reculez un peu"
    if abs(dx) > .3:
        # In a mirror view, the image follows the patient's own left/right.
        toward_screen_right = dx < 0
        patient_right = toward_screen_right if mirror else not toward_screen_right
        return False, "Décalez-vous vers la " + ("droite" if patient_right else "gauche")
    if dy > HEIGHT_TOLERANCE:
        return False, "Baissez un peu la caméra"
    if dy < -HEIGHT_TOLERANCE:
        return False, "Montez un peu la caméra"
    return True, "Bonne position"  # no word that changes with the patient's gender


# ------------------------------------------------------------------ fitted on the patient
# The silhouette follows the patient instead of the patient lining up with it: its shoulders go on
# theirs and its arm mirrors their measured arm. Positioning tips only remain when part of the
# patient (or the raised arm) would leave the picture.

def fit_front(landmarks, width, height, mirror=True, min_visibility=.5):
    """Where the patient's shoulders are in the displayed frame: {cx, sy, sw} pixels, or None."""
    if not landmarks or len(landmarks) <= max(I.LEFT_SHOULDER, I.RIGHT_SHOULDER):
        return None
    left, right = landmarks[I.LEFT_SHOULDER], landmarks[I.RIGHT_SHOULDER]
    if min(getattr(left, "visibility", 1.), getattr(right, "visibility", 1.)) < min_visibility:
        return None
    xs = [p.x * width for p in (left, right)]
    if mirror:
        xs = [width - x for x in xs]
    sw = math.hypot(xs[0] - xs[1], (left.y - right.y) * height)
    if sw < .03 * width:
        return None
    return {"cx": sum(xs) / 2, "sy": (left.y + right.y) / 2 * height, "sw": sw}


def fit_side(landmarks, width, height, arm, mirror=True, min_visibility=.5):
    """Side-on: the working shoulder's pixel and the trunk length, {cx, sy, trunk}, or None."""
    from src.geometry import side_trunk_length, to_measurement_space
    from src.session_processor import SIDES
    if not landmarks or len(landmarks) < 33:
        return None
    shoulder, hip = (landmarks[i] for i in SIDES[arm][:2])
    if getattr(shoulder, "visibility", 1.) < min_visibility:
        return None
    pts = to_measurement_space(landmarks, width, height)
    trunk_meas, hip_ok = side_trunk_length(pts, arm, min_visibility, raw_landmarks=landmarks)
    if trunk_meas is None:
        return None
    sx = (width - shoulder.x * width) if mirror else shoulder.x * width
    if hip_ok:
        hx = (width - hip.x * width) if mirror else hip.x * width
        trunk = math.hypot(sx - hx, (shoulder.y - hip.y) * height)
    else:
        trunk = trunk_meas * height
    if trunk < .05 * height:
        return None
    return {"cx": sx, "sy": shoulder.y * height, "trunk": trunk}


class BodyFit:
    """The fitted placement, smoothed so the silhouette glides with the patient instead of jittering.

    A big jump (someone sits down elsewhere) is followed quickly; small landmark noise barely moves
    it. When the patient is lost the last place is kept for `hold` seconds, then dropped.
    """

    SIZE_JUMP = (.65, 1.5)   # a fit this much smaller or bigger at once is suspicious...
    SIZE_JUMP_SEC = .6       # ...and only followed when it lasts (a glitch: the model saw only an arm)

    def __init__(self, response=7., hold=1.2):
        self.response, self.hold = response, hold
        self.value = None
        self._seen = self._last = None
        self._odd_since = None

    def reset(self):
        self.value = self._seen = self._last = self._odd_since = None

    def update(self, target, now):
        dt = 0. if self._last is None else max(0., min(.25, now - self._last))
        self._last = now
        if target is None:
            if self.value is not None and self._seen is not None and now - self._seen > self.hold:
                self.value = None
            return self.value
        self._seen = now
        if self.value is None or set(self.value) != set(target):
            self.value = dict(target)
            return self.value
        size_key = "sw" if "sw" in target else "trunk"
        size = max(1., self.value[size_key])
        ratio = target[size_key] / size
        if not self.SIZE_JUMP[0] <= ratio <= self.SIZE_JUMP[1]:
            self._odd_since = now if self._odd_since is None else self._odd_since
            if now - self._odd_since < self.SIZE_JUMP_SEC:
                return self.value          # keep the silhouette on the body it was on
            self._odd_since = None
            self.value = dict(target)      # it lasted: really a new size (moved nearer, sat down)
            return self.value
        self._odd_since = None
        jump = math.hypot(target["cx"] - self.value["cx"], target["sy"] - self.value["sy"]) / size
        rate = self.response * (3. if jump > .6 else 1.)
        k = 1. - math.exp(-dt * rate)
        self.value = {key: self.value[key] + (target[key] - self.value[key]) * k for key in target}
        return self.value


ELBOW_REACH_SIDE = 1.45   # raised elbow, from the middle of the body, in shoulder widths
ELBOW_REACH_FRONT = .95   # side-on: raised elbow ahead of the shoulder, in trunk lengths


def framing_tip_front(place, width, height, side, mirror=True, body=None):
    """(ok, tip) for a fitted front view: a tip only when the patient or their raised arm would be
    cut off by the picture's edge (or they are too far for a reliable measure)."""
    if place is None:
        return None
    body = body or _frames().proportions
    cx, sy, sw = place["cx"], place["sy"], place["sw"]
    # The measure needs the shoulder and the elbow only (the hand may leave the picture): the
    # raised elbow is about one shoulder width beyond the shoulder, i.e. 1.5 from the body's middle.
    reach = ELBOW_REACH_SIDE * sw
    if sw > width * .45 or (side == "both" and 2 * reach > width * (1 - 2 * EDGE)):
        return False, "Reculez un peu"
    if sw < width * .06:
        return False, "Approchez-vous un peu"
    out_right = side in ("R", "both") and cx + reach > width * (1 - EDGE)
    out_left = side in ("L", "both") and cx - reach < width * EDGE
    if out_right or out_left:
        if out_right and out_left:
            return False, "Reculez un peu"
        toward_screen_right = out_left
        patient_right = toward_screen_right if mirror else not toward_screen_right
        return False, "Décalez-vous vers la " + ("droite" if patient_right else "gauche")
    if sy - body.head * sw * .55 < 0:
        return False, "Baissez un peu la caméra"
    return True, "Bonne position"


def framing_tip_side(landmarks, world_landmarks, place, width, height, arm, mirror=True,
                     min_visibility=.5, body=None):
    """(ok, tip) for a fitted side-on view: turn/show-side problems, else edge cut-offs only."""
    from src.cues import Cue
    from src.session_processor import side_check
    if not landmarks or len(landmarks) < 33:
        return None
    problem, _, elbow_ok = side_check(landmarks, world_landmarks, width, height, arm, min_visibility)
    if problem == Cue.WRONG_SIDE:
        problem = None  # labels already put right by the processor (NearSide); it tips at rest itself
    if problem is None and not elbow_ok:
        problem = Cue.SHOW_SIDE
    if problem is not None:
        key = {Cue.SIDE_ON: "side_on", Cue.WRONG_SIDE: "wrong_side"}.get(problem, "show_side")
        return False, SIDE_PROBLEMS[key]
    if place is None:
        return None
    body = body or _side_frames().proportions
    facing = side_facing(arm, mirror)
    trunk = place["trunk"]
    if trunk > height * .75:
        return False, "Éloignez-vous de la caméra"
    if trunk < height * .1:
        return False, "Approchez-vous de la caméra"
    ahead = place["cx"] - ELBOW_REACH_FRONT * trunk if facing == "L" else place["cx"] + ELBOW_REACH_FRONT * trunk
    if not width * EDGE <= ahead <= width * (1 - EDGE):
        return False, "Reculez d'un pas"
    return True, "Bonne position"


# Side-on checks (src.session_processor.side_check) -> what the camera view shows.
SIDE_PROBLEMS = {"side_on": "Tournez-vous de côté", "wrong_side": "Faites demi-tour",
                 "show_side": "Montrez l'épaule, le coude et la hanche"}


def side_alignment(landmarks, world_landmarks, width, height, arm, mirror=True, min_visibility=.5,
                   min_scale=.78, max_scale=TOO_CLOSE, seated=False):
    """Side-on (arm forward): compare the patient with the side silhouette; None when nobody is seen."""
    from src.cues import Cue
    from src.geometry import side_trunk_length, to_measurement_space
    from src.session_processor import SIDES, side_check
    if not landmarks or len(landmarks) < 33:
        return None
    problem, _, elbow_ok = side_check(landmarks, world_landmarks, width, height, arm, min_visibility)
    if problem is None and not elbow_ok:
        problem = Cue.SHOW_SIDE
    if problem is not None:
        key = {Cue.SIDE_ON: "side_on", Cue.WRONG_SIDE: "wrong_side"}.get(problem, "show_side")
        return False, SIDE_PROBLEMS[key]
    shoulder, hip = (landmarks[i] for i in SIDES[arm][:2])
    pts = to_measurement_space(landmarks, width, height)
    trunk_meas, hip_ok = side_trunk_length(pts, arm, min_visibility, raw_landmarks=landmarks)
    sx = (width - shoulder.x * width) if mirror else shoulder.x * width
    if hip_ok:
        hx = (width - hip.x * width) if mirror else hip.x * width
        trunk = math.hypot(sx - hx, (shoulder.y - hip.y) * height)
    else:
        trunk = (trunk_meas or .45) * height
    facing = side_facing(arm, mirror)
    ideal = layout_side(width, height, facing, seated=seated)
    unit = ideal["trunk"]
    scale, dx, dy = trunk / unit, (sx - ideal["cx"]) / unit, (shoulder.y * height - ideal["sy"]) / unit
    if scale < min_scale:
        return False, "Approchez-vous de la caméra"
    if scale > max_scale:
        return False, "Éloignez-vous de la caméra"
    if abs(dx) > .3:
        # Too far toward the side they face: a step back; toward their back: a step forward.
        ahead = dx < 0 if facing == "L" else dx > 0
        return False, "Reculez d'un pas" if ahead else "Avancez d'un pas"
    if dy > HEIGHT_TOLERANCE:
        return False, "Baissez un peu la caméra"
    if dy < -HEIGHT_TOLERANCE:
        return False, "Montez un peu la caméra"
    return True, "Bonne position"


def _placed(channels, scale, origin, width, height):
    """The frame scaled, and the part of it that lands inside the video: (crop, its top-left)."""
    scaled = cv2.resize(channels, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    return _crop_to(scaled, origin, width, height)


FIT_SCALE_STEP = .012  # fitted bodies are scaled in ~1.2% steps, so following the patient hits the cache


def _fit_scale(scale):
    return float(math.exp(round(math.log(max(scale, 1e-3)) / FIT_SCALE_STEP) * FIT_SCALE_STEP))


def _crop_to(scaled, origin, width, height):
    """The part of an already scaled frame that lands inside the video: (crop, its top-left)."""
    x0, y0 = int(round(origin[0])), int(round(origin[1]))
    fx0, fy0 = max(0, -x0), max(0, -y0)
    fx1, fy1 = min(scaled.shape[1], width - x0), min(scaled.shape[0], height - y0)
    crop = scaled[fy0:fy1, fx0:fx1] if fx1 > fx0 and fy1 > fy0 else scaled[:0, :0]
    return crop, (x0 + fx0, y0 + fy0)


def _read_frame(folder, angle):
    """Stored channels (BGRA on disk) as (R = shading, G = rim, A = coverage)."""
    rgba = cv2.imread(str(folder / f"arm_{angle:03d}.png"), cv2.IMREAD_UNCHANGED)
    if rgba is None:
        raise FileNotFoundError(f"Silhouette introuvable : arm_{angle:03d}.png")
    return np.dstack([rgba[..., 2], rgba[..., 1], rgba[..., 3]])


class _Frames:
    """3D body frames (assets/silhouette/), scaled once per video size and blended between 5° steps."""

    def __init__(self, asset_dir=ASSET_DIR):
        meta = json.loads((asset_dir / "silhouette.json").read_text(encoding="utf-8"))
        self.angles = meta["angles"]
        self.shoulders = np.asarray(meta["shoulders"], np.float32)
        self.dir = asset_dir
        self.size = tuple(meta["size"])
        self.proportions = Proportions.from_meta(meta)
        self._cache = {}
        self._fit_cache = {}

    def _base(self, index, side, seated):
        """The frame cut below the hands and turned to `side`: (channels, left, right shoulders)."""
        key = ("base", index, side, bool(seated))
        if key not in self._cache:
            reach = min(self.proportions.reach, 0.94) if seated else self.proportions.reach
            channels = half_body(_read_frame(self.dir, self.angles[index]), self.shoulders, reach)
            left, right = self.shoulders
            if side == "L":
                channels = channels[:, ::-1]
                left, right = (self.size[0] - right[0], right[1]), (self.size[0] - left[0], left[1])
            elif side == "both":
                mid = int(round((left[0] + right[0]) / 2))
                half = channels[:, mid:]
                channels = np.ascontiguousarray(np.concatenate([half[:, ::-1], half], axis=1))
                centre, reach_x = half.shape[1], right[0] - mid
                left, right = (centre - reach_x, right[1]), (centre + reach_x, right[1])
            self._cache[key] = (np.ascontiguousarray(channels), left, right)
        return self._cache[key]

    def _fitted(self, index, width, height, side, seated, place):
        """The frame placed on the patient: their shoulders' middle (cx, sy) and width (sw), in pixels."""
        channels, left, right = self._base(index, side, seated)
        scale = _fit_scale(place["sw"] / max(1., float(np.hypot(*(np.subtract(right, left))))))
        key = ("fit", index, side, bool(seated), round(scale, 4))
        if key not in self._fit_cache:
            if len(self._fit_cache) > 120:
                self._fit_cache.clear()
            self._fit_cache[key] = cv2.resize(channels, None, fx=scale, fy=scale,
                                              interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
        mid = (np.add(left, right)) / 2 * scale
        return _crop_to(self._fit_cache[key], (place["cx"] - mid[0], place["sy"] - mid[1]), width, height)

    def _frame(self, index, width, height, side, seated=False, place=None):
        if place is not None:
            return self._fitted(index, width, height, side, seated, place)
        key = (index, width, height, side, bool(seated))
        if key not in self._cache:
            if len(self._cache) > 200:
                self._cache.clear()
            reach = min(self.proportions.reach, 0.94) if seated else self.proportions.reach
            channels = half_body(_read_frame(self.dir, self.angles[index]), self.shoulders, reach)
            left, right = self.shoulders
            if side == "L":  # the frames raise the screen-right arm: mirror them
                channels = channels[:, ::-1]
                left, right = (self.size[0] - right[0], right[1]), (self.size[0] - left[0], left[1])
            elif side == "both":  # the raised half of the body, and its mirror image for the other arm
                mid = int(round((left[0] + right[0]) / 2))
                half = channels[:, mid:]
                channels = np.ascontiguousarray(np.concatenate([half[:, ::-1], half], axis=1))
                centre, reach_x = half.shape[1], right[0] - mid
                left, right = (centre - reach_x, right[1]), (centre + reach_x, right[1])
            ideal = layout(width, height, side, self.proportions, seated=seated)
            scale = ideal["sw"] / max(1., float(np.hypot(*(np.subtract(right, left)))))
            mid = (np.add(left, right)) / 2 * scale
            self._cache[key] = _placed(channels, scale, (ideal["cx"] - mid[0], ideal["sy"] - mid[1]), width, height)
        return self._cache[key]

    def channels(self, width, height, side, angle, seated=False, place=None):
        """Blend the two nearest frames: (shading, rim, coverage) uint8 crop and its placement.

        `place`: fit the body on the patient (see `fit_front` / `fit_side`) instead of the
        fixed ideal position."""
        angle = float(np.clip(angle, self.angles[0], self.angles[-1]))
        pos = float(np.interp(angle, self.angles, np.arange(len(self.angles))))
        i0 = int(pos); i1 = min(i0 + 1, len(self.angles) - 1); t = pos - i0
        a, at = self._frame(i0, width, height, side, seated=seated, place=place)
        if t < .04 or i1 == i0:
            return a, at
        b, _ = self._frame(i1, width, height, side, seated=seated, place=place)
        if a.shape != b.shape:
            return a, at
        return cv2.addWeighted(a, 1 - t, b, t, 0), at


class _SideFrames(_Frames):
    """Side-on frames (arm forward): the body faces the screen's left, the working arm nearest the
    camera; flipped to face the right. Placed by the shoulder joint and the trunk's length."""

    def __init__(self, asset_dir):
        meta = json.loads((asset_dir / "silhouette.json").read_text(encoding="utf-8"))
        self.angles = meta["angles"]
        self.shoulder = tuple(float(v) for v in meta["shoulder"])
        self.trunk = float(meta["trunk"])
        self.dir = asset_dir
        self.size = tuple(meta["size"])
        self.proportions = SideProportions.from_meta(meta)
        self._cache = {}
        self._fit_cache = {}

    def _side_base(self, index, facing, seated):
        key = ("base", index, facing, bool(seated))
        if key not in self._cache:
            sx, sy = self.shoulder
            reach = min(self.proportions.reach, 0.90) if seated else self.proportions.reach
            channels = _cut_below(_read_frame(self.dir, self.angles[index]),
                                  sy + reach * self.trunk, FADE * self.trunk)
            if facing == "R":
                channels, sx = np.ascontiguousarray(channels[:, ::-1]), self.size[0] - sx
            self._cache[key] = (np.ascontiguousarray(channels), sx, sy)
        return self._cache[key]

    def _frame(self, index, width, height, facing, seated=False, place=None):
        if place is not None:  # on the patient: their shoulder joint (cx, sy) and trunk length
            channels, sx, sy = self._side_base(index, facing, seated)
            scale = _fit_scale(place["trunk"] / self.trunk)
            fkey = ("fit", index, facing, bool(seated), round(scale, 4))
            if fkey not in self._fit_cache:
                if len(self._fit_cache) > 120:
                    self._fit_cache.clear()
                self._fit_cache[fkey] = cv2.resize(channels, None, fx=scale, fy=scale,
                                                   interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
            return _crop_to(self._fit_cache[fkey], (place["cx"] - sx * scale, place["sy"] - sy * scale), width, height)
        key = (index, width, height, facing, bool(seated))
        if key not in self._cache:
            if len(self._cache) > 200:
                self._cache.clear()
            sx, sy = self.shoulder
            reach = min(self.proportions.reach, 0.90) if seated else self.proportions.reach
            channels = _cut_below(_read_frame(self.dir, self.angles[index]),
                                  sy + reach * self.trunk, FADE * self.trunk)
            if facing == "R":
                channels, sx = np.ascontiguousarray(channels[:, ::-1]), self.size[0] - sx
            ideal = layout_side(width, height, facing, self.proportions, seated=seated)
            scale = ideal["trunk"] / self.trunk
            self._cache[key] = _placed(channels, scale, (ideal["cx"] - sx * scale, ideal["sy"] - sy * scale),
                                       width, height)
        return self._cache[key]


_FRAMES = None
_SIDE_FRAMES = None
_BODY = DEFAULT_BODY


def body_dir(name):
    """Frames of a body: the classic one in assets/silhouette/, the others in a sub-folder."""
    return ASSET_DIR if name == DEFAULT_BODY else ASSET_DIR / name


def side_dir(name):
    """Side-on frames of a body (arm forward); the classic body's if it has none."""
    folder = body_dir(name) / SIDE
    return folder if (folder / "silhouette.json").is_file() else ASSET_DIR / SIDE


def use_body(name):
    """Show this body from now on (physio setting); an unknown or missing body falls back to the classic one."""
    global _BODY, _FRAMES, _SIDE_FRAMES
    if name not in SILHOUETTE_BODIES or not (body_dir(name) / "silhouette.json").is_file():
        name = DEFAULT_BODY
    if name != _BODY:
        _BODY, _FRAMES, _SIDE_FRAMES = name, None, None
    return _BODY


def current_body():
    return _BODY


def _frames():
    global _FRAMES
    if _FRAMES is None:
        _FRAMES = _Frames(body_dir(_BODY))
    return _FRAMES


def _side_frames():
    global _SIDE_FRAMES
    if _SIDE_FRAMES is None:
        _SIDE_FRAMES = _SideFrames(side_dir(_BODY))
    return _SIDE_FRAMES


def silhouette_coverage(width, height, active_side, angle, side_view=False, seated=False, place=None):
    """Coverage (0..1, float32, full video size) of the 3D body at the ideal position (or `place`).

    `side_view`: the body seen side-on (arm forward), `active_side` then being the side it faces."""
    data, (x, y) = (_side_frames() if side_view else _frames()).channels(
        width, height, active_side, angle, seated=seated, place=place
    )
    out = np.zeros((height, width), np.float32)
    out[y:y + data.shape[0], x:x + data.shape[1]] = data[..., 2] / 255.
    return out


def _draw_target_ghost_arm(frame, base_angle, ghost_angle, active_side, side_view=False,
                           color=(105, 225, 140), seated=False, place=None):
    """Overlay only the faint translucent raised ghost arm (no torso/head doubling) into the slice."""
    if ghost_angle is None or abs(float(ghost_angle) - max(5., float(base_angle))) <= 8.:
        return
    h, w = frame.shape[:2]
    base_cov = silhouette_coverage(w, h, active_side, max(5., float(base_angle)), side_view=side_view, seated=seated,
                                   place=place)
    ghost_cov = silhouette_coverage(w, h, active_side, max(5., float(ghost_angle)), side_view=side_view, seated=seated,
                                    place=place)
    arm = np.clip(ghost_cov - base_cov * 1.05, 0., 1.)
    if float(arm.max()) < .12:
        return
    kernel = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx((arm > .22).astype(np.uint8), cv2.MORPH_OPEN, kernel)
    if not mask.any():
        return
    arm = cv2.multiply(arm, cv2.GaussianBlur(mask.astype(np.float32), (5, 5), 0))
    edge = cv2.dilate(mask, np.ones((3, 3), np.uint8)) - mask
    alpha = np.clip(arm * .26 + edge.astype(np.float32) * .42, 0., .58)
    fill = np.array(color, dtype=np.float32)
    bright = np.array((225, 255, 235), dtype=np.float32)
    fg = arm[..., None] * fill + edge[..., None].astype(np.float32) * bright
    blended = frame.astype(np.float32) * (1. - alpha[..., None]) + fg * alpha[..., None]
    frame[:] = np.clip(blended, 0, 255).astype(np.uint8)


def _draw_target_arc(frame, center, radius, side, target_min=80., target_max=100.,
                     color=(90, 210, 125), side_view=False, active_angle=0., patient_angle=None,
                     lang="fr", progressive_rom=False, previous_best=None, session_best=None):
    """Translucent movement sector, curved upward guide arrow, live patient needle, and badge."""
    cx, cy = int(round(center[0])), int(round(center[1]))
    r = max(28, int(round(radius)))
    overlay = frame.copy()
    sign = (1 if side == "L" else -1) if side_view else (-1 if side == "R" else 1)

    def _deg(arm_deg):
        return 90. + sign * float(arm_deg)

    measured = active_angle if patient_angle is None else float(patient_angle)
    if progressive_rom:
        arc_low, arc_high = 15., 150.
        a0, a1 = min(_deg(arc_low), _deg(arc_high)), max(_deg(arc_low), _deg(arc_high))
        cv2.ellipse(overlay, (cx, cy), (r, r), 0, a0, a1, (150, 185, 160), -1, cv2.LINE_AA)
        cv2.addWeighted(overlay, 0.14, frame, 0.86, 0, frame)
        cv2.ellipse(frame, (cx, cy), (r, r), 0, a0, a1, (150, 195, 170), 1, cv2.LINE_AA)
        prev_mark = float(previous_best) if previous_best is not None else None
        achieved_peak = max(measured, float(session_best or 0.))
        if achieved_peak > 18.:
            p0, p1 = min(_deg(15.), _deg(min(150., achieved_peak))), max(_deg(15.), _deg(min(150., achieved_peak)))
            ov2 = frame.copy()
            beat = prev_mark is not None and achieved_peak >= prev_mark
            fill_col = OUTLINE_GOOD if beat else color
            cv2.ellipse(ov2, (cx, cy), (r, r), 0, p0, p1, fill_col, -1, cv2.LINE_AA)
            cv2.addWeighted(ov2, 0.24, frame, 0.76, 0, frame)
        if prev_mark is not None and 15. <= prev_mark <= 155.:
            m_rad = math.radians(_deg(prev_mark))
            mx, my = int(round(cx + r * math.cos(m_rad))), int(round(cy + r * math.sin(m_rad)))
            cv2.line(frame, (cx, cy), (mx, my), (70, 200, 250), 2, cv2.LINE_AA)
            cv2.circle(frame, (mx, my), 5, (70, 200, 250), -1, cv2.LINE_AA)
        in_zone = prev_mark is not None and measured >= prev_mark
        near_zone = prev_mark is not None and (prev_mark - 10.) <= measured < prev_mark
        sector_color = OUTLINE_GOOD if (in_zone or (prev_mark is None and measured > 25.)) else color
        arrow_end = min(130., (prev_mark + 5.) if prev_mark else 90.)
        tag_anchor_deg = prev_mark if prev_mark else 85.
        tag = (("Record battu!" if lang == "fr" else "New best!") if in_zone
               else (f"{'Record' if lang == 'fr' else 'Best'} {prev_mark:.0f}°" if prev_mark is not None
                     else ("Votre max" if lang == "fr" else "Your max")))
    else:
        start, end = _deg(target_min), _deg(target_max)
        a0, a1 = min(start, end), max(start, end)
        in_zone = target_min <= measured <= target_max
        near_zone = not in_zone and (target_min - 12.) <= measured < target_min
        sector_color = OUTLINE_GOOD if in_zone else color
        cv2.ellipse(overlay, (cx, cy), (r, r), 0, a0, a1, sector_color, -1, cv2.LINE_AA)
        cv2.addWeighted(overlay, 0.30 if in_zone else 0.21, frame, 0.70 if in_zone else 0.79, 0, frame)
        cv2.ellipse(frame, (cx, cy), (r, r), 0, a0, a1, sector_color, 2 if not in_zone else 3, cv2.LINE_AA)
        for deg in (a0, a1):
            rad = math.radians(deg)
            cv2.line(frame, (cx, cy), (int(round(cx + r * math.cos(rad))), int(round(cy + r * math.sin(rad)))),
                     sector_color, 1, cv2.LINE_AA)
        arrow_end = max(18., float(target_min) - 5.)
        tag_anchor_deg = (target_min + target_max) / 2.
        tag = ("Tenez !" if in_zone else "Zone cible") if lang == "fr" else ("Hold!" if in_zone else "Target zone")

    # Curved upward arrow from resting position (18 deg) along the movement direction.
    arrow_r = max(18, int(round(r * .74)))
    if arrow_end > 26.:
        pts = [
            (int(round(cx + arrow_r * math.cos(math.radians(_deg(a))))),
             int(round(cy + arrow_r * math.sin(math.radians(_deg(a))))))
            for a in np.linspace(18., arrow_end, 8)
        ]
        for i in range(len(pts) - 2):
            cv2.line(frame, pts[i], pts[i + 1], sector_color, 2, cv2.LINE_AA)
        cv2.arrowedLine(frame, pts[-2], pts[-1], sector_color, 2, cv2.LINE_AA, tipLength=0.55)

    # Live arm indicator needle so the patient sees their elevation along the arc.
    if patient_angle is not None:
        p_deg = float(np.clip(measured, 0., 155.))
        prad = math.radians(_deg(p_deg))
        px, py = int(round(cx + r * math.cos(prad))), int(round(cy + r * math.sin(prad)))
        needle_color = (85, 235, 95) if in_zone else ((40, 200, 255) if near_zone else ((45, 165, 250) if (not progressive_rom and measured > target_max) else (255, 240, 170)))
        cv2.line(frame, (cx, cy), (px, py), needle_color, 3, cv2.LINE_AA)
        cv2.circle(frame, (px, py), 6, needle_color, -1, cv2.LINE_AA)
        cv2.circle(frame, (px, py), 7, (255, 255, 255), 1, cv2.LINE_AA)

    # Crisp pill label beside the outer arc of the slice (ASCII-clean for OpenCV).
    mid_rad = math.radians(_deg(tag_anchor_deg))
    lx = int(round(cx + (r + 14) * math.cos(mid_rad)))
    ly = int(round(cy + (r + 14) * math.sin(mid_rad)))
    (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.46, 1)
    bx0 = min(max(4, lx - (tw + 12 if math.cos(mid_rad) < 0 else 0)), max(4, frame.shape[1] - tw - 16))
    by0 = min(max(4, ly - th // 2 - 4), max(4, frame.shape[0] - th - 12))
    cv2.rectangle(frame, (bx0, by0), (bx0 + tw + 12, by0 + th + 8), (24, 34, 40), -1, cv2.LINE_AA)
    cv2.rectangle(frame, (bx0, by0), (bx0 + tw + 12, by0 + th + 8), sector_color, 1, cv2.LINE_AA)
    cv2.putText(frame, tag, (bx0 + 6, by0 + th + 3), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (255, 255, 255), 1, cv2.LINE_AA)

    cv2.circle(frame, (cx, cy), 5, sector_color, -1, cv2.LINE_AA)
    cv2.circle(frame, (cx, cy), 7, (255, 255, 255), 1, cv2.LINE_AA)


def _draw_chair_guide(frame, ideal, active_side, side_view, edge_color):
    """Draw a subtle translucent chair backrest/seat contour so seated mode reads visibly as seated."""
    h, w = frame.shape[:2]
    overlay = frame.copy()
    cx, sy = float(ideal["cx"]), float(ideal["sy"])
    if side_view:
        u = float(ideal["trunk"])
        back_dir = 1.0 if active_side == "L" else -1.0
        bx = int(round(cx + back_dir * 0.34 * u))
        fx = int(round(cx - back_dir * 0.56 * u))
        top_y = max(8, int(round(sy + 0.08 * u)))
        seat_y = min(h - 10, int(round(sy + 0.96 * u)))
        pts = np.array([
            [bx, top_y],
            [bx + int(round(back_dir * 0.08 * u)), seat_y],
            [fx, seat_y],
        ], np.int32)
        cv2.polylines(overlay, [pts], False, edge_color, max(4, int(round(u * 0.06))), cv2.LINE_AA)
        cv2.circle(overlay, (bx, top_y), max(5, int(round(u * 0.06))), edge_color, -1, cv2.LINE_AA)
        cv2.line(overlay, (bx, seat_y), (bx, h - 2), edge_color, max(3, int(round(u * 0.04))), cv2.LINE_AA)
    else:
        u = float(ideal["sw"])
        hw = int(round(u * 0.62))
        top_y = max(8, int(round(sy + 0.16 * u)))
        seat_y = min(h - 10, int(round(sy + 0.96 * u)))
        x0, x1 = max(4, int(round(cx - hw))), min(w - 4, int(round(cx + hw)))
        cv2.rectangle(overlay, (x0, top_y), (x1, seat_y), edge_color, -1, cv2.LINE_AA)
        cv2.rectangle(frame, (x0, top_y), (x1, seat_y), edge_color, 2, cv2.LINE_AA)
        cv2.line(overlay, (max(4, x0 - int(round(u * 0.18))), seat_y),
                 (min(w - 4, x1 + int(round(u * 0.18))), seat_y), edge_color, 4, cv2.LINE_AA)
    cv2.addWeighted(overlay, 0.22, frame, 0.78, 0, frame)


def draw_silhouette(frame, angle, active_side, alignment=None, opacity=.28, side_view=False,
                    target_range=(80., 100.), show_guides=False, patient_angle=None,
                    ghost_angle=None, lang="fr", progressive_rom=False, previous_best=None,
                    session_best=None, seated=False, place=None, tone=None):
    """Blend the translucent 3D body into a BGR frame in place.

    Supports blue (male/classic) and pink (female) body palettes; rim glows green/orange
    for alignment and adds subtle edge contrast so it remains clear over bright walls.
    When `seated=True`, draws a translucent chair guide and crops at laptop desk height.
    """
    h, w = frame.shape[:2]
    fill, idle_rim = body_palette()
    edge = idle_rim if alignment is None else OUTLINE_GOOD if alignment[0] else OUTLINE_ADJUST
    if tone is not None:  # fitted on the patient: the colour says how well they are tracked
        fill, edge = TONES[tone]
    if seated and place is None:  # on the patient, their real chair is in the picture already
        ideal_chair = layout_side(w, h, active_side, seated=True) if side_view else layout(w, h, active_side, seated=True)
        _draw_chair_guide(frame, ideal_chair, active_side, side_view, edge)
    data, (x, y) = (_side_frames() if side_view else _frames()).channels(
        w, h, active_side, max(5., angle), seated=seated, place=place
    )
    if data.size == 0:
        return frame
    full = (data.shape[1], data.shape[0])
    # The body is soft and smooth: colour it at half resolution, blend at full resolution.
    small = cv2.resize(data, (max(1, full[0] // 2), max(1, full[1] // 2)), interpolation=cv2.INTER_AREA)
    shade, rim, cover = cv2.split(small.astype(np.float32) * (1 / 255.))
    alpha = cv2.multiply(cover, np.clip(rim * .78 + opacity, 0, .94))
    base = cv2.multiply(shade * .65 + .52, 1 - rim)
    premultiplied = cv2.merge([(base * f + rim * glow) * alpha for f, glow in zip(fill, edge)])
    premultiplied = cv2.resize(premultiplied, full, interpolation=cv2.INTER_LINEAR)
    keep = cv2.resize(1 - alpha, full, interpolation=cv2.INTER_LINEAR)
    region = frame[y:y + data.shape[0], x:x + data.shape[1]]
    blended = region.astype(np.float32) * keep[..., None] + premultiplied
    region[:] = np.clip(blended, 0, 255).astype(np.uint8)

    if show_guides:
        t0, t1 = target_range
        g_angle = (t0 + t1) / 2. if ghost_angle is None else float(ghost_angle)
        _draw_target_ghost_arm(frame, angle, g_angle, active_side, side_view=side_view, seated=seated, place=place)
        arc_color = OUTLINE_GOOD if (alignment and alignment[0]) or tone == "tracked" else (90, 210, 125)
        if side_view:
            ideal = place or layout_side(w, h, active_side, seated=seated)
            _draw_target_arc(frame, (ideal["cx"], ideal["sy"]), ideal["trunk"] * 1.05,
                             active_side, t0, t1, arc_color, side_view=True,
                             active_angle=angle, patient_angle=patient_angle, lang=lang,
                             progressive_rom=progressive_rom, previous_best=previous_best,
                             session_best=session_best)
        else:
            ideal = place or layout(w, h, active_side, seated=seated)
            sides = ("L", "R") if active_side == "both" else (active_side,)
            for s in sides:
                sx = ideal["cx"] + (ideal["sw"] / 2 if s == "R" else -ideal["sw"] / 2)
                _draw_target_arc(frame, (sx, ideal["sy"]), ideal["sw"] * 1.25,
                                 s, t0, t1, arc_color, side_view=False,
                                 active_angle=angle, patient_angle=patient_angle, lang=lang,
                                 progressive_rom=progressive_rom, previous_best=previous_best,
                                 session_best=session_best)
    return frame


def silhouette_frame(video, analysis, mode, processor, mirror, guide, now=None, lang="fr"):
    """Draw the guide on the displayed camera frame; returns (instruction, placement text, alignment)."""
    abduction = processor.config.abduction
    progressive = getattr(processor, "progressive_rom", False)
    previous_best = getattr(processor, "previous_best_deg", None)
    session_best = getattr(processor, "session_best_deg", None)
    seated = bool(getattr(getattr(processor, "plan", None), "seated", False))
    target_min, target_max = abduction.target_min_deg, abduction.target_max_deg
    target = (min(125., previous_best + 5.) if previous_best is not None else 90.) if progressive else (target_min + target_max) / 2
    hold = processor.config.timing.min_hold_time_sec
    reactive = mode == "running"
    phase = getattr(analysis, "phase", None)
    status = getattr(analysis, "status", "")
    calibrating = (mode == "running" and status == "CALIBRATION")
    tracking_ok = status not in ("CALIBRATION", "SUIVI PERDU", "POSITION A AJUSTER", "EPAULES PRETES")
    user_angle = (getattr(analysis, "metrics", None) or {}).get("abduction")
    guide.advance(mode, now, phase=phase, angle=user_angle, target=target, hold=hold, tracking_ok=tracking_ok)
    angle, instruction = guide.step(target, hold, reactive=reactive)
    ghost = guide.ghost_angle(target, hold) if reactive else target
    h, w = video.shape[:2]
    landmarks = getattr(analysis, "landmarks", None)
    filtering = getattr(getattr(processor, "config", None), "filtering", None)
    min_vis = getattr(filtering, "min_landmark_visibility", .5)
    min_s, max_s = (.65 if seated else .70, 1.45 if seated else 1.32) if progressive else (.78, TOO_CLOSE)
    if getattr(processor, "side_view", False):  # camera beside the patient (arm forward): seen side-on
        alignment = side_alignment(landmarks, getattr(analysis, "world_landmarks", None), w, h, processor.arm,
                                   mirror, min_vis, min_scale=min_s, max_scale=max_s, seated=seated)
        draw_silhouette(video, angle, side_facing(processor.arm, mirror), alignment, side_view=True,
                        target_range=(target_min, target_max), show_guides=not calibrating,
                        patient_angle=user_angle, ghost_angle=ghost, lang=lang,
                        progressive_rom=progressive, previous_best=previous_best,
                        session_best=session_best, seated=seated)
    else:
        side = exercise_screen_side(processor.arm, mirror)
        alignment = patient_alignment(landmarks, w, h, mirror, min_visibility=min_vis, side=side,
                                      min_scale=min_s, max_scale=max_s, seated=seated)
        draw_silhouette(video, angle, side, alignment, target_range=(target_min, target_max),
                        show_guides=not calibrating, patient_angle=user_angle, ghost_angle=ghost, lang=lang,
                        progressive_rom=progressive, previous_best=previous_best,
                        session_best=session_best, seated=seated)
    placement = "Placez-vous dans la silhouette" if alignment is None else alignment[1]
    return instruction, placement, alignment
