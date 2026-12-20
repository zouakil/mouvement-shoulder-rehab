"""The full-screen camera (13 Dec): the camera fills the window, with Willy in the
bottom-left corner, the guidance beside him, the count in the top-right corner and the
session's buttons below it. F or V (or the "Plein écran" button) switches it; Échap leaves it."""
import itertools

import numpy as np
import pytest

from src import layout as L
from src.config import ExerciseConfig
from src.dashboard import _Painter, _full_spotlight, full_video_rect, render_dashboard
from src.patient_controls import PatientControls, dashboard_action_at, patient_buttons
from src.session_plan import SetTracker
from src.session_processor import FrameAnalysis, SessionProcessor
from src.state_machine import ExercisePhase
from src.willy import WillyGuide
from src.willy_overlay import Overlay
from tests.app_fakes import ScriptedWindow, make_app

WIDTHS = (900, 1120, 1280, 1493, 1920)


# ------------------------------------------------------------------ geometry and buttons

def test_the_canvas_takes_the_windows_shape():
    assert L.full_canvas_size((1920, 1080)) == (1493, 840)  # 16:9: nothing letterboxed
    assert L.full_canvas_size((1280, 840)) == (1280, 840)
    assert L.full_canvas_size((1024, 768)) == (1120, 840)
    assert L.full_canvas_size((800, 900)) == (L.FULL_MIN_WIDTH, 840)  # narrow: letterboxed instead
    assert L.full_canvas_size((0, 0)) == L.CANVAS_SIZE


@pytest.mark.parametrize("width", WIDTHS)
def test_willy_the_guidance_the_count_and_the_buttons_never_overlap(width):
    canvas = L.Rect(0, 0, width, L.FULL_HEIGHT)
    willy, message, counter = L.full_willy_box(width), L.full_message(width), L.full_counter(width)
    buttons = L.full_buttons(width, 4)
    for rect in [willy, message, counter] + buttons:
        assert canvas.encloses(rect)
    for a, b in itertools.combinations([willy, message, counter] + buttons, 2):
        assert not L.Rect(*a).overlaps(b), (a, b)
    assert willy.x0 == L.FULL_MARGIN and willy.y1 == L.FULL_HEIGHT - L.FULL_MARGIN  # bottom-left corner
    assert counter.x1 == width - L.FULL_MARGIN and counter.y0 == L.FULL_MARGIN       # top-right corner
    assert message.width >= 330


def test_the_camera_is_as_large_as_it_fits_never_cropped():
    assert full_video_rect((1493, 840), (720, 1280, 3)) == (0, 0, 1493, 840)  # 16:9 fills 16:9
    four_three = full_video_rect((1493, 840), (480, 640, 3))
    assert four_three.height == 840 and four_three.width == 1120 and four_three.x0 == (1493 - 1120) // 2
    tall = full_video_rect((900, 840), (720, 1280, 3))
    assert tall.width == 900 and tall.y0 > 0


@pytest.mark.parametrize("mode, actions", [
    ("ready", ["start", "fullscreen"]),
    ("running", ["pause", "finish", "hurt", "fullscreen"]),
    ("paused", ["resume", "finish", "hurt", "fullscreen"])])
def test_the_full_view_keeps_only_the_sessions_buttons(mode, actions):
    for width in WIDTHS:
        buttons = patient_buttons(mode=mode, full_view=True, width=width)
        assert [b.action for b in buttons] == actions
        assert buttons[0].primary and buttons[-1].label == "Écran normal"
        assert all(b.bounds[2] == width - L.FULL_MARGIN for b in buttons)  # stacked on the right
        assert buttons[-1].bounds[3] == L.FULL_HEIGHT - L.FULL_MARGIN       # down to the bottom margin
        for button in buttons:
            x, y = L.Rect(*button.bounds).center
            assert dashboard_action_at(x, y, mode=mode, full_view=True, width=width) == button.action
    hurt = next((b for b in patient_buttons(mode=mode, full_view=True) if b.action == "hurt"), None)
    assert hurt is None or hurt.tone == "pain"


def test_the_normal_screen_has_the_full_screen_button():
    off = {b.action: b for b in patient_buttons(mode="running")}["fullscreen"]
    on = {b.action: b for b in patient_buttons(mode="running", full_camera=True)}["fullscreen"]
    assert off.bounds == on.bounds == L.FULLSCREEN_BUTTON and L.TOUR_ZONES["fullscreen_button"] == L.FULLSCREEN_BUTTON
    assert (off.label, off.selected) == ("Plein écran", False) and (on.label, on.selected) == ("Écran normal", True)


def test_the_choice_switches_and_ends_with_the_session():
    controls = PatientControls()
    assert controls.apply("fullscreen") and controls.full_camera
    assert controls.apply("start") and controls.full_camera       # the session keeps it
    assert controls.apply("help") and controls.full_camera        # the help shows on the normal screen
    controls.apply("help")
    assert controls.apply("finish") and not controls.full_camera  # the results are read on the normal screen
    controls.apply("fullscreen")
    assert controls.apply("replay_tour") and not controls.full_camera


def test_willys_lines_point_at_the_full_views_own_buttons():
    buttons = patient_buttons(mode="paused", full_view=True, width=1280)
    by_action = {b.action: b.bounds for b in buttons}
    resume = Overlay(bubble=["x"], spotlight=L.TOUR_ZONES["main_button"])
    assert _full_spotlight(resume, buttons) == by_action["resume"]
    assert _full_spotlight(Overlay(spotlight=L.TOUR_ZONES["finish_button"]), buttons) == by_action["finish"]
    assert _full_spotlight(Overlay(spotlight=L.TOUR_ZONES["help_button"]), buttons) is None  # not in this view
    assert _full_spotlight(Overlay(), buttons) is None


# ------------------------------------------------------------------ drawing

def _processor():
    return SessionProcessor(ExerciseConfig.from_yaml())


def _drawn(monkeypatch, with_points=False, **kwargs):
    seen = []
    original = _Painter.put

    def put(self, point, text, font, color):
        seen.append((point, text) if with_points else text)
        return original(self, point, text, font, color)

    monkeypatch.setattr(_Painter, "put", put)
    camera = np.full((720, 1280, 3), (40, 160, 90), np.uint8)  # green: easy to find
    analysis = FrameAnalysis(1., metrics={"abduction": 64.}, status="SUIVI ACTIF", phase=ExercisePhase.RISING)
    image = render_dashboard(camera, analysis, _processor(), cache=False, full_camera=True, full_view=True,
                             willy=WillyGuide(), **kwargs)
    monkeypatch.setattr(_Painter, "put", original)
    return image, seen


@pytest.mark.parametrize("size", [(1920, 1080), (1280, 840), (1024, 768)])
def test_the_camera_fills_the_window_with_willy_the_guidance_and_the_count(monkeypatch, size):
    sets = SetTracker(reps_per_set=10, sets=2, rest_sec=60.)
    for _ in range(3):
        sets.add_rep(0.)
    image, drawn = _drawn(monkeypatch, mode="running", output_size=size, sets=sets, now=1.)
    assert image.shape == (size[1], size[0], 3)
    width, height = size
    middle = image[height // 2 - 40:height // 2 + 40, width // 2 - 40:width // 2 + 40].reshape(-1, 3)
    assert (np.abs(middle.astype(int) - (40, 160, 90)).sum(axis=1) < 30).mean() > .95  # the camera, untouched
    logical = L.full_canvas_size(size)
    scale = min(width / logical[0], height / logical[1])
    left, top = (width - round(logical[0] * scale)) // 2, (height - round(logical[1] * scale)) // 2
    willy = L.full_willy_box(logical[0])
    region = image[top + round(willy.y0 * scale):top + round(willy.y1 * scale),
                   left + round(willy.x0 * scale):left + round(willy.x1 * scale)].astype(int)
    assert (np.abs(region - (40, 160, 90)).sum(axis=2) > 60).mean() > .12  # Willy, drawn over the picture
    assert "3/10" in drawn and "SÉRIE 1/2" in drawn                       # the count, with the set
    assert "Levez le bras" in drawn                                         # the guidance
    assert {"Faire une pause", "Terminer", "J'ai mal", "Écran normal"} <= set(drawn)
    assert "mouvement" not in drawn and "Aide" not in drawn                 # no top or bottom bar


def test_willys_everyday_line_shows_beside_him_above_the_guidance(monkeypatch):
    line = "Essayez de rejoindre votre zone cible, sans forcer."
    overlay = Overlay(bubble=[line], compact=True)
    _, drawn = _drawn(monkeypatch, with_points=True, mode="running", output_size=(1280, 840), overlay=overlay)
    pieces = [(point, text) for point, text in drawn if text in line]
    assert " ".join(text for _, text in pieces) == line  # the whole line, wrapped
    guidance_y = next(point[1] for point, text in drawn if text == "Levez le bras")
    willy = L.full_willy_box(1280)
    for (x, y), _ in pieces:
        assert x > willy.x1 and y < guidance_y  # right of Willy, above the guidance


def test_the_full_view_speaks_english(monkeypatch):
    _, drawn = _drawn(monkeypatch, mode="paused", output_size=(1280, 840), lang="en")
    assert {"Resume", "Finish", "It hurts", "Exit full screen"} <= set(drawn)


# ------------------------------------------------------------------ the app

def _steps(*steps):
    """A patient who does each step once its condition holds: [(condition, action)], in order."""
    def script(window):
        index = getattr(window, "step", 0)
        if index < len(steps):
            condition, action = steps[index]
            if condition(window.app):
                action(window)
                window.step = index + 1
    return script


def _full_button(window, action):
    app = window.app
    width = app.viewport.source_width
    button = next(b for b in patient_buttons(mode=app.controls.mode, full_view=True, width=width)
                  if b.action == action)
    window.click(button.bounds)


def test_the_patient_switches_the_full_screen_on_and_off(monkeypatch, tmp_path):
    record = []
    always = lambda app: True  # noqa: E731
    window = ScriptedWindow(_steps(
        (always, lambda w: w.press("f")),
        (lambda app: app.full_view, lambda w: (record.append(("on", list(w.fullscreen))),
                                                  _full_button(w, "fullscreen"))),
        (lambda app: not app.controls.full_camera, lambda w: (record.append(("off", list(w.fullscreen))),
                                                              w.press("v"))),
        (lambda app: app.full_view, lambda w: w.press(27)),            # Échap leaves the full screen...
        (lambda app: not app.controls.full_camera, lambda w: (record.append(("esc", list(w.fullscreen))),
                                                              w.press("f"))),
        (lambda app: app.full_view, lambda w: w.press("h")),           # the help: the normal screen
        (lambda app: app.controls.help_visible, lambda w: (record.append(("help", w.app.full_view,
                                                                           w.app.controls.full_camera)),
                                                           w.press("h"))),
        (lambda app: app.full_view and not app.controls.help_visible,
         lambda w: (record.append(("back", w.app.full_view)), _full_button(w, "start"))),
        (lambda app: app.controls.mode == "running" and app.full_view,
         lambda w: (record.append(("running", w.app.full_view)), w.press("s"))),
        (lambda app: app.controls.mode == "finished",
         lambda w: (record.append(("finished", w.app.controls.full_camera, list(w.fullscreen))), w.press(27))),
    ))
    app = make_app(monkeypatch, tmp_path, window, args=("--skip-home",), language="fr", tour_done=True)
    assert app.run() == 0  # ...and once it is off, Échap closes the app
    assert record == [("on", [True]), ("off", [True, False]), ("esc", [True, False, True, False]),
                      ("help", False, True), ("back", True), ("running", True),
                      ("finished", False, [True, False, True, False, True, False])]


def test_the_tour_keeps_the_normal_screen_and_home_the_normal_window(monkeypatch, tmp_path):
    seen = []

    def touring(window):
        window.app.director.in_tour = True  # as during Willy's tour
        window.app.controls.full_camera = True

    def home(window):
        seen.append(("tour", window.app.full_view, list(window.fullscreen)))
        window.app.director.in_tour = False
        window.app.director.screen = "home"

    window = ScriptedWindow(_steps(
        (lambda app: app.director.screen == "dashboard", touring),
        (lambda app: True, home),
        (lambda app: True, lambda w: (seen.append(("home", w.app.full_view, list(w.fullscreen))), w.press("q"))),
    ))
    app = make_app(monkeypatch, tmp_path, window, args=("--skip-home",), language="fr", tour_done=True)
    app.run()
    # The window covers the screen while the choice is on, but the tour shows its normal screen;
    # away from the session screen the window goes back to its size (the choice is kept).
    assert seen == [("tour", False, [True]), ("home", False, [True, False])]
