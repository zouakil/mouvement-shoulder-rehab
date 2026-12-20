"""The live studio stays calm: no flashing instructions, no restarting calibration, steady tracking."""
from dataclasses import replace as dc_replace
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np

from src.app_backend import FIXED_REPS, RehabController
from src.calibration import CalibrationManager
from src.cues import Cue
from src.geometry import PoseLandmarkIndex as I
from src.live_stabilizer import Latch, MonotonicProgress, Settled
from src.rules_engine import FeedbackLevel, cue_feedback
from src.session_processor import FrameAnalysis
from src.state_machine import ExercisePhase
from src.willy_lines import shared_script
from tests.test_flexion import HEIGHT, WIDTH, with_point
from tests.test_new_pipeline import _calibrate, _feed_rep, _quick_config
from tests.test_session_processor import body


# ------------------------------------------------------------------ the stabilizer itself
def test_a_flicker_shorter_than_the_settle_time_is_never_shown():
    s = Settled(settle=.5, hold=1.)
    assert s.update("ready", "Ready", 0.) == "Ready"
    t = 2.
    for i in range(40):  # 1 frame of warning every other frame, for 1.3 s
        key = "warn" if i % 2 else "ready"
        assert s.update(key, key.title(), t) == "Ready"
        t += 1 / 30


def test_a_lasting_change_is_shown_after_settling_and_urgent_ones_at_once():
    s = Settled(settle=.5, hold=1.)
    s.update("ready", "Ready", 0.)
    assert s.update("rising", "Lift", 2.) == "Ready"
    assert s.update("rising", "Lift", 2.4) == "Ready"
    assert s.update("rising", "Lift", 2.55) == "Lift"
    # Within the hold time, a normal change waits; an urgent one does not.
    assert s.update("lowering", "Lower", 2.6) == "Lift"
    assert s.update("recorded", "Recorded!", 2.7, urgent=True) == "Recorded!"


def test_same_key_refreshes_its_wording_without_a_change():
    s = Settled(settle=.5, hold=1.)
    s.update("ready", "Ready", 0.)
    assert s.update("ready", "Prêt", .1) == "Prêt" and s.shown_at == 0.


def test_progress_ignores_a_dip_but_follows_a_real_restart():
    p = MonotonicProgress(drop_after=.6)
    assert p.update(.5, 0.) == .5
    assert p.update(0., .1) == .5      # one bad frame
    assert p.update(.55, .2) == .55
    p.update(0., 1.)
    assert p.update(.02, 1.7) == .02   # restarted for real


def test_latch_stays_on_for_its_hold():
    latch = Latch(2.)
    latch.fire(10.)
    assert latch.on(11.9) and not latch.on(12.1)


# ------------------------------------------------------------------ calibration grace
def _rest_points():
    pts, _ = body(4.)
    return pts


def test_one_bad_frame_does_not_restart_calibration():
    cal = CalibrationManager(duration_sec=1., min_visibility=.45, rest_threshold_deg=45.)
    cal.start("right", 0.)
    t = 0.
    for i in range(36):
        t = i / 30
        pts = _rest_points()
        if i == 15:
            pts = None  # a single dropped detection mid-calibration
        cal.update(pts, "right", t)
    assert cal.calibrated_data.is_calibrated


def test_a_lasting_problem_still_restarts_calibration():
    cal = CalibrationManager(duration_sec=1., min_visibility=.45, rest_threshold_deg=45.)
    cal.start("right", 0.)
    for i in range(10):
        cal.update(_rest_points(), "right", i / 30)
    for i in range(10, 50):  # 1.3 s without the patient (past the 1 s grace)
        cal.update(None, "right", i / 30)
    assert cal.get_progress()[0] < .2 and cal.status_code == Cue.CAL_SHOW_SHOULDERS


# ------------------------------------------------------------------ the controller
def _controller(tmp_path, audio=None):
    ctrl = RehabController(_quick_config(), use_hardware=False, base_dir=tmp_path, audio=audio)
    ctrl.login_with_code("123456")
    ctrl.submit_pain_before(1, seated=True)
    ctrl.start_current_exercise()
    return ctrl


def test_a_flickering_posture_warning_never_reaches_the_screen(tmp_path, monkeypatch):
    ctrl = _controller(tmp_path)
    try:
        clock = [100.]
        monkeypatch.setattr("src.app_backend.time.monotonic", lambda: clock[0])
        ready = FrameAnalysis(0., metrics={}, status="SUIVI ACTIF", cue=cue_feedback(Cue.READY_RAISE))
        warn = FrameAnalysis(0., metrics={}, status="SUIVI ACTIF",
                             cue=cue_feedback(Cue.KEEP_SHOULDER_LOW, FeedbackLevel.WARNING))
        ready_title = ctrl._instruction(ready, False)[2]
        for i in range(60):  # a warning on one frame in three, for 2 s
            ana = warn if i % 3 == 2 else ready
            key, kind, title, sub = ctrl._instruction(ana, False)
            ctrl._instr.update(key, (kind, title, sub, ana.cue.code), clock[0], settle=.9)
            assert ctrl.state_snapshot()["live"]["title"] == ready_title
            clock[0] += 1 / 30
    finally:
        ctrl.close()


def test_full_reps_through_the_controller_keep_one_title_per_phase(tmp_path):
    ctrl = _controller(tmp_path)
    try:
        t = _calibrate(ctrl, lambda a: body(a), 0.)
        _feed_rep(ctrl, lambda a: body(a), 40., t)
        assert len(ctrl.log.reps) == 1
        snap = ctrl.state_snapshot()["live"]
        assert snap["title"] and snap["kind"] in ("phase", "urgent")
        assert snap["status_label"] and "SUIVI" not in snap["status_label"]
    finally:
        ctrl.close()


def test_willy_says_the_last_movement_and_is_not_cut_off(tmp_path):
    audio = Mock()
    audio.speaking = False
    audio.mouth.return_value = False
    ctrl = _controller(tmp_path, audio=audio)
    try:
        t = _calibrate(ctrl, lambda a: body(a), 0.)
        for _ in range(FIXED_REPS):
            t = _feed_rep(ctrl, lambda a: body(a), 40., t)
        assert ctrl.stage == "preview"
        calls = [c for c in audio.mock_calls if c[0] in ("say", "silence")]
        preview_line = shared_script().text("R1.02", "en", choice=0)
        last = len(calls) - 1
        assert calls[last][0] == "say" and calls[last].args[0] == preview_line
        assert calls[last].kwargs["interrupt"] is False      # queued after Willy's last words...
        assert calls[last - 1][0] == "say"                   # ...which are about the final movement,
        assert "silence" not in [c[0] for c in calls[last - 1:]]  # and nothing cut them off.
    finally:
        ctrl.close()


def test_flexion_uses_willys_side_on_wording(tmp_path):
    ctrl = _controller(tmp_path)
    try:
        ctrl.finish_exercise_early()
        ctrl.start_current_exercise()
        assert shared_script().variant == "forward"
    finally:
        shared_script().variant = None
        ctrl.close()


def test_the_patient_is_followed_when_a_second_person_appears(tmp_path):
    ctrl = RehabController(_quick_config(), use_hardware=False, base_dir=tmp_path)
    try:
        patient = body(10.)[0]
        stranger = [dc_replace(p, x=p.x * .3 + .65, y=p.y * .5) for p in patient]
        assert ctrl._choose_person([(patient, None)]) == 0
        assert ctrl._choose_person([(stranger, None), (patient, None)]) == 1
        assert ctrl._choose_person([(patient, None), (stranger, None)]) == 0
    finally:
        ctrl.close()


def test_history_is_read_once_not_every_snapshot(tmp_path, monkeypatch):
    ctrl = RehabController(_quick_config(), use_hardware=False, base_dir=tmp_path)
    try:
        ctrl.login_with_code("123456")
        calls = []
        import src.app_backend as backend
        real = backend.patient_store.patient_history
        monkeypatch.setattr(backend.patient_store, "patient_history", lambda *a, **k: calls.append(1) or real(*a, **k))
        for _ in range(10):
            ctrl.state_snapshot()
        assert len(calls) <= 1
    finally:
        ctrl.close()


def test_willy_png_only_changes_on_real_pose_changes(tmp_path, monkeypatch):
    ctrl = RehabController(_quick_config(), use_hardware=False, base_dir=tmp_path)
    try:
        clock = [50.]
        monkeypatch.setattr("src.app_backend.time.monotonic", lambda: clock[0])
        ctrl.render_willy_png()
        keys = set()
        clock[0] += 5.  # past the greeting wave
        for _ in range(30):  # one second of idle breathing
            keys.add(ctrl.render_willy_png()[0])
            clock[0] += 1 / 30
        assert len(keys) <= 6  # blinks and a few sway steps, not a new image every frame
    finally:
        ctrl.close()


def test_willy_searches_for_the_patient_when_tracking_is_lost():
    from src.willy import WillyGuide
    willy = WillyGuide()
    proc = SimpleNamespace(side_view=False, arm="right", last_evaluation=None,
                           config=SimpleNamespace(timing=SimpleNamespace(min_hold_time_sec=.5)))
    lost = SimpleNamespace(status="SUIVI PERDU", metrics={}, phase=ExercisePhase.REST, cue=None, hold_seconds=0.)
    pose = willy.update(lost, "running", proc, now=1.)
    assert pose.look == willy.glance_side


def test_side_view_snapshot_is_localized(tmp_path):
    ctrl = _controller(tmp_path)
    try:
        frame = np.full((HEIGHT, WIDTH, 3), 60, np.uint8)
        pts, w = with_point(body(0.), I.RIGHT_SHOULDER, visibility=.1)
        ctrl.process_frame(frame, pts, w, .1)
        live = ctrl.state_snapshot()["live"]
        assert live["title"] and live["status_label"] in ("Calibrating…", "Looking for you…")
    finally:
        ctrl.close()
