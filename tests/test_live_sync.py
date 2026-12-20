"""Camera tests with a phone (DroidCam): a raised arm must not look like a turn, a short loss of
sight after the held peak keeps the movement, and Willy speaks in step with the movement."""
from dataclasses import replace

import numpy as np

from src.cues import Cue
from src.geometry import Point3D
from src.session_processor import FrameAnalysis
from src.state_machine import ExercisePhase
from src.rules_engine import cue_feedback
from tests.test_face_check import calibrated
from tests.test_flexion import HEIGHT, WIDTH
from tests.test_live_calm import _controller
from tests.test_new_pipeline import _calibrate
from tests.test_session_processor import body as rest_body
from src.synthetic_pose import body


def _deep_shoulder(world, gap=.2):
    """MediaPipe's depth guess when an arm goes up: one shoulder far nearer than the other."""
    world = list(world)
    p = world[11]
    world[11] = Point3D(p.x, p.y, p.z - gap, p.visibility)
    return world


def test_a_depth_jump_alone_does_not_stop_the_measure_when_the_picture_shows_the_body_facing():
    processor = calibrated()
    pts, world = body(60)
    frame = processor.process(pts, _deep_shoulder(world), 640, 480, 2.)
    assert processor.checks["depth"] > processor.config.filtering.max_turn_depth_ratio
    assert frame.cue.code != Cue.FACE_CAMERA and frame.metrics["abduction"] is not None


def test_a_real_turn_is_still_caught():
    processor = calibrated()
    pts, world = body(45, yaw=30)
    assert processor.process(pts, world, 640, 480, 2.).cue.code == Cue.FACE_CAMERA


def test_moving_a_little_closer_keeps_measuring():
    processor = calibrated()
    pts, world = body(45)
    cx, cy = .5, .5
    closer = [replace(p, x=cx + (p.x - cx) * 1.5, y=cy + (p.y - cy) * 1.5) for p in pts]
    frame = processor.process(closer, world, 640, 480, 2.)
    assert frame.metrics["abduction"] is not None


def _ctrl_frame(ctrl, angle, t, *, seen=True):
    frame = np.full((HEIGHT, WIDTH, 3), 60, np.uint8)
    pts, w = rest_body(angle)
    ctrl.process_frame(frame, pts if seen else None, w if seen else None, t)


def test_losing_sight_after_the_held_peak_still_counts_the_movement(tmp_path):
    ctrl = _controller(tmp_path)
    try:
        t = _calibrate(ctrl, rest_body, 0.)
        for i in range(36):
            _ctrl_frame(ctrl, 8 + 62 * i / 36, t); t += 1 / 30
        for _ in range(30):                     # 1 s held at the top: recorded
            _ctrl_frame(ctrl, 70, t); t += 1 / 30
        assert ctrl.processor.state_machine.hold_duration_sec >= .5
        for _ in range(45):                     # 1.5 s out of sight on the way down
            _ctrl_frame(ctrl, 0, t, seen=False); t += 1 / 30
        for _ in range(20):                     # back in view, arm at rest
            _ctrl_frame(ctrl, 8, t); t += 1 / 30
        assert ctrl.log is not None and len(ctrl.log.reps) == 1
    finally:
        ctrl.close()


def test_without_a_held_peak_a_long_loss_still_drops_the_attempt(tmp_path):
    ctrl = _controller(tmp_path)
    try:
        t = _calibrate(ctrl, rest_body, 0.)
        for i in range(36):
            _ctrl_frame(ctrl, 8 + 62 * i / 36, t); t += 1 / 30
        for _ in range(45):
            _ctrl_frame(ctrl, 0, t, seen=False); t += 1 / 30
        for _ in range(20):
            _ctrl_frame(ctrl, 8, t); t += 1 / 30
        assert ctrl.log is None or len(ctrl.log.reps) == 0
    finally:
        ctrl.close()


class _Voice:
    def __init__(self):
        self.said = []

    def say(self, text, language=None, interrupt=True, ttl=20.):
        self.said.append((text, interrupt, ttl))

    def __getattr__(self, name):
        return lambda *a, **k: None


def _ana(phase, code=Cue.READY_RAISE, status="SUIVI ACTIF"):
    return FrameAnalysis(0., metrics={}, status=status, cue=cue_feedback(code), phase=phase)


def _coach(ctrl, phase, t, code=Cue.READY_RAISE, status="SUIVI ACTIF"):
    """One frame: the rep counter is in `phase` (what Willy follows), the frame says the same
    unless the camera lost the patient."""
    ctrl.processor.state_machine.current_phase = phase
    frame_phase = ExercisePhase.REST if status != "SUIVI ACTIF" else phase
    ctrl._coach(_ana(frame_phase, code, status), False, t)


def _quiet_controller(tmp_path):
    ctrl = _controller(tmp_path)
    voice = _Voice()
    ctrl.audio, ctrl.muted, ctrl._cal_announced = voice, False, True
    ctrl._instr.update("phase:ready", ("phase", "", "", Cue.READY_RAISE), 0., settle=0.)
    return ctrl, voice


def _one_movement(ctrl, t):
    _coach(ctrl, ExercisePhase.REST, t)
    _coach(ctrl, ExercisePhase.RISING, t + .1)
    _coach(ctrl, ExercisePhase.RISING, t + .2)
    _coach(ctrl, ExercisePhase.HOLD, t + 1., Cue.HOLD_DONE_LOWER)
    _coach(ctrl, ExercisePhase.HOLD, t + 1.1, Cue.HOLD_DONE_LOWER)
    _coach(ctrl, ExercisePhase.LOWERING, t + 2.)


def test_willy_says_up_then_got_it_in_step_and_cuts_himself_off(tmp_path):
    ctrl, voice = _quiet_controller(tmp_path)
    try:
        for movement in range(2):               # also the second time, counted or not
            voice.said.clear()
            _one_movement(ctrl, 10. * movement)
            texts = [s[0] for s in voice.said]
            assert len(texts) == 2, texts
            assert "pause" in texts[0].lower()          # rising: "up slowly, pause at your top"
            assert "lower" in texts[1].lower()          # held: "got it, now lower"
            assert all(interrupt and ttl <= 3 for _, interrupt, ttl in voice.said)
    finally:
        ctrl.close()


def test_a_flickering_detection_does_not_make_willy_repeat_got_it(tmp_path):
    ctrl, voice = _quiet_controller(tmp_path)
    try:
        _coach(ctrl, ExercisePhase.REST, 0.)
        _coach(ctrl, ExercisePhase.RISING, .1)
        t = 1.
        for _ in range(6):                      # held, but the camera keeps losing the patient
            _coach(ctrl, ExercisePhase.HOLD, t, Cue.HOLD_DONE_LOWER)
            _coach(ctrl, ExercisePhase.HOLD, t + .1, Cue.NO_SKELETON, status="SUIVI PERDU")
            _coach(ctrl, ExercisePhase.HOLD, t + .3, Cue.HOLD_DONE_LOWER)
            t += .5
        texts = [s[0] for s in voice.said]
        assert sum("lower" in x.lower() for x in texts) == 1, texts
        assert sum("pause" in x.lower() for x in texts) == 1, texts
    finally:
        ctrl.close()


def test_the_same_live_line_waits_its_turn(tmp_path):
    ctrl, voice = _quiet_controller(tmp_path)
    try:
        _one_movement(ctrl, 0.)
        _one_movement(ctrl, 3.)                 # a second, quick movement 3 s later: no repeat yet
        assert len(voice.said) == 2
        _one_movement(ctrl, 12.)                # later on: Willy coaches it again
        assert len(voice.said) == 4
    finally:
        ctrl.close()


class _FakeDetector:
    def __init__(self, model_variant="full", num_poses=2):
        self.model_path = f"models/pose_landmarker_{model_variant}.task"
        self.closed = False

    def close(self):
        self.closed = True


def test_the_side_on_exercise_uses_the_side_model_and_switches_back(tmp_path, monkeypatch):
    monkeypatch.setattr("src.app_backend.PoseDetector", _FakeDetector)
    monkeypatch.setattr("src.app_backend.installed_pose_model", lambda preferred: preferred)
    ctrl = _controller(tmp_path)
    try:
        ctrl.use_hardware = True
        ctrl.detector = _FakeDetector("full")

        class Worker:
            detector = ctrl.detector
        ctrl.worker = Worker()
        ctrl._use_pose_model(side_view=True)
        assert "heavy" in ctrl.detector.model_path and ctrl.worker.detector is ctrl.detector
        heavy = ctrl.detector
        ctrl._use_pose_model(side_view=False)
        assert "full" in ctrl.detector.model_path
        ctrl._use_pose_model(side_view=True)
        assert ctrl.detector is heavy                  # loaded once, reused
    finally:
        ctrl.worker = None
        ctrl.use_hardware = False
        ctrl.close()


def test_quick_uncounted_attempts_get_one_tip_not_a_stream(tmp_path):
    from types import SimpleNamespace
    ctrl, voice = _quiet_controller(tmp_path)
    try:
        ev = SimpleNamespace(metrics=SimpleNamespace(peak_abduction_deg=70., hold_duration_sec=0.,
                                                     missing_metrics=()))
        clock = [100.]
        import src.app_backend as backend
        real = backend.time.monotonic
        backend.time.monotonic = lambda: clock[0]
        try:
            for i in range(5):                      # five up-and-down attempts in four seconds
                ana = FrameAnalysis(0., metrics={"abduction": 10.}, status="SUIVI ACTIF",
                                    cue=cue_feedback(Cue.READY_RAISE), phase=ExercisePhase.REST)
                ana.new_evaluation = ev
                ctrl.processor.process = lambda *a, _ana=ana, **k: _ana
                ctrl.process_frame(np.zeros((HEIGHT, WIDTH, 3), np.uint8), None, None, i * .8)
                clock[0] += .8
        finally:
            backend.time.monotonic = real
        texts = [s[0] for s in voice.said]
        assert 1 <= len(texts) <= 2 and len(set(texts)) == len(texts), texts   # no line said twice
    finally:
        ctrl.close()
