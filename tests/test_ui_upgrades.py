"""Unit tests for smart silhouette pacing, pink/blue gender toggles, angle gauge, and transitions."""
from dataclasses import replace as dc_replace
import numpy as np
import pytest

from src.config import ExerciseConfig
from src.dashboard import render_dashboard
from src.home_screen import home_buttons
from src.patient_controls import PatientControls, dashboard_action_at, patient_buttons
from src.session_processor import FrameAnalysis, SessionProcessor
from src.silhouette import FILL, FILL_FEMALE, SilhouetteGuide, body_palette, current_body, use_body
from src.state_machine import ExercisePhase
from tests.app_fakes import ScriptedWindow, make_app


@pytest.fixture(autouse=True)
def _restore_silhouette_body():
    prev = current_body()
    yield
    use_body(prev)


def test_smart_silhouette_waits_at_rest_then_paces_with_patient():
    guide = SilhouetteGuide()
    # Before Start (ready): demonstrates the cycle so the patient learns it.
    for t in np.linspace(0.0, 3.5, 8):
        guide.advance("ready", now=float(t), phase=ExercisePhase.REST, angle=0.0, target=90.0, hold=0.5)
    demo_angle, _ = guide.step(90.0, 0.5, reactive=False)
    assert demo_angle > 60.0

    # Once running: stays calmly at 0 deg while the patient's arm is still at rest.
    guide = SilhouetteGuide()
    for t in np.linspace(0.0, 2.0, 21):
        guide.advance("running", now=float(t), phase=ExercisePhase.REST, angle=8.0, target=90.0, hold=0.5)
    rest_angle, rest_label = guide.step(90.0, 0.5, reactive=True)
    assert rest_angle == 0.0 and rest_label == "Repos"

    # When the patient lifts (RISING), the guide paces smoothly upward without jumping to 90 at once.
    guide.advance("running", now=2.4, phase=ExercisePhase.RISING, angle=35.0, target=90.0, hold=0.5)
    rise_angle, rise_label = guide.step(90.0, 0.5, reactive=True)
    assert 10.0 < rise_angle < 80.0 and rise_label == "Levez"

    # During HOLD, reaches/holds target; during LOWERING, glides smoothly down.
    for t in np.linspace(2.6, 4.0, 15):
        guide.advance("running", now=float(t), phase=ExercisePhase.HOLD, angle=88.0, target=90.0, hold=0.5)
    hold_angle, hold_label = guide.step(90.0, 0.5, reactive=True)
    assert hold_angle > 80.0 and hold_label == "Maintenez"

    guide.advance("running", now=4.5, phase=ExercisePhase.LOWERING, angle=50.0, target=90.0, hold=0.5)
    lower_angle, lower_label = guide.step(90.0, 0.5, reactive=True)
    assert lower_angle < hold_angle and lower_label == "Redescendez"


def test_silhouette_palette_supports_blue_male_and_pink_female():
    assert body_palette("makehuman-male")[0] == FILL
    assert body_palette("makehuman-female")[0] == FILL_FEMALE
    assert FILL_FEMALE[2] > FILL_FEMALE[0]  # BGR: pink/red channel dominates blue


def test_one_click_silhouette_sex_button_on_dashboard_and_home(monkeypatch, tmp_path):
    # Dashboard stage button appears when silhouette is visible and validates click hit-testing.
    buttons = patient_buttons(mode="ready", silhouette=True, silhouette_body="makehuman-female")
    sex_btn = next(b for b in buttons if b.action == "silhouette_sex")
    assert sex_btn.label == "Femme (Rose)"
    cx = (sex_btn.bounds[0] + sex_btn.bounds[2]) // 2
    cy = (sex_btn.bounds[1] + sex_btn.bounds[3]) // 2
    assert dashboard_action_at(cx, cy, mode="ready", silhouette=True, silhouette_body="makehuman-female") == "silhouette_sex"
    assert PatientControls().apply("silhouette_sex")

    # Home screen exposes the 1-click silhouette sex toggle once tour is done, and App toggles/saves it.
    app = make_app(monkeypatch, tmp_path, ScriptedWindow(), language="en", tour_done=True)
    app.start()
    try:
        home_btns = {a: lbl for a, lbl, _ in home_buttons(app.director)}
        assert "silhouette_sex" in home_btns
        app.toggle_silhouette_body()
        assert app.profile.silhouette_body == "makehuman-female"
        app.toggle_silhouette_body()
        assert app.profile.silhouette_body == "makehuman-male"
    finally:
        app.close()


def test_screen_transition_cross_fades_smoothly(monkeypatch, tmp_path):
    app = make_app(monkeypatch, tmp_path, ScriptedWindow(), language="en", tour_done=True)
    app.start()
    try:
        first = app.draw()
        app.open_modal("pin")
        blended = app.draw()
        assert blended.shape == first.shape
        assert app._transition_from is not None
    finally:
        app.close()


def test_live_angle_gauge_renders_during_running_session():
    proc = SessionProcessor(ExerciseConfig.from_yaml())
    cam = np.full((480, 640, 3), 80, np.uint8)
    ana = FrameAnalysis(0., metrics={"abduction": 86.}, status="SUIVI ACTIF", phase=ExercisePhase.HOLD)
    img = render_dashboard(cam, ana, proc, mode="running", lang="en")
    assert img.shape == (840, 1280, 3)


def test_skip_home_and_skip_tour_default_silhouette_to_male_when_unconfigured(monkeypatch, tmp_path):
    from src import silhouette
    from tests.test_willy_tour import Harness

    # 1. --skip-home defaults unconfigured silhouette to makehuman-male (Man / Blue).
    app = make_app(monkeypatch, tmp_path, ScriptedWindow(), args=("--skip-home",))
    app.start()
    try:
        assert app.profile.silhouette_body == "makehuman-male" == silhouette.current_body()
    finally:
        app.close()

    # 2. Skipping the first-use tour also defaults unconfigured silhouette to makehuman-male.
    h = Harness(tmp_path / "skip_tour")
    h.director.open()
    h.until("S1.02")
    h.press("lang_en")
    h.until("S1.06")
    h.press("skip")
    h.until("S2.06")
    h.press("understand")
    h.run(3)
    assert h.profile.silhouette_body == "makehuman-male"


def test_silhouette_ghost_demo_activates_after_idle_while_solid_stays_at_rest():
    guide = SilhouetteGuide()
    for t in np.linspace(0.0, 3.6, 37):
        guide.advance("running", now=float(t), phase=ExercisePhase.REST, angle=6.0, target=90.0, hold=0.5)
    # Solid guide stays calm at 0 deg; faint ghost animates upward after >2s at rest.
    solid_angle, solid_label = guide.step(90.0, 0.5, reactive=True)
    assert solid_angle == 0.0 and solid_label == "Repos"
    assert guide.rest_idle_sec > 3.0
    assert guide.ghost_angle(90.0, 0.5) > 20.0

    # Lifting clears idle demo and locks onto patient tempo.
    guide.advance("running", now=3.9, phase=ExercisePhase.RISING, angle=42.0, target=90.0, hold=0.5)
    assert guide.rest_idle_sec == 0.0
    assert guide.ghost_angle(90.0, 0.5) == 90.0


def test_complete_voice_guidance_speaks_phases_and_resets_across_reps():
    from src.audio_feedback import AudioCoach
    from src.cues import Cue
    from src.rules_engine import RepetitionEvaluation, cue_feedback
    from src.state_machine import RepetitionMetrics

    cfg = ExerciseConfig.from_yaml().audio
    assert cfg.guidance_mode == "complete"
    assert cfg.announce_every_reps == 1

    spoken = []
    coach = AudioCoach.from_config(cfg, enabled=False, language="en")
    coach.enabled = True
    coach.speak = lambda message=None, priority=False, force=False, line=None: (
        spoken.append((line.id if line else message, priority, force)) or True
    )

    # Active phase cues (including priority hold & lower milestones) are spoken.
    assert coach.speak_cue(cue_feedback(Cue.READY_RAISE))
    assert coach.speak_cue(cue_feedback(Cue.HOLD_TARGET))
    assert coach.speak_cue(cue_feedback(Cue.HOLD_DONE_LOWER))
    assert [s[0] for s in spoken] == ["E4.01", "E4.04", "E4.05"]
    assert spoken[1][1] is True and spoken[2][1] is True

    # Every rep evaluation is announced by voice (not skipped until rep 5).
    metrics = RepetitionMetrics(
        rep_index=1, arm="right", peak_abduction_deg=90.0, target_reached=True,
        concentric_duration_sec=2.0, hold_duration_sec=1.0, eccentric_duration_sec=2.0,
        total_duration_sec=5.0, max_trunk_lean_deg=2.0, max_shrug_ratio=0.05, min_elbow_angle_deg=170.0,
    )
    ev1 = RepetitionEvaluation(
        rep_index=1, arm="right", is_correct=True, status_label="CORRECT",
        reasons=[], errors=[], metrics=metrics,
    )
    assert coach.speak_evaluation(ev1)
    assert coach.speak_cue(cue_feedback(Cue.HOLD_TARGET))


def test_dashboard_explains_tight_framing_and_target_slice():
    from src.dashboard import patient_guidance
    from src.i18n import tr

    proc = SessionProcessor(ExerciseConfig.from_yaml())
    tight = FrameAnalysis(0., metrics={"abduction": 5.}, status="CADRAGE SERRE", phase=ExercisePhase.REST)
    title_fr, body_fr, tag_fr = patient_guidance(tight, "running", proc, lang="fr")
    assert "tête" in body_fr and tag_fr == "CADRAGE SERRÉ"
    assert "head" in tr(body_fr, "en") and tr(tag_fr, "en") == "TIGHT FRAMING"
    assert tr(title_fr, "en") == "Show upper body"
    for status, phase in (("CALIBRATION", ExercisePhase.REST),
                          ("SUIVI ACTIF", ExercisePhase.REST), ("SUIVI ACTIF", ExercisePhase.RISING),
                          ("SUIVI ACTIF", ExercisePhase.HOLD), ("SUIVI ACTIF", ExercisePhase.LOWERING)):
        ana = FrameAnalysis(0., metrics={"abduction": 60.}, status=status, phase=phase)
        for text in patient_guidance(ana, "running", proc, lang="en"):
            assert tr(text, "en") != text, f"untranslated EN guidance: {text}"


def test_sitting_half_belly_up_without_hips_evaluates_reps_and_hold_done_lowers():
    from dataclasses import replace as dc_replace
    from src.cues import Cue
    from src.synthetic_pose import body

    cfg = ExerciseConfig.from_yaml()
    cfg = dc_replace(
        cfg,
        calibration=dc_replace(cfg.calibration, duration_sec=0.5),
        filtering=dc_replace(cfg.filtering, ema_alpha=1.0),
    )
    proc = SessionProcessor(cfg)  # default plan (seated=False) still accepts belly-up sitting

    def belly_up(angle, elbow_deg=175.0):
        pts, world = body(angle, seated=False)
        for idx in range(23, 33):  # hips and legs below desk / camera bottom
            pts[idx] = dc_replace(pts[idx], y=1.3, visibility=0.0)
        # Keep slight natural elbow curve if elbow_deg requested (no geometry tweak needed for 175)
        return pts, world

    angles = [0] * 30 + [i * 1.5 for i in range(61)] + [90] * 30 + [90 - i * 1.5 for i in range(1, 61)] + [0] * 10
    evals = []
    status_seen = None
    for i, deg in enumerate(angles):
        frame = proc.process(*belly_up(deg), 640, 480, i / 30.0)
        if frame.status == "SUIVI ACTIF":
            status_seen = frame.status
        if frame.new_evaluation:
            evals.append(frame.new_evaluation)
    assert status_seen == "SUIVI ACTIF"
    assert len(evals) == 1
    assert evals[0].status_label == "CORRECT" and evals[0].is_correct

    # Also verify Cue.HOLD_DONE_LOWER still fires when hold finishes even if elbow warning happened earlier.
    bent_angles = [0] * 30 + [i * 1.5 for i in range(61)] + [90] * 30
    last_frame = None
    for i, deg in enumerate(bent_angles):
        pts, world = body(deg)
        if deg >= 50:
            # Bend right elbow upward (<120 deg) so KEEP_ARM_STRAIGHT warning triggers while holding.
            pts[16] = dc_replace(pts[14], x=pts[12].x, y=pts[14].y - 0.18)
        last_frame = proc.process(pts, world, 640, 480, 10.0 + i / 30.0)
    assert last_frame.cue.code == Cue.HOLD_DONE_LOWER


def test_calibration_loading_overlay_renders_and_lost_focus_alerts_after_delay(tmp_path):
    from tests.test_willy_tour import Harness

    # Calibration loading screen renders cleanly in EN and FR during CALIBRATION status.
    proc = SessionProcessor(ExerciseConfig.from_yaml())
    cam = np.full((480, 640, 3), 70, np.uint8)
    ana = FrameAnalysis(0., metrics={"abduction": 4.}, status="CALIBRATION",
                        calibration_progress=(0.55, 1.1), phase=ExercisePhase.REST)
    img_en = render_dashboard(cam, ana, proc, mode="running", silhouette=True, lang="en")
    img_fr = render_dashboard(cam, ana, proc, mode="running", silhouette=True, lang="fr", full_view=True)
    assert img_en.shape == (840, 1280, 3) and img_fr.shape == (840, 1280, 3)

    # Focus lost > 4.5s triggers E6.16 cleanly when tracking stops mid-session.
    h = Harness(tmp_path / "focus", tour_done=True)
    h.director.screen = "dashboard"
    h.mode = "running"
    lost = FrameAnalysis(0., status="SUIVI PERDU", phase=ExercisePhase.REST)
    h.until("E6.16", seconds=8., analysis=lost)


def test_guided_program_3d_preview_and_two_exercise_flow(monkeypatch, tmp_path):
    from src.exercise_preview import GuidedProgram, render_preview
    from src.user_profile import Profile
    from src.willy import WillyGuide

    # 1. GuidedProgram defaults to 2 exercises (abduction -> flexion) and 5 reps, with optional both_arms.
    prog = GuidedProgram()
    assert prog.exercises == ["abduction", "flexion"]
    assert prog.reps_per_exercise == 5
    assert prog.step_reps(-3) == 2 and prog.step_reps(1) == 3
    assert prog.toggle_both_arms() is True
    assert prog.exercises == ["abduction", "both_arms", "flexion"]
    assert prog.toggle_both_arms() is False
    assert prog.exercises == ["abduction", "flexion"]

    # 2. Preview screen renders smoothly in EN & FR for front, both, and side-on exercises.
    profile = Profile.load(tmp_path / "prev_profile.json")
    cfg = ExerciseConfig.from_yaml()
    guide = WillyGuide()
    for ex_id, between, lang in (("abduction", False, "en"), ("both_arms", True, "fr"), ("flexion", True, "en")):
        p = GuidedProgram(exercises=["abduction", "both_arms", "flexion"], index=["abduction", "both_arms", "flexion"].index(ex_id),
                          reps_per_exercise=5, between_exercises=between)
        img, boxes = render_preview(p, profile, cfg, guide, language=lang, elapsed=2.5)
        assert img.shape == (840, 1280, 3)
        actions = {a for a, _ in boxes}
        assert {"preview_start", "preview_reps:+", "preview_reps:-", "silhouette_sex", "language"} <= actions

    # 3. Full headless App integration: Home -> Program Preview (reps=2) -> Exercise 1 -> auto Exercise 2 Preview!
    seen = {"ex1_done": False, "ex2_preview": False, "ex2_started": False}

    def guided_patient(w):
        app = w.app
        if app.modal == "preview":
            if app.program.index == 0:
                if app.program.reps_per_exercise > 2:
                    w.click_action("preview_reps:-", app.screens["preview"].hit_boxes)
                else:
                    w.click_action("preview_start", app.screens["preview"].hit_boxes)
            elif app.program.index == 1:
                seen["ex2_preview"] = app.program.between_exercises and app.exercise.id == "flexion"
                if not seen["ex2_started"]:
                    seen["ex2_started"] = True
                    w.click_action("preview_start", app.screens["preview"].hit_boxes)
        elif app.director.screen == "home" and app.modal is None and not seen["ex1_done"]:
            w.click_action("program_start", app.director.overlay.hit_boxes)
        elif app.modal is None and seen["ex2_started"] and app.controls.mode == "running":
            seen["ex1_done"] = True
            w.press(27)  # verified transition into Exercise 2 running mode cleanly!

    window = ScriptedWindow(guided_patient)
    app = make_app(monkeypatch, tmp_path, window, language="en", tour_done=True)
    assert app.run() == 0
    assert seen["ex2_preview"] and seen["ex2_started"] and seen["ex1_done"]
    assert app.program.reps_per_exercise == 2
    assert app.exercise.id == "flexion"


def test_long_compact_bubble_stays_docked_above_willy_and_out_of_camera():
    from src.willy_overlay import Overlay

    proc = SessionProcessor(ExerciseConfig.from_yaml())
    cam = np.full((480, 640, 3), 50, np.uint8)  # dark camera background
    ana = FrameAnalysis(0., metrics={"abduction": 62.}, status="SUIVI ACTIF", phase=ExercisePhase.RISING)
    long_line = "Calibrated! Raise your arm sideways into the green target slice, hold steady, then lower down."
    ov = Overlay(bubble=[long_line], compact=True, dim=False)
    img = render_dashboard(cam, ana, proc, mode="running", silhouette=False, lang="en", overlay=ov)
    # Camera interior around old jump spot (870, 550) remains untouched dark camera [50, 50, 50].
    assert img[550, 720].tolist() == [50, 50, 50]
    # Compact bubble sits above Willy inside right sidebar (x=900..1250, y=340..432) -> white [255, 255, 255].
    assert img[390, 1100].tolist() == [255, 255, 255]


def test_progressive_rom_elbow_only_wide_profile_and_session_improvement(tmp_path):
    from src.cues import Cue
    from src.exercise_preview import GuidedProgram, render_preview
    from src.exercises import get_exercise
    from src.geometry import PoseLandmarkIndex as I
    from src.results_screen import render_results
    from src.session_processor import repetition_log
    from src.session_store import SessionLog, previous_best_peak, save_session
    from src.synthetic_pose import side_body
    from src.user_profile import Profile
    from src.willy import WillyGuide
    from tests.test_flexion import WIDTH, HEIGHT
    from tests.test_session_processor import body

    # 1. Post-accident low ROM (30 deg) with WRIST hidden (elbow-only): hold records max -> CORRECT.
    cfg = ExerciseConfig.from_yaml()
    for ex_id, make_pose in (("abduction", lambda a: body(a)), ("flexion", lambda a: side_body(a))):
        proc = SessionProcessor(cfg, "right", exercise=get_exercise(ex_id), progressive_rom=True)
        t = 0.0
        for _ in range(95):
            pts, w = make_pose(6.)
            pts[I.RIGHT_WRIST] = dc_replace(pts[I.RIGHT_WRIST], x=1.25, visibility=0.0)
            proc.process(pts, w, WIDTH, HEIGHT, t)
            t += 1 / 30
        assert proc.calibrator.calibrated_data.is_calibrated
        # Smooth rise from 6 -> 30 deg over 1.2s, hold steady at 30 deg for 0.7s, lower to 6 deg over 1.0s.
        traj = ([6 + 24 * i / 36 for i in range(36)]
                + [30.0] * 21
                + [30 - 24 * i / 30 for i in range(1, 31)])
        evals, cues = [], []
        for ang in traj:
            pts, w = make_pose(ang)
            pts[I.RIGHT_WRIST] = dc_replace(pts[I.RIGHT_WRIST], x=1.25, visibility=0.0)
            fr = proc.process(pts, w, WIDTH, HEIGHT, t)
            cues.append(fr.cue.code)
            if fr.new_evaluation is not None:
                evals.append(fr.new_evaluation)
            t += 1 / 30
        assert Cue.HOLD_DONE_LOWER in cues
        assert len(evals) == 1 and evals[0].status_label == "CORRECT", (ex_id, evals[0].reasons)
        assert 26.0 <= evals[0].metrics.peak_abduction_deg <= 34.0
        assert repetition_log(evals[0])["coude_min_deg"] is None

    # 2. Wider / heavier resting arm posture (28 deg rest) calibrates cleanly and counts a lift.
    proc_wide = SessionProcessor(cfg, "right", progressive_rom=True)
    t = 0.0
    for _ in range(95):
        pts, w = body(28.0)
        proc_wide.process(pts, w, WIDTH, HEIGHT, t)
        t += 1 / 30
    assert proc_wide.calibrator.calibrated_data.is_calibrated
    assert proc_wide.config.abduction.rest_threshold_deg >= 32.0
    wide_evals = []
    for ang in ([28 + 25 * i / 36 for i in range(36)] + [53.0] * 20 + [53 - 25 * i / 30 for i in range(1, 31)]):
        fr = proc_wide.process(*body(ang), WIDTH, HEIGHT, t)
        if fr.new_evaluation is not None:
            wide_evals.append(fr.new_evaluation)
        t += 1 / 30
    assert len(wide_evals) == 1 and wide_evals[0].status_label == "CORRECT"

    # 3. Session store remembers best per exercise -> displayed in Preview, Dashboard, and Results.
    sdir = tmp_path / "sessions"
    log1 = SessionLog.start("abduction", "right")
    log1.plan["progressive_rom"] = True
    log1.add_rep(evals[0], 3.0)
    save_session(log1.record(), directory=sdir)
    best, latest = previous_best_peak("abduction", "right", directory=sdir)
    assert best == pytest.approx(30.0, abs=3.0) and latest == best
    prof = Profile.load(tmp_path / "prog_profile.json")
    for lang in ("fr", "en"):
        p_img, _ = render_preview(GuidedProgram(), prof, cfg, WillyGuide(), language=lang, previous_best=best)
        assert p_img.shape == (840, 1280, 3)
        proc.previous_best_deg = best
        d_img = render_dashboard(np.full((480, 640, 3), 60, np.uint8),
                                 FrameAnalysis(0., metrics={"abduction": 35.}, status="SUIVI ACTIF", phase=ExercisePhase.HOLD),
                                 proc, mode="running", silhouette=True, lang=lang)
        assert d_img.shape == (840, 1280, 3)
        r_img, _ = render_results(log1.record(), language=lang, previous_best=22.0)
        assert r_img.shape == (840, 1280, 3)

    # 4. CLI --exercise shortcut jumps straight to Exercise 2 (flexion).
    import app_live_cv as cli
    parser, parsed = cli.parse_args(["--exercise", "2", "--skip-home"])
    assert cli.resolve_exercise_arg(parsed.exercise, parser) == "flexion"
    assert cli.resolve_exercise_arg("flexion") == "flexion"
