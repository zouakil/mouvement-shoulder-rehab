"""End-to-end tests for the redesigned auth, 2-exercise x 2-rep protocol, and web API."""
from dataclasses import replace as dc_replace
import json
import urllib.error
import urllib.request

import numpy as np
import pytest

from src import patient_store
from src.app_backend import EXERCISES_ORDER, FIXED_REPS, RehabController
from src.config import ExerciseConfig
from src.geometry import PoseLandmarkIndex as I
from src.synthetic_pose import side_body
from src.web_server import start_server
from tests.test_flexion import HEIGHT, WIDTH, with_point
from tests.test_session_processor import body


def _quick_config() -> ExerciseConfig:
    cfg = ExerciseConfig.from_yaml()
    return dc_replace(cfg, calibration=dc_replace(cfg.calibration, duration_sec=0.8))


def _feed_rep(ctrl: RehabController, make_pose, peak: float, t0: float, *, hide_wrist: bool = True, hide_hips: bool = False) -> float:
    frame = np.full((HEIGHT, WIDTH, 3), 60, np.uint8)
    t = t0
    traj = (
        [8 + (peak - 8) * i / 36 for i in range(36)]
        + [peak] * 21
        + [peak - (peak - 8) * i / 30 for i in range(1, 31)]
    )
    for ang in traj:
        pose = make_pose(ang)
        if hide_hips:
            pose = with_point(with_point(pose, I.RIGHT_HIP, visibility=0.1), I.LEFT_HIP, visibility=0.1)
        pts, w = pose
        if hide_wrist:
            pts[I.RIGHT_WRIST] = dc_replace(pts[I.RIGHT_WRIST], x=1.25, visibility=0.0)
        ctrl.process_frame(frame, pts, w, t)
        t += 1 / 30
    return t


def _calibrate(ctrl: RehabController, make_pose, t0: float, *, hide_hips: bool = False) -> float:
    frame = np.full((HEIGHT, WIDTH, 3), 60, np.uint8)
    t = t0
    for _ in range(30):
        pose = make_pose(6.0)
        if hide_hips:
            pose = with_point(with_point(pose, I.RIGHT_HIP, visibility=0.1), I.LEFT_HIP, visibility=0.1)
        ctrl.process_frame(frame, pose[0], pose[1], t)
        t += 1 / 30
    assert ctrl.processor.calibrator.calibrated_data.is_calibrated
    return t


def test_seeded_accounts_and_new_patient_registration(tmp_path):
    patient_store.ensure_seed_patients(tmp_path)
    p1 = patient_store.authenticate_patient("123456", tmp_path)
    p2 = patient_store.authenticate_patient("456123", tmp_path)
    assert p1 is not None and p1.sex == "male" and p1.arm == "right"
    assert p2 is not None and p2.sex == "female" and p2.arm == "left"
    assert patient_store.authenticate_patient("999999", tmp_path) is None

    h1 = patient_store.patient_history("123456", tmp_path)
    h2 = patient_store.patient_history("456123", tmp_path)
    assert h1["abduction_best"] == pytest.approx(31.0)
    assert h1["flexion_best"] == pytest.approx(35.0)
    assert h2["abduction_best"] == pytest.approx(44.0)

    new_acc = patient_store.register_patient(
        name="Nora Test", age=41, sex="female", arm="right", seated=True, reason="Shoulder tear", base_dir=tmp_path
    )
    assert len(new_acc.code) == 6 and new_acc.code.isdigit()
    loaded = patient_store.authenticate_patient(new_acc.code, tmp_path)
    assert loaded is not None and loaded.name == "Nora Test"
    assert patient_store.patient_history(new_acc.code, tmp_path)["sessions"] == []


def test_full_2x2_assessment_pipeline_and_improvement(tmp_path, monkeypatch):
    monkeypatch.setenv("MOUVEMENT_EXPORT_DIR", str(tmp_path / "exports"))
    ctrl = RehabController(_quick_config(), use_hardware=False, base_dir=tmp_path)
    try:
        # 1. Login with test code 123456 -> pain prompt (high pain triggers gentle stop prompt).
        snap = ctrl.login_with_code("123456")
        assert snap["stage"] == "pain" and snap["patient"]["code"] == "123456"
        snap = ctrl.submit_pain_before(8)
        assert snap["high_pain_prompt"] is True and snap["stage"] == "pain"
        snap = ctrl.submit_pain_before(8, force_continue=True)
        assert snap["stage"] == "preview" and snap["exercise"]["id"] == EXERCISES_ORDER[0]
        assert snap["exercise"]["previous_best"] == pytest.approx(31.0)

        # 2. Exercise 1 (Abduction): 2 reps at 36 deg (beating seeded 31 deg) -> auto-advances to Ex 2 preview!
        snap = ctrl.start_current_exercise()
        assert snap["stage"] == "exercise" and snap["exercise"]["target_reps"] == FIXED_REPS
        t = _calibrate(ctrl, lambda a: body(a), 0.0)
        t = _feed_rep(ctrl, lambda a: body(a), 36.0, t, hide_wrist=True)
        assert ctrl.stage == "exercise" and len(ctrl.log.reps) == 1
        t = _feed_rep(ctrl, lambda a: body(a), 37.0, t, hide_wrist=True)
        snap = ctrl.state_snapshot()
        assert snap["stage"] == "preview" and snap["exercise"]["id"] == "flexion"
        assert snap["exercise"]["previous_best"] == pytest.approx(35.0)

        # 3. Exercise 2 (Flexion side-on, seated without hips): 2 reps at 40 deg (beating 35 deg) -> pain_after!
        ctrl.start_current_exercise()
        t = _calibrate(ctrl, lambda a: side_body(a), t, hide_hips=True)
        t = _feed_rep(ctrl, lambda a: side_body(a), 40.0, t, hide_wrist=True, hide_hips=True)
        assert ctrl.stage == "exercise" and len(ctrl.log.reps) == 1
        _feed_rep(ctrl, lambda a: side_body(a), 41.0, t, hide_wrist=True, hide_hips=True)
        assert ctrl.stage == "pain_after"

        # 4. Final pain check -> Combined Summary with improvement deltas + PDF export!
        snap = ctrl.submit_pain_after(3)
        assert snap["stage"] == "summary" and len(snap["summary"]) == 2
        assert snap["summary"][0]["delta"] >= 5.0
        assert snap["summary"][1]["delta"] >= 5.0
        exported = ctrl.export_pdf()
        assert "folder" in exported and len(list(tmp_path.glob("exports/**/bilan.pdf"))) == 1
    finally:
        ctrl.close()


def test_web_server_routes_and_auth_endpoints(tmp_path):
    ctrl = RehabController(_quick_config(), use_hardware=False, base_dir=tmp_path)
    server, url = start_server(ctrl)
    try:
        html = urllib.request.urlopen(f"{url}/", timeout=5).read().decode("utf-8")
        assert "Shoulder Rehab Studio" in html and "/static/app.js" in html and "data-willy-img" in html
        willy_png = urllib.request.urlopen(f"{url}/api/willy.png", timeout=5).read()
        assert willy_png.startswith(b"\x89PNG")
        wkey, wb64 = ctrl.render_willy_b64()
        assert wkey is not None and len(wb64) > 100
        accts = json.loads(urllib.request.urlopen(f"{url}/api/accounts", timeout=5).read())["accounts"]
        codes = {a["code"] for a in accts}
        assert {"123456", "456123"} <= codes

        req = urllib.request.Request(
            f"{url}/api/auth/login",
            data=json.dumps({"code": "000000"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req, timeout=5)
        assert exc.value.code == 400

        ok_req = urllib.request.Request(
            f"{url}/api/auth/login",
            data=json.dumps({"code": "456123"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        res = json.loads(urllib.request.urlopen(ok_req, timeout=5).read())
        assert res["stage"] == "pain" and res["patient"]["code"] == "456123"
    finally:
        server.should_exit = True
        ctrl.close()


def test_posture_switch_rest_summary_partial_hurt_redo_and_hip_stability(tmp_path):
    ctrl = RehabController(_quick_config(), use_hardware=False, base_dir=tmp_path)
    try:
        # 1. French UI preserves FR language across new signup.
        ctrl.set_language("fr")
        reg = ctrl.signup_patient({
            "name": "Camille Test", "age": 30, "sex": "female", "arm": "left", "seated": True, "language": "fr",
        })
        assert reg["language"] == "fr" and reg["patient"]["language"] == "fr"
        ctrl.logout()

        # 2. Existing user switches posture at pain check + stops for rest -> rest view with Willy.
        ctrl.login_with_code("123456")
        snap = ctrl.submit_pain_before(9, seated=False)
        assert snap["high_pain_prompt"] is True and snap["patient"]["seated"] is False
        reloaded = patient_store.authenticate_patient("123456", tmp_path)
        assert reloaded.seated is False
        rest_snap = ctrl.stop_for_pain(9, seated=True)
        assert rest_snap["stage"] == "rest" and rest_snap["willy_bubble"]["title"]

        # 3. Skipping both exercises (0 reps) skips pain_after directly to summary.
        ctrl.restart_assessment()
        ctrl.submit_pain_before(1, seated=True)
        ctrl.start_current_exercise()
        ctrl.finish_exercise_early()
        assert ctrl.stage == "preview" and ctrl.ex_index == 1
        ctrl.start_current_exercise()
        snap = ctrl.finish_exercise_early()
        assert snap["stage"] == "summary"

        # 4. Partial rep on Feel Pain is preserved, and Redo Ex 1 works.
        ctrl.restart_assessment()
        ctrl.submit_pain_before(2, seated=True)
        ctrl.start_current_exercise()
        t = _calibrate(ctrl, lambda a: body(a), 0.0)
        t = _feed_rep(ctrl, lambda a: body(a), 33.0, t, hide_wrist=True)
        snap = ctrl.report_pain_stop()
        assert snap["stage"] == "pain_after"
        assert ctrl.completed_records["abduction"]["partial"] is True
        redo_snap = ctrl.redo_exercise(0)
        assert redo_snap["stage"] == "preview" and redo_snap["exercise"]["index"] == 0

        # 5. Seated side-view calibration locks vertical mode even if a noisy hip frame appears later.
        ctrl.submit_pain_before(1, seated=True)
        ctrl.start_current_exercise()
        ctrl.finish_exercise_early()
        ctrl.start_current_exercise()
        t = _calibrate(ctrl, lambda a: side_body(a), t, hide_hips=True)
        noisy_pts, noisy_w = side_body(35.0)
        frame = np.full((HEIGHT, WIDTH, 3), 60, np.uint8)
        ana = ctrl.process_frame(frame, noisy_pts, noisy_w, t + 0.05)
        assert ana.angle_reference == "vertical"
    finally:
        ctrl.close()


def test_calibration_cue_snapshot_voice_dedup_and_seated_silhouette(tmp_path):
    from unittest.mock import Mock
    from src.cues import Cue
    from src.silhouette import draw_silhouette

    fake_audio = Mock()
    fake_audio.enabled = True
    fake_audio.speaking = False
    fake_audio.last_line = None
    fake_audio.last_line_at = 0.0
    fake_audio.script = None
    fake_audio.speak_cue.return_value = True
    fake_audio.mouth.return_value = False

    ctrl = RehabController(_quick_config(), use_hardware=False, base_dir=tmp_path, audio=fake_audio)
    try:
        ctrl.login_with_code("123456")
        ctrl.submit_pain_before(1, seated=True)
        demo_seated = ctrl.render_demo_jpeg()
        assert len(demo_seated) > 500

        ctrl.start_current_exercise()
        # Trigger CAL_SHOULDERS_LOW_VISIBILITY cleanly and verify snapshot handles it without AttributeError.
        frame = np.full((HEIGHT, WIDTH, 3), 60, np.uint8)
        low_vis = with_point(body(0.0), I.RIGHT_SHOULDER, visibility=0.1)
        ctrl.process_frame(frame, low_vis[0], low_vis[1], 0.1)
        ctrl.analysis.status = "CALIBRATION"
        ctrl.analysis.cue = dc_replace(ctrl.analysis.cue, code=Cue.CAL_SHOULDERS_LOW_VISIBILITY)
        snap = ctrl.state_snapshot()
        assert snap["live"]["title"]

        # Voice deduplication: repeated identical warning/setup cues should only speak once aloud per exercise.
        ctrl.start_current_exercise()
        t = _calibrate(ctrl, lambda a: body(a), 0.2)
        fake_audio.speak_cue.reset_mock()
        leaned = with_point(body(40.0), I.RIGHT_SHOULDER, dy=-0.05)  # triggers posture/lean/shrug cue
        ctrl.process_frame(frame, leaned[0], leaned[1], t + 0.1)
        ctrl.process_frame(frame, leaned[0], leaned[1], t + 0.2)
        assert fake_audio.speak_cue.call_count <= 1

        # Seated silhouette front & side render cleanly with chair guide.
        front_img = np.zeros((480, 640, 3), np.uint8)
        side_img = np.zeros((480, 640, 3), np.uint8)
        draw_silhouette(front_img, 45.0, "R", show_guides=True, seated=True)
        draw_silhouette(side_img, 45.0, "L", side_view=True, show_guides=True, seated=True)
        assert np.count_nonzero(front_img) > 0 and np.count_nonzero(side_img) > 0
    finally:
        ctrl.close()
