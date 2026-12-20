"""One analysis pipeline for camera, Streamlit and recorded video.

FrameAnalysis is a presentation-neutral contract: the screens and Willy can consume
the same observed joints, phase, target and cue without influencing assessment.
"""
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
import math
from typing import Optional
from uuid import uuid4

from src.calibration import CalibrationManager
from src.config import ExerciseConfig
from src.geometry import (
    Point2D, PoseLandmarkIndex as I, are_landmarks_visible, to_measurement_space,
    calculate_abduction_angle, calculate_elbow_angle, calculate_trunk_lean,
    calculate_shoulder_shrug, calculate_anterior_drift_angle, calculate_distance_2d,
    calculate_shoulder_reference_angle, side_trunk_length,
)
from src.cues import Cue
from src.exercises import get_exercise
from src.rules_engine import RulesEngine, LiveFeedback, FeedbackLevel, RepetitionEvaluation, cue_feedback
from src.smoothing import MultiMetricSmoother
from src.state_machine import RepetitionStateMachine, ExercisePhase


@dataclass
class FrameAnalysis:
    timestamp_sec: float
    landmarks: list = field(default_factory=list)  # Original normalized detector output.
    metrics: dict = field(default_factory=dict)    # Fresh observations only; None = unavailable.
    status: str = "RECHERCHE"
    cue: LiveFeedback = field(default_factory=lambda: cue_feedback(Cue.PLACE_FACING))
    calibration_progress: Optional[tuple] = None
    phase: ExercisePhase = ExercisePhase.REST
    hold_seconds: float = 0.0
    new_evaluation: Optional[RepetitionEvaluation] = None
    missing_metrics: tuple = ()
    angle_reference: str = "torso"
    world_landmarks: list = field(default_factory=list)  # Fresh estimated depth, optional for rendering.


def repetition_log(evaluation):
    """CSV/JSON values keep unknowns blank and include the acquisition context."""
    m = evaluation.metrics
    return {
        "rep_index": m.rep_index, "bras": m.arm.upper(), "statut": evaluation.status_label,
        "angle_max_deg": round(m.peak_abduction_deg, 1),
        "montee_s": round(m.concentric_duration_sec, 2), "maintien_s": round(m.hold_duration_sec, 2),
        "descente_s": round(m.eccentric_duration_sec, 2),
        "inclinaison_max_deg": (None if "tronc" in m.missing_metrics or m.angle_reference == "vertical"
                                else round(m.max_trunk_lean_deg, 1)),
        "haussement_max_pct": None if "epaule" in m.missing_metrics else round(m.max_shrug_ratio * 100, 1),
        "coude_min_deg": (None if "coude" in m.missing_metrics or not getattr(m, "elbow_measured", True)
                          else round(m.min_elbow_angle_deg, 1)),
        "derive_max_deg": (None if "derive 3D" in m.missing_metrics or m.max_drift_deg is None
                           else round(m.max_drift_deg, 1)),
        "fluidite_pct": m.fluidity_score_pct,
        "reference_angle": m.angle_reference,
        "angle_max_gauche_deg": m.peaks.get("left"), "angle_max_droit_deg": m.peaks.get("right"),
        "ecart_bras_max_deg": None if m.max_asymmetry_deg is None else round(m.max_asymmetry_deg, 1),
        "remarques": "; ".join(evaluation.reasons) if evaluation.reasons else "Seuils du prototype respectes",
        "session_id": m.session_id, "configuration": m.config_snapshot,
        "calibration": m.calibration_snapshot, "mesures_manquantes": list(m.missing_metrics),
    }


CALIBRATION_MARGIN_DEG = 15.  # calibration accepts a resting arm up to target min - 15 deg
REST_MARGIN_DEG = 8.          # rest threshold = resting angle + 8 deg
REST_CEILING_DEG = 45.        # a resting arm is never further than this from the trunk
REST_SETTLE_SEC = 1.4         # still this long = the arm is resting there
REST_SETTLE_RANGE_DEG = 3.
WIDTH_RATIO_RANGE = (.5, 1.8)   # shoulder width vs calibration that still measures
PEAK_KEPT_SEC = 4.          # lost sight after the held peak: the movement is kept this long
FACING_CONFIRMS_TURN = .95      # the picture must show this much narrowing to confirm a depth turn
DEPTH_CONFIRMS_FACING = .75     # with 3D depth, a narrower picture is a turn only if the depth also shows
                                # one shoulder this much (x max_turn_depth_ratio, ~17 deg) nearer: a slouch,
                                # a lean or a bad calibration frame narrows the picture, not the depth
RISE_MARGIN_DEG = 7.          # rise threshold = rest threshold + 7 deg
TARGET_GAP_DEG = 10.          # the rise threshold stays at least 10 deg below the target
SEATED_TILT_ALLOWANCE_DEG = 5.  # seated: shoulder-line tilt allowed before it counts as leaning


# Landmarks of each arm: shoulder, hip, elbow, wrist, ear.
SIDES = {"left": (I.LEFT_SHOULDER, I.LEFT_HIP, I.LEFT_ELBOW, I.LEFT_WRIST, I.LEFT_EAR),
         "right": (I.RIGHT_SHOULDER, I.RIGHT_HIP, I.RIGHT_ELBOW, I.RIGHT_WRIST, I.RIGHT_EAR)}
# Compensation measures, and their label when missing.
MEASURES = (("lean", "tronc"), ("shrug", "epaule"), ("elbow", "coude"), ("drift", "derive 3D"))
# Side-on, the two shoulders nearly overlap; 0.65 allows natural glancing toward the screen
# and broader torso profiles while still rejecting frontal poses (~0.75).
SIDE_ON_MAX_RATIO = .65


def nearest_camera(landmarks, world_landmarks, shoulder, other):
    """Whether `shoulder` is nearer the camera than `other`: by estimated depth (smaller is
    nearer), else by visibility (the far side is partly hidden by the body)."""
    if world_landmarks and len(world_landmarks) >= 33:
        near, far = world_landmarks[shoulder], world_landmarks[other]
        if abs(near.z - far.z) > .05:
            return near.z < far.z
    return landmarks[shoulder].visibility >= landmarks[other].visibility


# MediaPipe numbers each landmark of the left side and its right twin; side-on it often cannot
# tell them apart and swaps the labels from one moment to the next.
MIRROR_PAIRS = ((1, 4), (2, 5), (3, 6), (7, 8), (9, 10), (11, 12), (13, 14), (15, 16), (17, 18), (19, 20),
                (21, 22), (23, 24), (25, 26), (27, 28), (29, 30), (31, 32))
NEAR_SWITCH_SEC = .3      # the other side must look nearer this long before the measured arm changes
NEAR_MARGIN = .25         # ...by this much evidence (visibility difference + depth)
WRONG_SIDE_TIP_SEC = 3.   # the patient really turned the other way: say so after this long


def swap_sides(points):
    """The same body with left and right labels exchanged."""
    if not points or len(points) < 33:
        return points
    out = list(points)
    for a, b in MIRROR_PAIRS:
        out[a], out[b] = points[b], points[a]
    return out


def near_evidence(landmarks, world_landmarks, arm):
    """> 0 when `arm`'s side looks nearer the camera than the other side, < 0 when farther.

    The far side is partly hidden by the body (lower visibility) and further away (larger depth)."""
    near, far = SIDES[arm], SIDES["left" if arm == "right" else "right"]
    picks = (0, 2, 1)   # shoulder, elbow, hip
    vis = sum(landmarks[near[i]].visibility - landmarks[far[i]].visibility for i in picks) / len(picks)
    depth = 0.
    if world_landmarks and len(world_landmarks) >= 33:
        gap = sum(world_landmarks[far[i]].z - world_landmarks[near[i]].z for i in picks) / len(picks)
        depth = max(-1., min(1., gap * 3.))
    return vis + depth


class NearSide:
    """Which side of a side-on patient faces the camera, steady against MediaPipe's label swaps.

    It starts on the patient's working arm and only changes after the other side has clearly
    looked nearer for NEAR_SWITCH_SEC, so the measured arm stays the arm the camera really sees."""

    def __init__(self, arm):
        self.arm = arm
        self.swapped = False
        self._other_since = None
        self._wrong_since = None

    def update(self, landmarks, world_landmarks, now):
        """(landmarks, world) labelled so that the patient's arm is the side nearest the camera."""
        current = "left" if (self.arm == "right") == self.swapped else "right"  # label now measured
        evidence = near_evidence(landmarks, world_landmarks, current)
        if evidence < -NEAR_MARGIN:
            self._other_since = now if self._other_since is None else self._other_since
            if now - self._other_since >= NEAR_SWITCH_SEC:
                self.swapped, self._other_since = not self.swapped, None
        else:
            self._other_since = None
        # Labels say the other arm is nearest, steadily: maybe the patient really faces the other way.
        if self.swapped:
            self._wrong_since = now if self._wrong_since is None else self._wrong_since
        else:
            self._wrong_since = None
        if self.swapped:
            return swap_sides(landmarks), swap_sides(world_landmarks) if world_landmarks else world_landmarks
        return landmarks, world_landmarks

    def wrong_side_for(self, now):
        return 0. if self._wrong_since is None else now - self._wrong_since


def side_check(landmarks, world_landmarks, width, height, arm, min_visibility):
    """Side-on view (flexion): (problem cue or None, side seen, elbow seen) for the `arm` that should
    be nearest the camera. Problems: SIDE_ON (facing the camera), WRONG_SIDE (the other arm nearest
    it), SHOW_SIDE (shoulder and upper body/hip not seen). Works both standing and seated."""
    pts = to_measurement_space(landmarks, width, height)
    sh, _, el = SIDES[arm][:3]
    far_arm = "left" if arm == "right" else "right"
    far_sh = SIDES[far_arm][0]

    def visible(indices):
        return (are_landmarks_visible([pts[i] for i in indices], min_visibility)
                and all(0 <= landmarks[i].x <= 1 and 0 <= landmarks[i].y <= 1 for i in indices))

    trunk, _ = side_trunk_length(pts, arm, min_visibility, raw_landmarks=landmarks)
    far_trunk, _ = side_trunk_length(pts, far_arm, min_visibility, raw_landmarks=landmarks)
    side_ok = trunk is not None
    elbow_ok = visible((sh, el)) and calculate_distance_2d(pts[sh], pts[el]) > .02
    seen_trunk = trunk if side_ok else far_trunk
    if seen_trunk is None:
        return Cue.SHOW_SIDE, side_ok, elbow_ok
    ratio = calculate_distance_2d(pts[I.LEFT_SHOULDER], pts[I.RIGHT_SHOULDER]) / seen_trunk
    depth_turned = False
    if world_landmarks and len(world_landmarks) >= 33:
        w_sh, w_far = world_landmarks[sh], world_landmarks[far_sh]
        if abs(w_sh.z - w_far.z) > .14 and ratio <= .72:
            depth_turned = True
    if ratio > SIDE_ON_MAX_RATIO and not depth_turned:
        return Cue.SIDE_ON, side_ok, elbow_ok          # facing the camera: the angle in the image would be wrong
    if not side_ok or not nearest_camera(landmarks, world_landmarks, sh, far_sh):
        return Cue.WRONG_SIDE, side_ok, elbow_ok       # the other arm is the one the camera sees
    return None, side_ok, elbow_ok


def shoulder_line_tilt(left, right):
    """Angle of the shoulder line from horizontal, in degrees (0 = level)."""
    return abs(math.degrees(math.atan2(left.y - right.y, abs(left.x - right.x) or 1e-9)))


class SessionProcessor:
    def __init__(self, config=None, arm="right", rules_engine=None, exercise=None, plan=None,
                 progressive_rom=False):
        """`exercise` (src.exercises.Exercise, default: abduction) and then the patient's `plan`
        (src.user_profile.Plan) may override the movement thresholds of `config`; everything
        below reads the effective `self.config`."""
        self.exercise = exercise or get_exercise()
        self.plan = plan
        self.progressive_rom = progressive_rom
        self.previous_best_deg = None
        self.session_best_deg = 0.0
        self._base_config = config or ExerciseConfig.from_yaml()
        self.config = self.exercise.apply(self._base_config)
        if plan is not None:
            self.config = plan.apply(self.config)
        # Both-arm exercises measure the two arms together: arm "both" (Phase 10.1). With the camera
        # beside the patient (flexion), the arm is the one nearest the camera.
        self.arm = "both" if self.exercise.both_arms else arm if arm in ("left", "right") else "right"
        self.side_view = self.exercise.side_view
        self.near_side = NearSide(self.arm)  # side-on: the arm nearest the camera, label swaps ignored
        self.rules_engine = rules_engine or RulesEngine(self.config, progressive_rom=progressive_rom)
        self.rules_engine.config = self.config
        self.rules_engine.progressive_rom = progressive_rom
        self.session_id = uuid4().hex
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.smoother = MultiMetricSmoother(self.config.filtering.ema_alpha)
        # Calibration accepts a resting arm a little raised (stiff shoulder or wider torso profile),
        # then rest and rise thresholds adapt cleanly from the calibrated rest pose.
        self._planned_abduction = self.config.abduction
        ceiling = max(45.0 if progressive_rom else 0.0, self.config.abduction.rest_threshold_deg,
                      self.config.abduction.target_min_deg - CALIBRATION_MARGIN_DEG)
        self.calibrator = CalibrationManager(
            self.config.calibration.duration_sec, self.config.calibration.max_variance_ratio,
            self.config.filtering.min_landmark_visibility, ceiling,
            self.config.compensation.max_trunk_lean_deg, view=self.exercise.camera_view,
        )
        self.resting_angle = None      # median resting angle of the last calibration
        self._facing_baseline = None   # shoulder width / torso height at calibration (face check)
        self._facing_samples = []      # ...its values during calibration: the baseline is their median
        self.rest_warning = False      # resting too close to the target: the plan's values were kept
        self.calibrations_done = 0
        self._last_valid_raw = None
        a = self.config.abduction
        self.state_machine = RepetitionStateMachine(a.rest_threshold_deg, a.rising_start_deg,
            a.target_min_deg, a.target_max_deg, self.config.timing.min_hold_time_sec, self.arm,
            progressive_rom=progressive_rom)
        if self.side_view:
            self.state_machine.unmeasured = frozenset({"derive 3D"})  # side-on, drift is not seen
        self.last_evaluation = None
        self.model_info = {}
        self._last_frame_time = None
        self._last_valid_time = None
        self._started = False
        self._need_rest = True
        self.interrupted_attempts = 0
        self._still = []              # (time, angle) of the last REST_SETTLE_SEC, to find the rest
        self.frames_total = 0
        self.checks = {}  # the last front-view checks, for the journal when the measure is blocked
        self.frames_tracked = 0
        self._reset_pair()

    def _reset_pair(self):
        """Both arms: each arm's peak and the largest gap between them in the current movement."""
        self._pair_peaks, self._pair_gap = {}, None

    @staticmethod
    def _facing_ratio(pts):
        """Shoulder width over torso height: smaller when the body turns away from the camera."""
        mid_shoulders = ((pts[I.LEFT_SHOULDER].x + pts[I.RIGHT_SHOULDER].x) / 2, (pts[I.LEFT_SHOULDER].y + pts[I.RIGHT_SHOULDER].y) / 2)
        mid_hips = ((pts[I.LEFT_HIP].x + pts[I.RIGHT_HIP].x) / 2, (pts[I.LEFT_HIP].y + pts[I.RIGHT_HIP].y) / 2)
        torso = math.dist(mid_shoulders, mid_hips)
        return calculate_distance_2d(pts[I.LEFT_SHOULDER], pts[I.RIGHT_SHOULDER]) / torso if torso > 1e-6 else None

    def set_plan(self, plan):
        """Change the plan during a session (gentle after "It hurts") without losing its movements."""
        self.plan = plan
        config = self.exercise.apply(self._base_config)
        self.config = plan.apply(config) if plan is not None else config
        self._planned_abduction = self.config.abduction
        self.rules_engine.config = self.config
        machine, a = self.state_machine, self.config.abduction
        machine.target_min_deg, machine.target_max_deg = a.target_min_deg, a.target_max_deg
        if hasattr(machine, "min_hold_time_sec"):
            machine.min_hold_time_sec = self.config.timing.min_hold_time_sec
        if self.calibrations_done:
            self.calibrations_done -= 1  # re-adapting is not a new calibration
            self._adapt_rest(self.resting_angle)
        else:
            machine.rest_threshold_deg, machine.rising_start_deg = a.rest_threshold_deg, a.rising_start_deg

    def _adapt_rest(self, resting):
        """Rest threshold = max(planned rest, resting + 8 deg); rise = rest + 7 deg.

        In `progressive_rom` mode (post-accident / free-ROM), rests cleanly adapt down to 14 deg so
        limited raises (~30 deg) trigger cleanly and wider body profiles (~28 deg rest) work too.
        """
        planned = self._planned_abduction
        self.calibrations_done += 1
        resting = None if resting is None else round(resting, 1)
        self.resting_angle, self.rest_warning = resting, False
        if self.progressive_rom:
            rest = min(50.0, max(14.0, (resting + 6.0) if resting is not None else 14.0))
            rise = rest + 5.0
        else:
            rest, rise = planned.rest_threshold_deg, planned.rising_start_deg
            if resting is not None and resting + REST_MARGIN_DEG > planned.rest_threshold_deg:
                candidate = resting + REST_MARGIN_DEG
                if candidate + RISE_MARGIN_DEG > planned.target_min_deg - TARGET_GAP_DEG:
                    self.rest_warning = True
                else:
                    rest, rise = candidate, candidate + RISE_MARGIN_DEG
        abduction = replace(planned, rest_threshold_deg=rest, rising_start_deg=rise)
        if abduction != self.config.abduction:
            self.config = replace(self.config, abduction=abduction)
            self.rules_engine.config = self.config
        self.state_machine.rest_threshold_deg, self.state_machine.rising_start_deg = rest, rise
        self.state_machine.resting_deg = resting if self.progressive_rom else None

    def _follow_rest(self, resting):
        """The arm rests somewhere else than at calibration: move the rest and rise thresholds
        with it (progressive ROM only), without counting it as a new calibration."""
        if not self.progressive_rom or resting is None:
            return
        resting = round(min(REST_CEILING_DEG, float(resting)), 1)
        if self.resting_angle is not None and abs(resting - self.resting_angle) < 2.:
            return
        self._adapt_rest(resting)
        self.calibrations_done -= 1

    def _settled(self, now, angle):
        """True once the arm has stayed within a few degrees for REST_SETTLE_SEC."""
        self._still.append((now, angle))
        while len(self._still) > 2 and now - self._still[0][0] > REST_SETTLE_SEC:
            self._still.pop(0)
        values = [a for _, a in self._still]
        return (now - self._still[0][0] >= REST_SETTLE_SEC - .05
                and max(values) - min(values) <= REST_SETTLE_RANGE_DEG)

    def recalibrate(self, arm=None, timestamp_sec=None):
        if timestamp_sec is None:
            timestamp_sec = self._last_frame_time if self._last_frame_time is not None else 0.0
        self.finish()
        if self.arm != "both":  # a both-arm exercise has no arm to choose
            self.arm = arm or self.arm
        self.state_machine.set_arm(self.arm)
        self.near_side = NearSide(self.arm)
        self._facing_samples = []
        self.smoother.reset_all()
        self._last_valid_time = None
        self._last_valid_raw = None
        self._still = []
        self._need_rest = True
        self.last_evaluation = None
        self.calibrator.start(self.arm, timestamp_sec)
        self._calibration_id = uuid4().hex
        self._started = True

    def _pause(self, now):
        self.state_machine.pause()
        gap = None if self._last_valid_time is None else now - self._last_valid_time
        if (gap is not None and gap <= PEAK_KEPT_SEC and self.state_machine.current_phase != ExercisePhase.REST
                and self.state_machine.hold_duration_sec >= self.config.timing.min_hold_time_sec):
            return  # the peak was already held and recorded: a short loss of sight keeps the movement
        if gap is not None and gap > self.config.filtering.tracking_reset_sec:
            if self.state_machine.current_phase != ExercisePhase.REST:
                self.interrupted_attempts += 1
                self.rules_engine.session.interrupted_attempts += 1
            self.state_machine.reset_current_rep()
            self._reset_pair()
            self.smoother.reset_all()
            self._need_rest = True

    def finish(self):
        """Record a stopped, unfinished attempt without fabricating a completed rep."""
        if self.state_machine.current_phase != ExercisePhase.REST:
            self.interrupted_attempts += 1
            self.rules_engine.session.interrupted_attempts += 1
        self.state_machine.reset_current_rep()
        self._reset_pair()
        self._need_rest = True

    def process(self, landmarks, world_landmarks, width, height, timestamp_sec):
        now = float(timestamp_sec)
        if not math.isfinite(now) or (self._last_frame_time is not None and now <= self._last_frame_time):
            raise ValueError("Frame timestamps must be finite and strictly increasing")
        dt = now - self._last_frame_time if self._last_frame_time is not None else 1 / 30
        self._last_frame_time = now
        self.frames_total += 1
        if not self._started:
            self.recalibrate(timestamp_sec=now)
        if dt > self.config.filtering.tracking_reset_sec:
            self._pause(now)
            if self.calibrator.is_calibrating:
                self.calibrator.start(self.arm, now)
        names = ("abduction", "lean", "shrug", "elbow", "drift")
        if self.arm == "both":
            names += ("abduction_left", "abduction_right", "asymmetry")
        frame = FrameAnalysis(now, landmarks or [], metrics={k: None for k in names})
        frame.world_landmarks=list(world_landmarks or [])
        if not landmarks or len(landmarks) < 33:
            self._last_valid_raw = None
            if self.calibrator.is_calibrating:
                self.calibrator.update(None, self.arm, now)
            self._pause(now)
            frame.status = "SUIVI PERDU"
            frame.cue = cue_feedback(Cue.NO_SKELETON)
            return frame

        pts = to_measurement_space(landmarks, width, height)
        if self.side_view:
            # Measure the arm the camera really sees, whatever MediaPipe calls it this frame.
            landmarks, world_landmarks = self.near_side.update(landmarks, world_landmarks, now)
            frame.landmarks, frame.world_landmarks = landmarks, list(world_landmarks or [])
            pts = to_measurement_space(landmarks, width, height)
            return self._process_side(frame, landmarks, world_landmarks, pts, now, dt, width, height)
        arms = ("left", "right") if self.arm == "both" else (self.arm,)
        sh, hip, el, wr, ear = SIDES[arms[0]]
        torso = (I.LEFT_SHOULDER, I.RIGHT_SHOULDER, I.LEFT_HIP, I.RIGHT_HIP)
        min_v = self.config.filtering.min_landmark_visibility

        def visible(indices):
            return (are_landmarks_visible([pts[i] for i in indices], min_v)
                and all(0 <= landmarks[i].x <= 1 and 0 <= landmarks[i].y <= 1 for i in indices))

        shoulders_ok = visible((I.LEFT_SHOULDER, I.RIGHT_SHOULDER)) and calculate_distance_2d(pts[I.LEFT_SHOULDER], pts[I.RIGHT_SHOULDER]) > .05
        elbow_ok = all(visible((SIDES[a][0], SIDES[a][2])) and calculate_distance_2d(pts[SIDES[a][0]], pts[SIDES[a][2]]) > .02
                       for a in arms)
        ears_ok = all(visible((SIDES[a][4],)) for a in arms)
        torso_ok = visible(torso) and calculate_distance_2d(pts[sh], pts[hip]) > .1
        if self.calibrator.is_calibrating:
            # Invisible or off-screen optional landmarks must not be used as observations.
            calibration_pts = [p if visible((i,)) else type(p)(p.x, p.y, 0.) for i,p in enumerate(pts)]
            self.calibrator.update(calibration_pts if shoulders_ok else None, self.arm, now)
            ratio = self._facing_ratio(pts) if torso_ok and shoulders_ok else None
            if ratio is not None:
                self._facing_samples = (self._facing_samples + [ratio])[-90:]
            frame.calibration_progress = self.calibrator.get_progress() if self.calibrator.is_calibrating else None
            if not self.calibrator.is_calibrating and self.calibrator.calibrated_data.is_calibrated:
                self._adapt_rest(self.calibrator.calibrated_data.rest_angle_median_deg)
                # The median of the calibration, not its last frame: one odd frame would make every
                # later frame look turned (the patient then blocked while facing the camera).
                samples = sorted(self._facing_samples) or ([self._facing_ratio(pts)] if torso_ok else [])
                samples = [v for v in samples if v is not None]
                self._facing_baseline = samples[len(samples) // 2] if samples else None
                self._facing_samples = []
        baseline = self.calibrator.calibrated_data
        if baseline.is_calibrated and baseline.reference_mode == "torso" and not torso_ok:
            # Changing angle definitions in a movement would corrupt its peak/timing.
            self.finish()
            self.smoother.reset_all()
            baseline.reference_mode = "shoulders"
        mode = baseline.reference_mode if baseline.is_calibrated else ("torso" if torso_ok else "shoulders")
        frame.angle_reference = mode
        raw = frame.metrics.copy()
        angles, elbows = {}, []
        for a in arms:
            a_sh, a_hip, a_el, a_wr, _ = SIDES[a]
            if elbow_ok and mode == "torso" and torso_ok:
                angles[a] = calculate_abduction_angle(pts[a_sh], pts[a_hip], pts[a_el])
            elif elbow_ok and shoulders_ok and mode == "shoulders":
                angles[a] = calculate_shoulder_reference_angle(pts[I.LEFT_SHOULDER], pts[I.RIGHT_SHOULDER], pts[a_sh], pts[a_el])
            if visible((a_sh, a_el, a_wr)) and calculate_distance_2d(pts[a_el], pts[a_wr]) > 0.02:
                elbows.append(calculate_elbow_angle(pts[a_sh], pts[a_el], pts[a_wr]))
        if self.arm == "both":
            # Each arm is smoothed on its own; the counted angle (the lower arm) is taken after.
            raw["abduction_left"], raw["abduction_right"] = angles.get("left"), angles.get("right")
        else:
            raw["abduction"] = angles.get(self.arm)
        angle_ok = len(angles) == len(arms)
        if len(elbows) == len(arms):
            raw["elbow"] = min(elbows)  # both arms: the more bent elbow
        upper_body_ok = False
        if visible(torso) and math.hypot((pts[I.LEFT_SHOULDER].x + pts[I.RIGHT_SHOULDER].x - pts[I.LEFT_HIP].x - pts[I.RIGHT_HIP].x) / 2,
                (pts[I.LEFT_SHOULDER].y + pts[I.RIGHT_SHOULDER].y - pts[I.LEFT_HIP].y - pts[I.RIGHT_HIP].y) / 2) > .1:
            raw["lean"] = calculate_trunk_lean(*(pts[i] for i in torso))
        elif shoulders_ok and (ears_ok or (self.plan is not None and self.plan.seated)):
            # Sitting / belly-up framing (hips below view): measure trunk lean from the shoulder line
            # and do not require off-screen hips or 3D hip-plane drift.
            raw["lean"] = max(0., shoulder_line_tilt(pts[I.LEFT_SHOULDER], pts[I.RIGHT_SHOULDER]) - SEATED_TILT_ALLOWANCE_DEG)
            upper_body_ok = elbow_ok
        if baseline.is_calibrated and baseline.baseline_ear_shoulder_dist is not None:
            shrugs = [calculate_shoulder_shrug(pts[SIDES[a][4]], pts[SIDES[a][0]], baseline.baseline_ear_shoulder_dist,
                                               baseline.baseline_shoulder_width)
                      for a in arms if visible((SIDES[a][4], SIDES[a][0]))]
            if len(shrugs) == len(arms):
                raw["shrug"] = max(shrugs)
        turned = False
        width_ratio = facing_rel = depth_ratio = None
        if world_landmarks and len(world_landmarks) >= 33:
            drifts = []
            for a in arms:
                a_sh, a_hip, a_el = SIDES[a][:3]
                other_sh, other_hip = SIDES["right" if a == "left" else "left"][:2]
                wpts = [world_landmarks[i] for i in (a_sh, other_sh, a_hip, other_hip, a_el)]
                # World hips inferred outside the image do not establish a visible torso.
                if torso_ok and elbow_ok and are_landmarks_visible(wpts, min_v):
                    lateral = math.dist((wpts[0].x,wpts[0].y,wpts[0].z), (wpts[1].x,wpts[1].y,wpts[1].z))
                    arm_length = math.dist((wpts[0].x,wpts[0].y,wpts[0].z), (wpts[4].x,wpts[4].y,wpts[4].z))
                    if lateral > .05 and arm_length > .05:
                        drifts.append(calculate_anterior_drift_angle(*wpts))
                        depth_ratio = max(depth_ratio or 0., abs(wpts[0].z - wpts[1].z) / lateral)
            if drifts and len(drifts) == len(arms):
                raw["drift"] = max(drifts)
        if baseline.is_calibrated and shoulders_ok:
            width_ratio = calculate_distance_2d(pts[I.LEFT_SHOULDER], pts[I.RIGHT_SHOULDER]) / baseline.baseline_shoulder_width
            # Moving nearer or further changes the shoulder width, not the angle: only a width far
            # from the calibrated one (someone else, a broken pose) blocks the measure.
            if not WIDTH_RATIO_RANGE[0] <= width_ratio <= WIDTH_RATIO_RANGE[1]:
                angle_ok = False
            facing = self._facing_ratio(pts) if torso_ok else None
            facing_rel = facing / self._facing_baseline if facing is not None and self._facing_baseline else None
            narrower = facing_rel is not None and facing_rel < self.config.filtering.min_facing_ratio
            if narrower and (depth_ratio is None
                             or depth_ratio > DEPTH_CONFIRMS_FACING * self.config.filtering.max_turn_depth_ratio):
                angle_ok, turned = False, True  # turned: the 2D angle would be wrong (Phase 5.6)
        if depth_ratio is not None and depth_ratio > self.config.filtering.max_turn_depth_ratio:
            # MediaPipe's depth guess jumps when an arm goes up. Trust it only when the picture
            # agrees (the shoulders look narrower than at calibration) or when it cannot be checked.
            if facing_rel is None or facing_rel < FACING_CONFIRMS_TURN:
                angle_ok, turned = False, True
        self.checks = {"shoulders": shoulders_ok, "elbow": elbow_ok, "torso": torso_ok, "turned": turned,
                       "width_ratio": None if width_ratio is None else round(width_ratio, 2),
                       "facing": None if facing_rel is None else round(facing_rel, 2),
                       "depth": None if depth_ratio is None else round(depth_ratio, 2),
                       "elbow_vis": round(min(pts[SIDES[a][2]].visibility for a in arms), 2)}
        blocked = ("EPAULES PRETES" if shoulders_ok and not elbow_ok else "POSITION A AJUSTER",
                   Cue.FACE_CAMERA if turned and elbow_ok else
                   Cue.SHOULDERS_READY_SHOW_ELBOW if shoulders_ok and not elbow_ok else Cue.SHOW_SHOULDERS_AND_ELBOW)
        return self._count(frame, raw, baseline, angle_ok, blocked, mode, now, dt, width, height, upper_body_ok=upper_body_ok)

    def _process_side(self, frame, landmarks, world_landmarks, pts, now, dt, width, height):
        """Flexion, the camera beside the patient (Phase 10.1): the arm nearest the camera, measured
        against the trunk line of the same side in the image, which is the plane of the movement."""
        sh, hip, el, wr, ear = SIDES[self.arm]
        min_v = self.config.filtering.min_landmark_visibility

        def visible(indices):
            return (are_landmarks_visible([pts[i] for i in indices], min_v)
                and all(0 <= landmarks[i].x <= 1 and 0 <= landmarks[i].y <= 1 for i in indices))

        problem, side_ok, elbow_ok = side_check(landmarks, world_landmarks, width, height, self.arm, min_v)
        trunk_len, hip_ok = side_trunk_length(pts, self.arm, min_v, raw_landmarks=landmarks)
        if problem == Cue.SHOW_SIDE:
            problem = None  # not a placement problem: the frame just lacks the side (blocked below)
        if problem == Cue.WRONG_SIDE:
            # The labels were already put right (NearSide): a frame that still disagrees is
            # MediaPipe hesitating, not the patient turned round. Never block the measure for it.
            problem = None
        if self.calibrator.is_calibrating:
            if side_ok and problem is None:
                calibration_pts = [p if visible((i,)) else type(p)(p.x, p.y, 0.) for i, p in enumerate(pts)]
                self.calibrator.update(calibration_pts, self.arm, now)
            else:
                self.calibrator.refuse(problem or Cue.SHOW_SIDE, now)
            frame.calibration_progress = self.calibrator.get_progress() if self.calibrator.is_calibrating else None
            if not self.calibrator.is_calibrating and self.calibrator.calibrated_data.is_calibrated:
                self._adapt_rest(self.calibrator.calibrated_data.rest_angle_median_deg)
        baseline = self.calibrator.calibrated_data
        if baseline.is_calibrated and baseline.reference_mode == "torso" and not hip_ok:
            # One-way fallback: if hips vanish while seated/side-on, end unfinished rep cleanly and lock vertical.
            self.finish()
            self.smoother.reset_all()
            baseline.reference_mode = "vertical"
        mode = baseline.reference_mode if baseline.is_calibrated else ("torso" if hip_ok else ("vertical" if side_ok else "torso"))
        use_hip = hip_ok and (mode == "torso" or not baseline.is_calibrated)
        frame.angle_reference = mode
        raw = frame.metrics.copy()
        if side_ok and elbow_ok and problem is None and trunk_len is not None:
            ref_hip = pts[hip] if use_hip else Point2D(pts[sh].x, pts[sh].y + trunk_len, pts[sh].visibility)
            angle = calculate_abduction_angle(pts[sh], ref_hip, pts[el])  # trunk or gravity vertical & upper arm
            nose = pts[I.NOSE]
            if visible((I.NOSE,)) and abs(nose.x - pts[sh].x) > .02 and (pts[el].x - pts[sh].x) * (nose.x - pts[sh].x) < 0:
                angle = 0.  # the arm goes behind the body: that is extension, not flexion
            raw["abduction"] = angle
        if visible((sh, el, wr)) and calculate_distance_2d(pts[el], pts[wr]) > .02:
            raw["elbow"] = calculate_elbow_angle(pts[sh], pts[el], pts[wr])
        if use_hip:
            raw["lean"] = calculate_trunk_lean(pts[sh], pts[sh], pts[hip], pts[hip])  # forward or back
        if baseline.is_calibrated and baseline.baseline_ear_shoulder_dist is not None and visible((ear, sh)):
            raw["shrug"] = calculate_shoulder_shrug(pts[ear], pts[sh], baseline.baseline_ear_shoulder_dist,
                                                    baseline.baseline_shoulder_width)
        upper_body_ok = side_ok and elbow_ok and not use_hip
        blocked = ("EPAULES PRETES" if side_ok and problem is None and not elbow_ok else "POSITION A AJUSTER",
                   problem or (Cue.SHOULDERS_READY_SHOW_ELBOW if side_ok else Cue.SHOW_SIDE))
        frame = self._count(frame, raw, baseline, raw["abduction"] is not None, blocked, mode, now, dt, width, height,
                            upper_body_ok=upper_body_ok)
        if (self.near_side.wrong_side_for(now) >= WRONG_SIDE_TIP_SEC and frame.phase == ExercisePhase.REST
                and frame.cue.level != FeedbackLevel.WARNING):
            # Steadily the other arm nearest the camera: a calm tip at rest, the measure goes on.
            frame.cue = cue_feedback(Cue.WRONG_SIDE)
        return frame

    def _count(self, frame, raw, baseline, angle_ok, blocked, mode, now, dt, width, height, upper_body_ok=False):
        """Smooth the measures, then wait for calibration and rest, then count (both views).

        `blocked` is the (status, cue) to show when the angle cannot be measured."""
        # A time-based EMA has the same response at different frame rates.
        alpha = 1 - (1 - self.config.filtering.ema_alpha) ** (min(dt, .1) * 30)
        for name, value in raw.items():
            smoother = self.smoother.get_smoother(name)
            smoother.alpha = alpha
            frame.metrics[name] = smoother.update(value) if value is not None else None
        if self.arm == "both":
            left, right = frame.metrics["abduction_left"], frame.metrics["abduction_right"]
            if left is not None and right is not None:
                frame.metrics["abduction"] = min(left, right)  # a movement counts when both arms get there
                frame.metrics["asymmetry"] = abs(left - right)

        if not baseline.is_calibrated:
            frame.status = "CALIBRATION"
            frame.cue = LiveFeedback(self.calibrator.status_message, FeedbackLevel.INFO, self.calibrator.status_code)
            return frame
        if not angle_ok:
            if (self.state_machine.current_phase != ExercisePhase.REST
                    and self._last_valid_raw is not None
                    and (now - self._last_valid_raw[0]) <= 0.20
                    and blocked[1] not in (Cue.SIDE_ON, Cue.WRONG_SIDE, Cue.FACE_CAMERA)):
                frame.metrics = self._last_valid_raw[1].copy()
                angle_ok = frame.metrics.get("abduction") is not None
            if not angle_ok:
                frame.metrics["abduction"] = None
                if self.arm == "both":
                    frame.metrics["abduction_left"] = frame.metrics["abduction_right"] = frame.metrics["asymmetry"] = None
                self._pause(now)
                frame.status, frame.cue = blocked[0], cue_feedback(blocked[1])
                return frame
        else:
            self._last_valid_raw = (now, frame.metrics.copy())
        self.frames_tracked += 1
        self._last_valid_time = now
        angle = frame.metrics["abduction"]
        settled = self._settled(now, angle)
        if self._need_rest:
            if angle > self.config.abduction.rest_threshold_deg:
                if settled and angle <= REST_CEILING_DEG and self.progressive_rom:
                    self._follow_rest(angle)   # this is where the arm rests: start from here
                else:
                    frame.status = "REPOS REQUIS"
                    frame.cue = cue_feedback(Cue.LOWER_BEFORE_REP)
                    return frame
            self._need_rest = False
        elif (settled and self.state_machine.current_phase == ExercisePhase.REST
              and self.resting_angle is not None and angle < self.resting_angle - 4.):
            self._follow_rest(angle)           # the arm relaxed lower than at calibration
        # Half-belly-up / sitting omits 3D hip drift, seated side-on omits hip lean, and wrist-free
        # tracking omits elbow straightness ("coude") when the wrist leaves the webcam frame.
        drift_unmeasured = self.side_view or (mode == "shoulders" and upper_body_ok)
        unmeasured = {"derive 3D"} if drift_unmeasured else set()
        if self.side_view and upper_body_ok:
            unmeasured.add("tronc")
        if frame.metrics["elbow"] is None:
            unmeasured.add("coude")
        if self.side_view and frame.metrics["shrug"] is None:
            unmeasured.add("epaule")
        self.state_machine.unmeasured = frozenset(unmeasured)
        missing = tuple(label for name, label in MEASURES
                        if frame.metrics[name] is None and label not in unmeasured)
        if mode == "shoulders" and not upper_body_ok:
            missing += ("angle estime depuis les epaules",)
        frame.missing_metrics = missing
        m = frame.metrics
        rep = self.state_machine.update(angle, now, m["lean"], m["shrug"], m["elbow"], m["drift"], missing)
        if rep is not None and self.state_machine.settled_rest is not None:
            self._follow_rest(self.state_machine.settled_rest)
            self.state_machine.settled_rest = None
        frame.phase = self.state_machine.current_phase
        frame.hold_seconds = self.state_machine.hold_duration_sec
        frame.status = ("CADRAGE SERRE" if (mode == "shoulders" and not upper_body_ok)
                        else "SUIVI ACTIF" if not missing else "MESURES PARTIELLES")
        frame.cue = self.rules_engine.evaluate_live_frame(angle, m["lean"], m["shrug"], m["elbow"], frame.phase, m["drift"])
        if self.arm == "both" and frame.phase != ExercisePhase.REST:
            gap = m["asymmetry"]
            self._pair_gap = gap if self._pair_gap is None else max(self._pair_gap, gap)
            for a in ("left", "right"):
                self._pair_peaks[a] = max(self._pair_peaks.get(a, 0.), m[f"abduction_{a}"])
            if gap > self.config.compensation.max_asymmetry_deg and frame.cue.level != FeedbackLevel.WARNING:
                frame.cue = cue_feedback(Cue.ARMS_UNEVEN, FeedbackLevel.WARNING)
        if frame.phase == ExercisePhase.HOLD and frame.hold_seconds >= self.config.timing.min_hold_time_sec:
            frame.cue = cue_feedback(Cue.HOLD_DONE_LOWER)
        if rep and self.arm == "both":
            rep.peaks = {a: round(v, 1) for a, v in self._pair_peaks.items()}
            rep.max_asymmetry_deg = self._pair_gap
            self._reset_pair()
        if rep:
            # Global numbering survives recalibration and arm changes within this processor.
            rep.rep_index = self.rules_engine.session.total_repetitions + 1
            rep.angle_reference = mode
            rep.session_id = self.session_id
            rep.config_snapshot = {"schema_version": 1, "started_at": self.started_at,
                "model": self.model_info.copy(), "captured_frame": {"width": width, "height": height}, **asdict(self.config)}
            rep.calibration_snapshot = {"calibration_id": self._calibration_id, **asdict(baseline)}
            frame.new_evaluation = self.rules_engine.evaluate_repetition(rep)
            self.last_evaluation = frame.new_evaluation
            if rep.peak_abduction_deg is not None:
                self.session_best_deg = max(self.session_best_deg, float(rep.peak_abduction_deg))
        return frame
