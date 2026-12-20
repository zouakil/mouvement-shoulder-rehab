"""Staying on the patient: the detector looks around them once found (FocusBox), and the person
lock measures the body by its height, which does not collapse side-on."""
from types import SimpleNamespace

import numpy as np
from mediapipe.tasks.python import vision

from src.person_lock import PersonLock
from src.pose_detector import FocusBox, PoseDetector
from src.synthetic_pose import body, side_body

W, H = 1280, 720


def _small(points, scale=.5, cx=.35, cy=.45):
    """The patient seen far away, at the left of the room."""
    return [type(p)(cx + (p.x - .5) * scale, cy + (p.y - .5) * scale, p.visibility) for p in points]


def test_the_box_goes_around_a_small_patient_and_stays_steady():
    box = FocusBox()
    pts = _small(body(0.)[0])
    box.update(pts, W, H)
    assert box.box is not None
    x0, y0, x1, y1 = box.box
    xs = [p.x * W for p in pts if p.visibility >= .5]
    assert x0 <= min(xs) and max(xs) <= x1
    first = box.box
    box.update(_small(body(0.)[0], cx=.355), W, H)     # a small sway: the box does not move
    assert box.box == first


def test_a_patient_filling_the_frame_is_read_from_the_whole_frame():
    box = FocusBox()
    big = [type(p)(.5 + (p.x - .5) * 1.6, .5 + (p.y - .5) * 1.4, p.visibility) for p in body(0.)[0]]
    box.update(big, W, H)
    assert box.box is None


class _Landmarker:
    """Answers like MediaPipe: landmarks normalised to the image it was given."""

    def __init__(self, answers):
        self.answers, self.sizes = list(answers), []

    def detect_for_video(self, image, ts):
        self.sizes.append((image.width, image.height))
        found = self.answers.pop(0)
        poses = [] if found is None else [[SimpleNamespace(x=x, y=y, visibility=.99) for x, y in found]]
        return SimpleNamespace(pose_landmarks=poses, pose_world_landmarks=[])


def _detector(answers):
    det = PoseDetector.__new__(PoseDetector)
    det.running_mode, det._last_timestamp_ms = vision.RunningMode.VIDEO, 0
    det.last_world_landmarks, det.last_poses, det.choose = None, [], None
    det.focus = FocusBox()
    det.landmarker = _Landmarker(answers)
    return det


def test_landmarks_found_in_the_box_land_on_the_patient_in_the_frame():
    small = _small(body(0.)[0])
    box = FocusBox()
    box.update(small, W, H)
    x0, y0, x1, y1 = box.box
    in_box = [((p.x * W - x0) / (x1 - x0), (p.y * H - y0) / (y1 - y0)) for p in small]  # what the model says there
    det = _detector([[(p.x, p.y) for p in small], in_box])
    frame = np.full((H, W, 3), 120, np.uint8)
    det.detect(frame, 0)                          # whole frame: the patient is found
    assert det.focus.box == (x0, y0, x1, y1)
    out = det.detect(frame, 33)                   # then only the box is given to the model
    assert det.landmarker.sizes[1] == (x1 - x0, y1 - y0)
    assert all(abs(a.x - b.x) < 1e-6 and abs(a.y - b.y) < 1e-6 for a, b in zip(out, small))


def test_a_piece_of_the_patient_found_in_the_box_is_not_trusted():
    """The model, given the box, may "find" a tiny body in an arm: search the whole frame instead,
    and never shrink the box onto it (the silhouette then landed on the arm)."""
    small = [(p.x, p.y) for p in _small(body(0.)[0])]
    arm_only = [(.5 + (x - .35) * .1, .5 + (y - .45) * .1) for x, y in small]   # a body 10x smaller
    det = _detector([small, arm_only, small])
    frame = np.full((H, W, 3), 120, np.uint8)
    det.detect(frame, 0)
    box = det.focus.box
    out = det.detect(frame, 33)
    assert det.landmarker.sizes[2] == (W, H)      # searched the whole frame again
    assert abs(out[11].x - small[11][0]) < 1e-6 and det.focus.box == box


def test_the_box_never_shrinks_onto_a_part_of_the_body():
    box = FocusBox()
    box.update(_small(body(0.)[0]), W, H)
    first = box.box
    tiny = [type(p)(.35 + (p.x - .35) * .2, .45 + (p.y - .45) * .2, p.visibility) for p in _small(body(0.)[0])]
    box.update(tiny, W, H)
    assert box.box == first
    assert first[3] - first[1] >= .5 * H - 1


def test_missing_the_patient_in_the_box_searches_the_whole_frame_at_once():
    small = [(p.x, p.y) for p in _small(body(0.)[0])]
    det = _detector([small, None, small])
    frame = np.full((H, W, 3), 120, np.uint8)
    det.detect(frame, 0)
    assert det.detect(frame, 33) is not None      # box missed, whole frame found them, same frame
    assert det.landmarker.sizes[2] == (W, H)


def test_the_lock_keeps_a_side_on_patient_whose_shoulders_overlap():
    lock = PersonLock()
    assert lock.choose([side_body(0.)]) == 0
    for angle in range(0, 90, 5):               # side-on, raising the arm: shoulder width ~ 0
        assert lock.choose([side_body(float(angle)), body(0., center=1.4)]) == 0
