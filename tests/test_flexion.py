"""Phase 10.1: the third exercise, one arm raised forward (shoulder flexion), the camera beside the patient."""
from dataclasses import replace

import numpy as np
import pytest

from src.config import ExerciseConfig
from src.cues import Cue, LINES, SETUP
from src.exercises import get_exercise, load_exercises
from src.geometry import PoseLandmarkIndex as I
from src.session_processor import SessionProcessor, repetition_log
from src.silhouette import layout_side, side_alignment, side_facing, silhouette_coverage
from src.synthetic_pose import TRUNK, Point2D, body, rep_angles, side_body
from src.user_profile import Plan
from src.willy import ANCHORS, SIDE_ANCHORS, WillyGuide
from src.willy_lines import WillyScript

WIDTH, HEIGHT = 640, 480
REST = [0.] * 40  # calibration (0.6 s here) and the rest before the first movement


def config():
    c = ExerciseConfig.from_yaml()
    return replace(c, calibration=replace(c.calibration, duration_sec=.6), filtering=replace(c.filtering, ema_alpha=1))


def flexion_processor(arm="right", **plan):
    return SessionProcessor(config(), arm, exercise=get_exercise("flexion"),
                            plan=Plan(exercise="flexion", **plan) if plan else None)


def feed(processor, poses, start=0.):
    frames, t = [], start
    for pts, world in poses:
        frames.append(processor.process(pts, world, WIDTH, HEIGHT, t))
        t += 1 / 30
    return frames


def run(processor, angles, start=0., **pose):
    """Side-on frames at these arm angles; returns (frames, evaluations)."""
    frames = feed(processor, [side_body(angle, **pose) for angle in angles], start)
    return frames, [f.new_evaluation for f in frames if f.new_evaluation]


def one_rep(peak=95.):
    return rep_angles(peak=peak, rise=90)  # a three-second rise, a one-second hold, two seconds down


def with_point(pose, index, dy=0., visibility=None):
    pts, world = pose
    p = pts[index]
    pts[index] = Point2D(p.x, p.y + dy, p.visibility if visibility is None else visibility)
    return pts, world


def placed(angle=0., arm="right", mirror=True, **pose):
    """A side-on patient standing where the side silhouette wants them (the working arm nearest
    the camera, facing that way in the raw picture), seen by a WIDTH x HEIGHT camera."""
    ideal = layout_side(WIDTH, HEIGHT, side_facing(arm, mirror))
    x = ideal["cx"] / WIDTH
    raw_x = 1 - x if mirror else x
    return side_body(angle, arm, facing=arm, center=raw_x * WIDTH / HEIGHT,
                     shift_y=ideal["sy"] / HEIGHT - (.7 - TRUNK), **pose)


def moved(pose, arm="right", scale=1., dx=0., dy=0.):
    """The same patient scaled about the working shoulder (nearer or further) and moved by
    (dx, dy) trunk lengths of the ideal place, in raw picture pixels."""
    pts, world = pose
    shoulder = pts[I.RIGHT_SHOULDER if arm == "right" else I.LEFT_SHOULDER]
    unit = layout_side(WIDTH, HEIGHT)["trunk"]
    sx, sy = shoulder.x * WIDTH, shoulder.y * HEIGHT
    return [Point2D((sx + (p.x * WIDTH - sx) * scale + dx * unit) / WIDTH,
                    (sy + (p.y * HEIGHT - sy) * scale + dy * unit) / HEIGHT, p.visibility) for p in pts], world


# ------------------------------------------------------------------ the exercise and its counting

def test_the_exercise_file_loads_side_on():
    exercises = load_exercises()
    assert list(exercises) == ["abduction", "both_arms", "flexion"]
    exercise = exercises["flexion"]
    assert exercise.side_view and not exercise.both_arms and exercise.camera_view == "side"
    assert exercise.variant == "forward" and exercise.willy_demo == "raise_forward"
    assert exercise.short_name("fr") == "Bras devant" and exercise.short_name("en") == "Arm forward"
    assert exercise.name("fr") == "Flexion de l'épaule" and exercise.name("en") == "Shoulder flexion"
    assert get_exercise("abduction").variant is None and get_exercise("both_arms").variant == "both"
    assert not get_exercise("abduction").side_view


@pytest.mark.parametrize("arm, facing", [("right", "right"), ("right", "left"), ("left", "left"), ("left", "right")])
def test_forward_raises_are_counted_side_on(arm, facing):
    processor = flexion_processor(arm)
    assert processor.side_view and processor.arm == arm
    frames, evaluations = run(processor, REST + one_rep() * 3, arm=arm, facing=facing)
    assert len(evaluations) == 3 and all(e.is_correct for e in evaluations)
    rep = evaluations[0].metrics
    assert rep.arm == arm and rep.peak_abduction_deg == pytest.approx(95, abs=.5)
    assert rep.angle_reference == "torso" and rep.missing_metrics == ()
    assert rep.max_drift_deg is None  # side-on, drift out of the plane is not seen: not "missing" either
    assert all(f.status == "SUIVI ACTIF" for f in frames[40:])
    log = repetition_log(evaluations[0])
    assert log["derive_max_deg"] is None and log["angle_max_deg"] == pytest.approx(95, abs=.5)
    assert log["inclinaison_max_deg"] == 0 and log["coude_min_deg"] == pytest.approx(180, abs=.5)


def test_a_short_raise_is_counted_but_misses_the_target():
    _, evaluations = run(flexion_processor(), REST + one_rep(peak=60.))
    assert len(evaluations) == 1 and not evaluations[0].metrics.target_reached
    assert evaluations[0].metrics.peak_abduction_deg == pytest.approx(60, abs=.5)


def test_an_arm_behind_the_body_is_not_a_flexion():
    processor = flexion_processor()
    run(processor, REST)
    frames, evaluations = run(processor, [-40.] * 30 + [0.] * 10 + [-60.] * 30, start=2.)
    assert all(f.metrics["abduction"] == 0. for f in frames) and not evaluations
    frames, _ = run(processor, [40.] * 5, start=5.)
    assert frames[-1].metrics["abduction"] == pytest.approx(40, abs=.5)


# ------------------------------------------------------------------ placement: side-on, the right side

def test_facing_the_camera_asks_to_turn_side_on():
    processor = flexion_processor()
    frames = feed(processor, [body(0, 0)] * 5)
    assert frames[-1].status == "CALIBRATION" and frames[-1].cue.code == Cue.SIDE_ON
    assert not processor.calibrator.calibrated_data.is_calibrated
    run(processor, REST, start=1.)
    assert processor.calibrator.calibrated_data.is_calibrated
    frames = feed(processor, [body(90, 0)] * 3, start=3.)  # turned back to the camera mid-session
    assert frames[-1].status == "POSITION A AJUSTER" and frames[-1].cue.code == Cue.SIDE_ON
    assert frames[-1].metrics["abduction"] is None


@pytest.mark.parametrize("far_visibility", [.5, 1.])
def test_the_other_arm_toward_the_camera_is_the_wrong_side(far_visibility):
    # The far side either hidden by the body, or seen as well: then its depth tells them apart.
    # Side-on MediaPipe swaps left and right labels by itself, so the arm nearest the camera is
    # measured anyway, and "turn around" is only a calm tip once it has lasted (3 s, at rest).
    frames, _ = run(flexion_processor("right"), [0.] * 30, arm="left", far_visibility=far_visibility)
    assert all(f.cue.code != Cue.WRONG_SIDE for f in frames)          # a moment: no alarm
    frames, _ = run(flexion_processor("right"), [0.] * 120, arm="left", far_visibility=far_visibility)
    assert frames[-1].cue.code == Cue.WRONG_SIDE                       # lasting: the tip
    frames, _ = run(flexion_processor("left"), [0.] * 120, arm="left", far_visibility=far_visibility)
    assert all(f.cue.code != Cue.WRONG_SIDE for f in frames)


def test_a_hidden_side_or_elbow_is_asked_for():
    frames, _ = run(flexion_processor(), [0.] * 5, visibility=.3, far_visibility=.3)
    assert frames[-1].status == "CALIBRATION" and frames[-1].cue.code == Cue.SHOW_SIDE
    processor = flexion_processor()
    run(processor, REST)
    frames = feed(processor, [with_point(side_body(0.), I.RIGHT_ELBOW, visibility=.1)] * 3, start=2.)
    assert frames[-1].status == "EPAULES PRETES" and frames[-1].cue.code == Cue.SHOULDERS_READY_SHOW_ELBOW
    frames = feed(processor, [side_body(0., shift_y=.4)] * 3, start=3.)  # hip below picture: seated fallback tracks upper body
    assert frames[-1].cue.code != Cue.SHOW_SIDE and frames[-1].metrics["abduction"] is not None
    frames = feed(processor, [with_point(side_body(0., far_visibility=.1), I.RIGHT_SHOULDER, visibility=.1)] * 3, start=3.2)
    assert frames[-1].status == "POSITION A AJUSTER" and frames[-1].cue.code == Cue.SHOW_SIDE


def test_the_side_silhouette_first_checks_the_side_seen():
    assert side_alignment([], None, WIDTH, HEIGHT, "right") is None
    assert side_alignment(*placed(), WIDTH, HEIGHT, "right") == (True, "Bonne position")
    assert side_alignment(*placed(arm="left"), WIDTH, HEIGHT, "left") == (True, "Bonne position")
    assert side_alignment(*body(0, 0), WIDTH, HEIGHT, "right") == (False, "Tournez-vous de côté")
    assert side_alignment(*placed(arm="left"), WIDTH, HEIGHT, "right") == (False, "Faites demi-tour")
    no_elbow = with_point(placed(), I.RIGHT_ELBOW, visibility=.1)
    assert side_alignment(*no_elbow, WIDTH, HEIGHT, "right") == (False, "Montrez l'épaule, le coude et la hanche")
    # Without the estimated depth, the near side is told by its visibility (the far side is hidden).
    assert side_alignment(placed()[0], None, WIDTH, HEIGHT, "right") == (True, "Bonne position")


@pytest.mark.parametrize("arm, mirror", [("right", True), ("left", True), ("right", False)])
def test_the_side_silhouette_says_where_to_stand_side_on(arm, mirror):
    pose = placed(arm=arm, mirror=mirror)
    check = lambda **move: side_alignment(*moved(pose, arm, **move), WIDTH, HEIGHT, arm, mirror)  # noqa: E731
    assert check() == (True, "Bonne position")
    assert check(scale=.65) == (False, "Approchez-vous de la caméra")
    assert check(scale=1.3) == (False, "Éloignez-vous de la caméra")
    # Across the picture is a step forward or back: moved toward where they face, they are too far ahead.
    toward_face = 1 if arm == "right" else -1  # in the raw picture, the near arm's side is where they face
    assert check(dx=.5 * toward_face) == (False, "Reculez d'un pas")
    assert check(dx=-.5 * toward_face) == (False, "Avancez d'un pas")
    assert check(dy=.34) == (False, "Baissez un peu la caméra")  # (any lower, the hip leaves the picture)
    assert check(dy=-.34) == (False, "Montez un peu la caméra")


def test_the_side_silhouette_stands_behind_the_middle_with_room_for_the_arm():
    left, right = layout_side(1280, 720, "L"), layout_side(1280, 720, "R")
    assert left["cx"] > 640 and right["cx"] == pytest.approx(1280 - left["cx"]) and left["sy"] == right["sy"]
    assert side_facing("right", mirror=True) == "L" and side_facing("left", mirror=True) == "R"
    assert side_facing("right", mirror=False) == "R"
    for width, height in ((1280, 720), (640, 480), (480, 640)):
        for facing in ("L", "R"):
            ideal = layout_side(width, height, facing)
            unit = ideal["trunk"]
            rest, raised = (silhouette_coverage(width, height, facing, angle, side_view=True) for angle in (0., 90.))
            # In front of the shoulder, at its height: nothing at rest, the arm once raised forward.
            band = slice(int(ideal["sy"] - .12 * unit), int(ideal["sy"] + .12 * unit))
            ahead = (slice(0, int(ideal["cx"] - .5 * unit)) if facing == "L"
                     else slice(int(ideal["cx"] + .5 * unit), width))
            assert rest[band, ahead].max() < .05 and raised[band, ahead].mean() > .15, (width, height, facing)
            columns = np.flatnonzero(raised.max(axis=0) > .5)
            assert columns.min() > 0 and columns.max() < width - 1  # the raised arm stays in the picture


def test_the_side_on_cues_are_setup_cues_with_their_own_lines():
    script = WillyScript()
    for code, line_id in ((Cue.SIDE_ON, "E3.11"), (Cue.WRONG_SIDE, "E3.12"), (Cue.SHOW_SIDE, "E3.13"),
                          (Cue.CAL_SHOW_SIDE_REST, "E3.14")):
        assert code in SETUP and LINES[code] == line_id
        assert script.text(line_id, "fr") and script.text(line_id, "en")
    assert script.text("E3.11", "en") == "Turn sideways: the camera should see you side-on."


# ------------------------------------------------------------------ calibration and compensations

def test_side_calibration_learns_the_side_seen():
    processor = flexion_processor()
    feed(processor, [side_body(0.)])
    assert processor.calibrator.status_code == Cue.CAL_SHOW_SIDE_REST or processor.calibrator.is_calibrating
    run(processor, REST, start=1 / 30)
    data = processor.calibrator.calibrated_data
    assert data.is_calibrated and processor.resting_angle == 0.
    # Side-on the shoulders overlap: the scale is three quarters of the trunk length seen.
    assert data.baseline_shoulder_width == pytest.approx(.45 * .75, abs=.005)
    assert data.baseline_ear_shoulder_dist == pytest.approx(.15, abs=.005)
    assert data.baseline_trunk_lean_deg == pytest.approx(0, abs=.5)


def test_side_calibration_refuses_a_raised_arm_or_a_lean():
    processor = flexion_processor()
    frames, _ = run(processor, [75.] * 5)  # above the target minus the margin: not a rest
    assert frames[-1].cue.code == Cue.CAL_LOWER_ARM
    frames, _ = run(processor, [0.] * 5, start=1., lean=15.)
    assert frames[-1].cue.code == Cue.CAL_STRAIGHTEN
    assert not processor.calibrator.calibrated_data.is_calibrated


def test_leaning_back_is_flagged_live_and_after_the_movement():
    processor = flexion_processor()
    run(processor, REST)
    frames, evaluations = run(processor, one_rep(), start=2., lean=15.)
    assert any(f.cue.code == Cue.KEEP_TRUNK_STRAIGHT for f in frames)
    assert frames[60].metrics["lean"] == pytest.approx(15, abs=.5)
    # The angle is measured against the trunk: leaning back does not add to it.
    assert evaluations[0].metrics.peak_abduction_deg == pytest.approx(95, abs=.5)
    from src.rules_engine import ERR_TRUNK_LEAN
    assert ERR_TRUNK_LEAN in [error.category for error in evaluations[0].errors]


def test_a_shrug_is_measured_side_on():
    processor = flexion_processor()
    run(processor, REST)
    frames, _ = run(processor, [60.] * 5, start=2.)
    assert frames[-1].metrics["shrug"] == pytest.approx(0, abs=.01)
    frames = feed(processor, [with_point(side_body(60.), I.RIGHT_SHOULDER, dy=-.06)] * 5, start=2.2)
    assert frames[-1].metrics["shrug"] == pytest.approx(.06 / (.45 * .75), abs=.01)
    assert frames[-1].cue.code == Cue.KEEP_SHOULDER_LOW


# ------------------------------------------------------------------ Willy, the coach and the screens

def test_willy_turns_side_on_to_mirror_and_to_demonstrate():
    guide = WillyGuide()
    processor = flexion_processor()
    frames, _ = run(processor, REST + [i * 1.5 for i in range(60)])
    pose = None
    for step in range(30):
        pose = guide.update(frames[-1], "running", processor, mirror=True, now=step * .05)
    assert pose.side and pose.arm_r == pytest.approx(frames[-1].metrics["abduction"], abs=2) and pose.arm_l == 0
    assert guide._head_layer(pose).startswith("side_head_") and guide._arm_layer("L", pose) is None
    assert guide._arm_layer("R", pose) == f"side_armR_{int(round(pose.arm_r / 10) * 10):03d}"
    image = guide.compose()
    assert image.shape[2] == 4 and image[..., 3].max() > 0
    # The demo's circles land on the one shoulder and arm seen side-on.
    assert guide.anchor("shoulder_L", 560, 581) == guide.anchor("shoulder_R", 560, 581)
    assert SIDE_ANCHORS["arm_R"][0] < SIDE_ANCHORS["shoulder_R"][0] < ANCHORS["shoulder_R"][0]  # he faces left
    guide.demo_side, guide.demo_angle = "R", 90.
    guide.perform("demo", now=10.)
    for step in range(30):
        pose = guide.update(frames[-1], "ready", processor, now=10. + step * .05)
    assert pose.side and pose.arm_r == pytest.approx(90, abs=1)
    one_arm = SessionProcessor(config(), "right", exercise=get_exercise("abduction"))
    for step in range(30):
        pose = guide.update(frames[-1], "ready", one_arm, now=12. + step * .05)
    assert not pose.side  # the front view again for one arm sideways
    assert guide.anchor("shoulder_L", 560, 581) != guide.anchor("shoulder_R", 560, 581)


def test_willy_faces_the_patient_to_cheer():
    guide = WillyGuide()
    processor = flexion_processor()
    frames, _ = run(processor, REST)
    guide.perform("cheer", now=1.)
    pose = guide.update(frames[-1], "ready", processor, now=1.1)
    assert not pose.side


def test_lines_speak_of_the_arm_forward():
    script = WillyScript()
    script.variant = "forward"
    assert script.text("E4.01", "fr") == "Quand vous voulez, levez doucement le bras devant vous."
    assert script.text("E4.01", "en") == "Whenever you like, gently raise your arm in front of you."
    assert script.text("S6.01", "fr") == "Voici votre exercice : lever le bras devant vous."
    assert script.text("S6.05", "en") == "Keep your body straight, without leaning back."
    assert script.text("E4.05", "fr") == WillyScript().text("E4.05", "fr")  # lines without the arm's way don't change
    assert script.text("S4.12", "fr").startswith("Posez la caméra à côté de vous")


def test_the_guidance_speaks_of_the_arm_forward_and_of_turning():
    from src.dashboard import FORWARD_TEXT, patient_guidance
    from src.i18n import tr
    from src.rules_engine import cue_feedback
    from src.session_processor import FrameAnalysis
    processor = flexion_processor()
    assert patient_guidance(FrameAnalysis(0.), "ready", processor)[1].startswith("Mettez-vous de profil")
    for french in FORWARD_TEXT.values():
        assert tr(french, "en") != french, f"untranslated: {french}"
    facing = FrameAnalysis(0., status="POSITION A AJUSTER", cue=cue_feedback(Cue.SIDE_ON))
    assert patient_guidance(facing, "running", processor) == (
        "Tournez-vous de côté", "La caméra doit vous voir de profil.", "CADRAGE")
    wrong = FrameAnalysis(0., status="CALIBRATION", cue=cue_feedback(Cue.WRONG_SIDE))
    assert patient_guidance(wrong, "running", processor, lang="en")[:2] == (
        "Turn around", "Your working arm should be nearest the camera.")
    # One arm sideways keeps its own guidance for the same cue.
    one_arm = SessionProcessor(config(), "right")
    assert patient_guidance(facing, "running", one_arm)[0] == "Ajustez le cadrage"


def test_the_screen_shows_the_side_silhouette():
    from src.dashboard import render_dashboard
    from src.patient_controls import patient_buttons
    from src.session_processor import FrameAnalysis
    assert "silhouette" in [b.action for b in patient_buttons(silhouette=False)]
    assert "silhouette" not in [b.action for b in patient_buttons(silhouette=None)]
    camera = np.full((HEIGHT, WIDTH, 3), 70, np.uint8)
    processor = flexion_processor()
    drawn = {}
    for on in (False, True):
        image = render_dashboard(camera.copy(), FrameAnalysis(1., metrics={}), processor, mode="ready",
                                 output_size=(1280, 840), willy=WillyGuide(), cache=False, silhouette=on)
        image = image[0] if isinstance(image, tuple) else image
        drawn[on] = int(((image[..., 0].astype(int) - image[..., 2].astype(int)) > 60).sum())
    assert drawn[True] > drawn[False] + 5000


# ------------------------------------------------------------------ the physio's choice, results, history

def test_the_physio_can_pick_the_arm_forward():
    from src.physio_settings import SettingsForm
    config_ = ExerciseConfig.from_yaml()
    exercises = load_exercises()
    plans = {key: Plan.from_config(exercise.apply(config_), key) for key, exercise in exercises.items()}
    names = {key: {lang: exercise.short_name(lang) for lang in ("fr", "en")} for key, exercise in exercises.items()}
    form = SettingsForm(plans["abduction"], plans=plans, both=("both_arms",), names=names)
    form.step("exercise", 1)
    form.step("exercise", 1)
    assert form.plan.exercise == "flexion" and form.value_text("exercise", "", "fr") == "Bras devant"
    form.step("arm", 1)  # the arm nearest the camera is chosen like one arm sideways
    assert form.plan.arm == "right" and form.value_text("arm", "", "fr") == "Droit"
    form.step("exercise", 1)
    assert form.plan.exercise == "abduction"  # round the three exercises
    assert form.all_plans()["flexion"].arm == "right"


def test_flexion_sessions_are_saved_without_a_drift_value(tmp_path, monkeypatch):
    from src import session_store
    monkeypatch.setenv("MOUVEMENT_DATA_DIR", str(tmp_path))
    _, evaluations = run(flexion_processor(), REST + one_rep() + one_rep(peak=85.))
    log = session_store.SessionLog.start("flexion", "right", Plan(exercise="flexion"))
    for i, evaluation in enumerate(evaluations):
        log.add_rep(evaluation, i * 6.)
    record = log.record()
    assert record["exercise"] == "flexion" and record["arm"] == "right"
    assert [rep["peak_deg"] for rep in record["reps"]] == [pytest.approx(95, abs=.5), pytest.approx(85, abs=.5)]
    assert np.isfinite(record["totals"]["best_peak_deg"])


def test_the_app_runs_a_flexion_session_from_the_physios_choice(monkeypatch, tmp_path):
    from dataclasses import asdict
    from src.willy_lines import shared_script
    from tests import app_fakes
    from tests.app_fakes import ScriptedWindow, make_app
    from tests.test_sets import patient

    def detect(self, frame, timestamp_ms):
        angle = 0. if self.calls < self.rest else self.cycle[(self.calls - self.rest) % len(self.cycle)]
        self.calls += 1
        landmarks, self.last_world_landmarks = side_body(angle)  # side-on, right arm nearest the camera
        return landmarks

    monkeypatch.setattr(app_fakes.FakeDetector, "detect", detect)
    plan = asdict(Plan(exercise="flexion", arm="right", reps_per_set=2, sets=1))
    window = ScriptedWindow(patient)
    app = make_app(monkeypatch, tmp_path, window, language="en", tour_done=True, plan=plan, exercise="flexion")
    assert app.exercise.id == "flexion" and app.processor.side_view and shared_script().variant == "forward"
    assert app.silhouette_state() is False  # offered side-on too, off until the patient turns it on
    assert app.run() == 0
    assert app.processor.rules_engine.session.total_repetitions == 2
    assert [r["exercise"] for r in app.exercise_sessions()] == ["flexion"]
    # The physio goes back to one arm sideways: its own history, Willy's own wording.
    app.set_exercise("abduction")
    assert not app.processor.side_view and shared_script().variant is None
    assert app.exercise_sessions() == [] and app.silhouette_state() is not None


def test_the_tour_sets_the_camera_up_beside_the_patient(tmp_path):
    from src.willy_lines import shared_script
    from tests.test_willy_tour import Harness
    shared_script().variant = "forward"
    h = Harness(tmp_path, language="fr")
    h.processor.side_view = True
    d = h.director
    h.frame()  # the director knows the session (and its side view) from the frames
    d._start(d._camera_setup())
    h.frame()
    assert h.line == "S4.01" and d.want_silhouette is True and d.allowed == ("silhouette",)
    h.until("S4.02")
    assert h.text == "Placez-vous de profil, à 2 mètres environ, le bras et la hanche bien visibles."
    h.until("S4.12")
    assert h.text == "Posez la caméra à côté de vous, à hauteur d'épaule." and not d.wants_tracking
    h.until("S4.04")  # the side silhouette shows where to stand
    assert d.wants_tracking and h.text == ("Vous voyez cette forme bleue ? Placez-vous de profil pour que le haut "
                                           "de votre corps rentre dedans.")
    h.alignment = side_alignment(*body(0, 0), WIDTH, HEIGHT, "right")
    h.until("E3.11", seconds=8)
    assert h.text == "Tournez-vous de côté : la caméra doit vous voir de profil."
    h.alignment = side_alignment(*placed(arm="left"), WIDTH, HEIGHT, "right")
    h.until("E3.12", seconds=8)
    h.alignment = side_alignment(*moved(placed(), scale=1.3), WIDTH, HEIGHT, "right")
    h.until("S4.06", seconds=8)
    assert h.text == "Éloignez-vous un peu de la caméra."
    h.alignment = side_alignment(*moved(placed(), dx=.5), WIDTH, HEIGHT, "right")
    h.until("S4.07", seconds=8)
    assert h.text == "Reculez d'un petit pas."
    h.alignment = side_alignment(*placed(), WIDTH, HEIGHT, "right")
    h.until("S4.09", seconds=8)
    h.until("S4.10")  # the silhouette's button, side-on too
    assert not d.wants_tracking


def test_seated_side_flexion_works_without_visible_hips_and_with_slight_turn():
    from src.session_processor import SIDE_ON_MAX_RATIO, side_check
    assert SIDE_ON_MAX_RATIO == pytest.approx(0.65)
    # 1. Slight 3/4 turn toward webcam (ratio ~0.54 <= 0.60) still tracks; full frontal (>0.60) rejects.
    norms, worlds = placed()
    sh_l = norms[I.LEFT_SHOULDER]
    sh_r = norms[I.RIGHT_SHOULDER]
    mid_x = (sh_l.x + sh_r.x) / 2
    half_dx = 0.24 * (HEIGHT / WIDTH) / 2  # ~0.53 * 0.45 trunk
    angled = list(norms)
    angled[I.LEFT_SHOULDER] = type(sh_l)(mid_x - half_dx, sh_l.y, 1.0)
    angled[I.RIGHT_SHOULDER] = type(sh_r)(mid_x + half_dx, sh_r.y, 1.0)
    assert side_check(angled, worlds, WIDTH, HEIGHT, "right", 0.5)[0] is None
    assert side_check(*body(0, 0), WIDTH, HEIGHT, "right", 0.5)[0] == Cue.SIDE_ON

    # 2. Seated / half-belly-up (hips hidden below desk): calibrates on vertical axis and counts CORRECT.
    def hide_hips(pose):
        return with_point(with_point(pose, I.RIGHT_HIP, visibility=0.1), I.LEFT_HIP, visibility=0.1)

    processor = flexion_processor()
    feed(processor, [hide_hips(side_body(0.)) for _ in REST])
    data = processor.calibrator.calibrated_data
    assert data.is_calibrated and data.reference_mode == "vertical"
    frames = feed(processor, [hide_hips(side_body(a)) for a in one_rep()], start=2.)
    evals = [f.new_evaluation for f in frames if f.new_evaluation]
    assert len(evals) == 1 and evals[0].status_label == "CORRECT"
    assert evals[0].metrics.angle_reference == "vertical"
    assert repetition_log(evals[0])["inclinaison_max_deg"] is None
    assert side_alignment(*hide_hips(placed()), WIDTH, HEIGHT, "right") == (True, "Bonne position")


def test_flexion_preview_gives_arm_specific_shoulder_direction():
    from types import SimpleNamespace
    from src.exercise_preview import GuidedProgram, _preview_copy, render_preview
    script = WillyScript()
    assert "right" in script.text("P1.03", "en", choice=0)
    assert "left" in script.text("P1.03", "en", choice=1)
    assert "droite" in script.text("P1.03", "fr", choice=0)
    assert "gauche" in script.text("P1.03", "fr", choice=1)
    assert "DROITE" in _preview_copy("flexion", "right")["view"]
    assert "GAUCHE" in _preview_copy("flexion", "left")["view"]
    prog = GuidedProgram(index=1)
    for arm in ("right", "left"):
        for lang in ("fr", "en"):
            prof = SimpleNamespace(arm=arm, silhouette_body="makehuman-male", text_scale=1.0, high_contrast=False)
            img, _ = render_preview(prog, prof, config(), output_size=(1280, 840), language=lang)
            assert img.shape == (840, 1280, 3)



def test_mediapipe_swapping_left_and_right_side_on_does_not_stop_the_movement():
    """Side-on, MediaPipe often swaps the labels for a few frames: the near arm is still measured."""
    from src.session_processor import swap_sides
    processor = flexion_processor("right")
    run(processor, REST)
    assert processor.calibrator.calibrated_data.is_calibrated
    poses = []
    for i, angle in enumerate(one_rep(80.)):
        pts, world = side_body(angle)
        if (i // 12) % 2:  # every other 0.4 s the labels are swapped
            pts, world = swap_sides(pts), swap_sides(world)
        poses.append((pts, world))
    frames = feed(processor, poses, start=2.)
    assert all(f.cue.code != Cue.WRONG_SIDE for f in frames)
    measured = [f.metrics["abduction"] for f in frames if f.metrics["abduction"] is not None]
    assert len(measured) > .9 * len(frames) and max(measured) > 75
    assert [f.new_evaluation for f in frames if f.new_evaluation]
