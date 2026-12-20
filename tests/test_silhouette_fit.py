"""The silhouette follows the patient: placed on their shoulders, smoothed, green when tracked."""
from dataclasses import replace as dc_replace

import numpy as np

from src import silhouette
from src.geometry import PoseLandmarkIndex as I
from src.silhouette import (BodyFit, draw_silhouette, fit_front, fit_side, framing_tip_front,
                            silhouette_coverage)
from src.synthetic_pose import side_body
from tests.test_live_calm import _controller
from tests.test_session_processor import body

W, H = 1280, 720


def _shifted(points, dx=0., scale=1.):
    cx = (points[I.LEFT_SHOULDER].x + points[I.RIGHT_SHOULDER].x) / 2
    return [dc_replace(p, x=cx + (p.x - cx) * scale + dx) for p in points]


def test_the_body_lands_on_the_patients_shoulders_wherever_they_sit():
    silhouette.use_body(silhouette.DEFAULT_BODY)
    for dx in (-.2, 0., .2):
        pts = _shifted(body(5.)[0], dx)
        place = fit_front(pts, W, H, mirror=False)
        assert place is not None
        cover = silhouette_coverage(W, H, "R", 5., place=place)
        x, y = int(place["cx"]), int(place["sy"] + .4 * place["sw"])  # the chest, just below the shoulders
        assert cover[y, x] > .5
        # ...and not at the fixed ideal position when the patient is elsewhere.
        if dx:
            ideal = silhouette.layout(W, H, "R")
            far = int(ideal["cx"] - dx * W)
            assert abs(far - x) > .1 * W


def test_the_body_takes_the_patients_size():
    near = fit_front(_shifted(body(5.)[0], scale=1.4), W, H, mirror=False)
    far = fit_front(body(5.)[0], W, H, mirror=False)
    big = silhouette_coverage(W, H, "R", 5., place=near).sum()
    small = silhouette_coverage(W, H, "R", 5., place=far).sum()
    assert big > small * 1.3  # (the bigger body is partly cropped by the picture's bottom)


def test_side_on_fit_uses_the_working_shoulder():
    pts, _ = side_body(10.)
    place = fit_side(pts, W, H, "right", mirror=False)
    assert place is not None and place["trunk"] > 0
    assert abs(place["cx"] - pts[I.RIGHT_SHOULDER].x * W) < 1


def test_the_fit_glides_ignores_noise_and_lets_go_after_a_while():
    fit = BodyFit(response=7., hold=1.)
    fit.update({"cx": 600., "sy": 300., "sw": 200.}, 0.)
    for i in range(1, 30):  # +-3 px of landmark noise
        value = fit.update({"cx": 600. + (3. if i % 2 else -3.), "sy": 300., "sw": 200.}, i / 30)
    assert abs(value["cx"] - 600.) < 2.5
    fit.update(None, 1.2)
    assert fit.value is not None           # a brief loss keeps the place
    fit.update(None, 2.3)
    assert fit.value is None               # gone for a while: back to the "sit here" outline


def test_tips_only_when_the_patient_would_be_cut_off():
    centred = fit_front(body(5.)[0], W, H, mirror=False)
    assert framing_tip_front(centred, W, H, "R", mirror=False)[0] is True
    at_edge = fit_front(_shifted(body(5.)[0], .4), W, H, mirror=False)
    ok, tip = framing_tip_front(at_edge, W, H, "R", mirror=False)
    assert not ok and tip.startswith("Décalez")
    too_close = fit_front(_shifted(body(5.)[0], scale=2.6), W, H, mirror=False)
    assert framing_tip_front(too_close, W, H, "R", mirror=False) == (False, "Reculez un peu")


def test_tracked_body_is_green_and_placeholder_is_grey():
    place = fit_front(body(5.)[0], W, H, mirror=False)
    green = draw_silhouette(np.zeros((H, W, 3), np.uint8), 30., "R", place=place, tone="tracked")
    grey = draw_silhouette(np.zeros((H, W, 3), np.uint8), 5., "R", opacity=.1, tone="placeholder")
    b, g, r = (green[..., c].astype(int).sum() for c in range(3))
    assert g > r and g > b
    gb, gg, gr = (grey[..., c].astype(int).sum() for c in range(3))
    assert abs(gg - gr) < .15 * gg


def test_the_live_view_draws_the_fitted_body_and_the_placeholder(tmp_path):
    ctrl = _controller(tmp_path)
    try:
        frame = np.full((H, W, 3), 60, np.uint8)
        with ctrl.lock:
            ctrl.latest_frame = frame
        assert len(ctrl.render_live_jpeg()) > 1000          # nobody yet: placeholder
        pts, world = body(5.)
        ctrl.process_frame(frame, pts, world, .1)
        assert ctrl.body_fit.value is not None
        assert len(ctrl.render_live_jpeg()) > 1000          # fitted on the patient
    finally:
        ctrl.close()



def test_a_one_frame_size_glitch_does_not_throw_the_silhouette_onto_an_arm():
    from src.silhouette import BodyFit
    fit = BodyFit()
    place = {"cx": 600., "sy": 250., "trunk": 300.}
    for i in range(10):
        fit.update(place, i / 30)
    glitch = {"cx": 700., "sy": 450., "trunk": 70.}   # the model saw only the arm for a moment
    for i in range(10, 14):
        fit.update(glitch, i / 30)
    assert abs(fit.value["trunk"] - 300.) < 1 and abs(fit.value["cx"] - 600.) < 1
    for i in range(14, 14 + 25):                      # it lasts (really moved): followed
        fit.update(glitch, i / 30)
    assert abs(fit.value["trunk"] - 70.) < 5
