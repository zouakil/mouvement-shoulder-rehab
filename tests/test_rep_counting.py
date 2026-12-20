"""What makes a repetition count: lift, hold at the top, lower. Height is free, the record a bonus."""
import numpy as np

from src.app_backend import RehabController
from src.state_machine import ExercisePhase, RepetitionStateMachine
from tests.test_flexion import HEIGHT, WIDTH
from tests.test_live_calm import _controller
from tests.test_new_pipeline import _calibrate, _feed_rep
from tests.test_session_processor import body


def _run(sm, angles, t0=0., fps=30):
    rep, t = None, t0
    for a in angles:
        rep = sm.update(a, t) or rep
        t += 1 / fps
    return rep


def _progressive():
    return RepetitionStateMachine(progressive_rom=True, min_hold_time_sec=.5)


def test_a_pause_on_the_way_up_is_not_the_hold_and_the_climb_stays_timed():
    sm = _progressive()
    up1 = [10 + 30 * i / 30 for i in range(30)]          # 1 s up to 40
    pause = [40.] * 24                                    # 0.8 s still at 40: looks like a hold
    up2 = [40 + 40 * i / 45 for i in range(1, 46)]        # 1.5 s on up to 80
    top = [80.] * 24                                      # the real hold
    down = [80 - 72 * i / 45 for i in range(1, 46)]
    seen = []
    for a in up1 + pause + up2:
        sm.update(a, len(seen) / 30)
        seen.append(sm.current_phase)
    assert ExercisePhase.HOLD in seen                     # the pause did look like a hold...
    assert seen[-1] == ExercisePhase.RISING                # ...until the arm went on up
    rep = _run(sm, top + down, t0=len(seen) / 30)
    assert rep is not None and rep.peak_abduction_deg >= 79
    assert rep.concentric_duration_sec > 1.2              # the climb after the pause is rise, not hold
    assert rep.hold_duration_sec >= .5


def test_going_up_and_straight_down_has_no_hold():
    sm = _progressive()
    rep = _run(sm, [10 + 50 * i / 30 for i in range(30)] + [60 - 52 * i / 30 for i in range(1, 31)])
    assert rep is not None and rep.hold_duration_sec < .5


def _flick(ctrl, peak, t0):
    frame = np.full((HEIGHT, WIDTH, 3), 60, np.uint8)
    t = t0
    for a in [8 + (peak - 8) * i / 30 for i in range(30)] + [peak - (peak - 8) * i / 30 for i in range(1, 31)]:
        pts, w = body(a)
        ctrl.process_frame(frame, pts, w, t)
        t += 1 / 30
    for _ in range(15):
        pts, w = body(8.)
        ctrl.process_frame(frame, pts, w, t)
        t += 1 / 30
    return t


def test_only_lift_hold_lower_counts_and_reps_are_numbered_without_gaps(tmp_path):
    ctrl = _controller(tmp_path)
    try:
        t = _calibrate(ctrl, lambda a: body(a), 0.)
        t = _flick(ctrl, 60., t)                             # up and straight down
        assert len(ctrl.log.reps) == 0
        snap = ctrl.state_snapshot()["live"]
        assert snap["not_counted_flash"] and snap["reps_done"] == 0
        assert "Pause a moment at the top" in ctrl._willy_said[0]
        t = _flick(ctrl, 60., t)
        assert "stay still for one second" in ctrl._willy_said[0]  # a clearer how-to the second time
        _feed_rep(ctrl, lambda a: body(a), 60., t)
        assert len(ctrl.log.reps) == 1 and ctrl.log.reps[0]["n"] == 1  # numbered 1, not 3
        assert ctrl._uncounted_streak == 0
    finally:
        ctrl.close()


def test_a_low_rep_with_a_hold_counts_without_beating_the_record(tmp_path):
    ctrl = _controller(tmp_path)
    try:
        t = _calibrate(ctrl, lambda a: body(a), 0.)
        ctrl.processor.previous_best_deg = 70.               # last time: 70 deg
        _feed_rep(ctrl, lambda a: body(a), 45., t)          # today 45 with a hold: still a rep
        assert len(ctrl.log.reps) == 1 and ctrl.log.reps[0]["n"] == 1
        assert ctrl._uncounted_streak == 0
    finally:
        ctrl.close()


def test_rep_counts_needs_the_hold():
    class M:
        hold_duration_sec = .2
        peak_abduction_deg = 40.

    class E:
        metrics = M()

    class P:
        resting_angle = 10.

        class config:
            class timing:
                min_hold_time_sec = .5
    assert not RehabController.rep_counts(E(), P())
    M.hold_duration_sec = .5
    assert RehabController.rep_counts(E(), P())


def test_a_movement_needs_15_degrees_above_the_patients_own_rest():
    class M:
        hold_duration_sec = 1.
        peak_abduction_deg = 40.

    class E:
        metrics = M()

    class P:
        resting_angle = 28.          # a wider body: the relaxed arm rests 28 deg out

        class config:
            class timing:
                min_hold_time_sec = .5
    assert not RehabController.rep_counts(E(), P())   # 12 deg above rest: a shift in the chair
    M.peak_abduction_deg = 45.
    assert RehabController.rep_counts(E(), P())


def test_an_arm_that_settles_higher_than_at_calibration_still_ends_the_rep():
    sm = _progressive()
    sm.resting_deg, sm.rest_threshold_deg, sm.rising_start_deg = 10., 16., 21.
    up = [10 + 50 * i / 45 for i in range(45)]
    top = [60.] * 24
    down = [60 - 36 * i / 45 for i in range(1, 46)]   # back down to 24 only: above the rest threshold
    settle = [24.] * 30                                # and stays there, relaxed
    rep = _run(sm, up + top + down + settle)
    assert rep is not None and rep.hold_duration_sec >= .5
    assert sm.settled_rest is not None and abs(sm.settled_rest - 24.) < .5


def test_the_processor_follows_where_the_arm_really_rests(tmp_path):
    ctrl = _controller(tmp_path)
    try:
        t = _calibrate(ctrl, lambda a: body(a), 0.)
        proc = ctrl.processor
        calibrated = proc.resting_angle
        frame = np.full((HEIGHT, WIDTH, 3), 60, np.uint8)
        traj = ([8 + 52 * i / 45 for i in range(45)] + [60.] * 24
                + [60 - (60 - (calibrated + 14)) * i / 45 for i in range(1, 46)] + [calibrated + 14] * 60)
        for a in traj:
            pts, w = body(a)
            ctrl.process_frame(frame, pts, w, t)
            t += 1 / 30
        assert len(ctrl.log.reps) == 1                  # the rep ended without going lower
        assert proc.resting_angle > calibrated + 8       # and the new rest was learned
        assert proc.state_machine.rest_threshold_deg > calibrated + 14
    finally:
        ctrl.close()
