"""Stable rest calibration using the same frame clock for camera and video."""
from dataclasses import dataclass
import logging
import math
import time
from typing import Optional

from src.geometry import (Point2D, PoseLandmarkIndex as I, are_landmarks_visible, calculate_abduction_angle,
    calculate_shoulder_reference_angle, calculate_distance_2d, calculate_trunk_lean, side_trunk_length)
from src.cues import Cue, text as cue_text

# A refused frame only restarts calibration once the problem has lasted this long: one frame of
# low landmark visibility (very common on webcams) must not wipe 3 seconds of progress and make
# the progress bar flash back to zero. A real problem (arm raised, patient gone) lasts longer.
REJECT_GRACE_SEC = 1.   # a phone camera drops the person for a moment: keep the progress

# Side-on (camera beside the patient), the shoulders overlap: the trunk length of the side seen
# gives the scale instead, times the usual shoulder-width-to-trunk ratio, so the shrug threshold
# keeps its meaning.
SIDE_SCALE = .75


@dataclass
class CalibrationData:
    is_calibrated: bool = False
    arm: str = "right"
    baseline_ear_shoulder_dist: Optional[float] = None
    baseline_shoulder_width: float = 0.0  # the scale: shoulder width, or SIDE_SCALE x trunk length side-on
    baseline_rest_angle_deg: Optional[float] = None
    baseline_trunk_lean_deg: Optional[float] = None
    reference_mode: str = "shoulders"
    rest_angle_median_deg: Optional[float] = None  # the patient's own resting angle (median)


STILL_DEG = 4.   # spread of the resting angle and lean that still counts as still
SIDE_SIZE_ROOM = 1.6  # side-on: the trunk length may wobble this much more than the shoulder width


def _robust_spread(values):
    """Standard deviation without the most extreme tenth at each end: one jittery frame from a
    noisy camera must not restart the calibration of a patient who sat still."""
    ordered = sorted(values)
    cut = len(ordered) // 10
    kept = ordered[cut:len(ordered) - cut] if len(ordered) - 2 * cut >= 5 else ordered
    mean = sum(kept) / len(kept)
    return math.sqrt(sum((v - mean) ** 2 for v in kept) / len(kept))


class CalibrationManager:
    def __init__(self, duration_sec=3.0, max_variance_ratio=0.05,
                 min_visibility=0.6, rest_threshold_deg=25.0, max_lean_deg=10.0, view="front",
                 reject_grace_sec=REJECT_GRACE_SEC):
        self.view = view  # "front", or "side": the camera beside the patient (flexion)
        self.reject_grace_sec = reject_grace_sec
        self._bad_since: Optional[float] = None
        self.duration_sec = duration_sec
        self.max_variance_ratio = max_variance_ratio
        self.min_visibility = min_visibility
        self.rest_threshold_deg = rest_threshold_deg
        self.max_lean_deg = max_lean_deg
        self._is_calibrating = False
        self._active_arm = "right"
        self._start_time: Optional[float] = None
        self._now = None
        self._explicit_clock = False
        self._samples = []
        self.calibrated_data = CalibrationData()
        self._set(Cue.CAL_REQUIRED)

    def _set(self, code, **values):
        """Status as a code (for Willy and the voice) plus its screen text."""
        self.status_code = code
        self.status_message = cue_text(code, **values)
        return self.status_message

    @property
    def is_calibrating(self):
        return self._is_calibrating

    def start(self, arm="right", timestamp_sec=None):
        if arm not in ("left", "right", "both"):
            raise ValueError("arm must be left, right or both")
        self._active_arm = arm
        self._is_calibrating = True
        self._explicit_clock = timestamp_sec is not None
        self._now = timestamp_sec if self._explicit_clock else time.perf_counter()
        self._start_time = self._now
        self._samples.clear()
        self._bad_since = None
        # Previous baselines must never survive a failed recalibration or arm switch.
        self.calibrated_data = CalibrationData(arm=arm)
        self._set(Cue.CAL_SHOW_SIDE_REST if self.view == "side" else Cue.CAL_SHOW_SHOULDERS_REST)

    def get_progress(self):
        if not self._is_calibrating or self._start_time is None:
            return 0.0, 0.0
        now = self._now if self._explicit_clock else time.perf_counter()
        elapsed = max(0.0, now - self._start_time)
        return min(1.0, elapsed / self.duration_sec), max(0.0, self.duration_sec - elapsed)

    def _reject(self, code, hard=False):
        """A frame that cannot be used. Brief glitches are skipped; a lasting problem restarts.

        `hard`: restart at once (the samples themselves showed the patient moved)."""
        if self._bad_since is None:
            self._bad_since = self._now
        if not hard and self._samples and self._now - self._bad_since < self.reject_grace_sec:
            return False, self.status_message  # skip this frame, keep the progress and the message
        if self._samples:  # progress lost: say why in the journal (camera tests)
            logging.getLogger("mouvement").info("calibration restarted: %s (%s view, %d samples)",
                                                getattr(code, "name", code), self.view, len(self._samples))
        self._samples.clear()
        self._start_time = self._now
        return False, self._set(code)

    def _accept(self, sample):
        self._bad_since = None
        self._samples.append(sample)

    def refuse(self, code, timestamp_sec=None):
        """A frame the processor could not use, for this reason (side-on: turned, wrong side...)."""
        if not self._is_calibrating:
            return False, self.status_message
        self._now = timestamp_sec if timestamp_sec is not None else time.perf_counter()
        return self._reject(code)

    def update(self, landmarks, arm, timestamp_sec=None):
        if not self._is_calibrating:
            return False, self.status_message
        self._now = timestamp_sec if timestamp_sec is not None else time.perf_counter()
        if arm != self._active_arm:
            self.start(arm, timestamp_sec)
        if not landmarks or len(landmarks) < 33:
            return self._reject(Cue.SHOW_SIDE if self.view == "side" else Cue.CAL_SHOW_SHOULDERS)
        if self.view == "side":
            return self._update_side(landmarks, arm)
        sides = [(I.LEFT_SHOULDER, I.LEFT_HIP, I.LEFT_ELBOW, I.LEFT_EAR),
                 (I.RIGHT_SHOULDER, I.RIGHT_HIP, I.RIGHT_ELBOW, I.RIGHT_EAR)]
        if arm != "both":
            sides = [sides[0] if arm == "left" else sides[1]]
        sh, hip = sides[0][:2]
        required = [landmarks[i] for i in (I.LEFT_SHOULDER, I.RIGHT_SHOULDER)]
        if not are_landmarks_visible(required, self.min_visibility):
            return self._reject(Cue.CAL_SHOULDERS_LOW_VISIBILITY)
        width = calculate_distance_2d(landmarks[I.LEFT_SHOULDER], landmarks[I.RIGHT_SHOULDER])
        # Both arms: the ear distance is the mean of the two sides, and the arm that rests
        # higher is the one that must be at rest (its angle sets the patient's resting angle).
        ear_dists, angles = [], []
        for side_sh, _, side_el, side_ear in sides:
            if are_landmarks_visible([landmarks[side_ear]], self.min_visibility):
                distance = landmarks[side_sh].y - landmarks[side_ear].y
                ear_dists.append(distance if distance > 0 else None)
            else:
                ear_dists.append(None)
            if are_landmarks_visible([landmarks[side_el]], self.min_visibility):
                angles.append(calculate_shoulder_reference_angle(
                    landmarks[I.LEFT_SHOULDER], landmarks[I.RIGHT_SHOULDER], landmarks[side_sh], landmarks[side_el]))
            else:
                angles.append(None)
        ear_dist = None if None in ear_dists else sum(ear_dists) / len(ear_dists)
        angle = None if None in angles else max(angles)
        hips_visible = (are_landmarks_visible([landmarks[I.LEFT_HIP], landmarks[I.RIGHT_HIP]], self.min_visibility)
                        and calculate_distance_2d(landmarks[sh], landmarks[hip]) > .1)
        lean = calculate_trunk_lean(*(landmarks[i] for i in (I.LEFT_SHOULDER, I.RIGHT_SHOULDER, I.LEFT_HIP, I.RIGHT_HIP))) if hips_visible else None
        if width < 0.05:
            return self._reject(Cue.CAL_SHOULDERS_APART)
        if angle is not None and angle > self.rest_threshold_deg:
            return self._reject(Cue.CAL_LOWER_ARM)
        if lean is not None and lean > self.max_lean_deg:
            return self._reject(Cue.CAL_STRAIGHTEN)
        self._accept((ear_dist, width, angle, lean))
        progress, remaining = self.get_progress()
        self._set(Cue.CAL_HOLD_STILL, remaining=remaining)
        if progress >= 1.0:
            return self._finalize()
        return False, self.status_message

    def _update_side(self, landmarks, arm):
        """Side-on: shoulder, elbow and ear, plus hip when standing (optional when seated)."""
        sh, hip, el, ear = ((I.LEFT_SHOULDER, I.LEFT_HIP, I.LEFT_ELBOW, I.LEFT_EAR) if arm == "left"
                            else (I.RIGHT_SHOULDER, I.RIGHT_HIP, I.RIGHT_ELBOW, I.RIGHT_EAR))
        trunk, hip_ok = side_trunk_length(landmarks, arm, self.min_visibility)
        if trunk is None:
            return self._reject(Cue.SHOW_SIDE)
        ear_dist = None
        if are_landmarks_visible([landmarks[ear]], self.min_visibility) and landmarks[sh].y > landmarks[ear].y:
            ear_dist = landmarks[sh].y - landmarks[ear].y
        ref_hip = (landmarks[hip] if hip_ok
                   else Point2D(landmarks[sh].x, landmarks[sh].y + trunk, landmarks[sh].visibility))
        angle = (calculate_abduction_angle(landmarks[sh], ref_hip, landmarks[el])
                 if are_landmarks_visible([landmarks[el]], self.min_visibility) else None)
        lean = calculate_trunk_lean(landmarks[sh], landmarks[sh], landmarks[hip], landmarks[hip]) if hip_ok else None
        if angle is not None and angle > self.rest_threshold_deg:
            return self._reject(Cue.CAL_LOWER_ARM)
        if lean is not None and lean > self.max_lean_deg:
            return self._reject(Cue.CAL_STRAIGHTEN)
        self._accept((ear_dist, trunk * SIDE_SCALE, angle, lean))
        progress, remaining = self.get_progress()
        self._set(Cue.CAL_HOLD_STILL, remaining=remaining)
        if progress >= 1.0:
            return self._finalize()
        return False, self.status_message

    def _finalize(self):
        if len(self._samples) < 15:
            self._set(Cue.CAL_SAMPLES, count=len(self._samples))
            return False, self.status_message
        means, stds = [], []
        for i in range(4):
            values = [s[i] for s in self._samples if s[i] is not None]
            complete = len(values) == len(self._samples)
            mean = sum(values) / len(values) if complete else None
            means.append(mean)
            stds.append(_robust_spread(values) if complete else 0.)
        if means[0] is not None and stds[0] / means[1] > self.max_variance_ratio:
            means[0] = None  # An unstable optional ear disables shrug; it cannot block startup.
        # Side-on the trunk length is read from a thin body and wobbles more: a little more room.
        size_ratio = self.max_variance_ratio * (SIDE_SIZE_ROOM if self.view == "side" else 1.)
        if (stds[1] / means[1] > size_ratio or stds[2] > STILL_DEG or stds[3] > STILL_DEG):
            return self._reject(Cue.CAL_MOVED, hard=True)
        mode = "torso" if means[3] is not None else ("vertical" if self.view == "side" else "shoulders")
        angles = sorted(sample[2] for sample in self._samples if sample[2] is not None)
        median = angles[len(angles) // 2] if len(angles) % 2 else (sum(angles[len(angles) // 2 - 1:len(angles) // 2 + 1]) / 2 if angles else None)
        self.calibrated_data = CalibrationData(True, self._active_arm, *means, reference_mode=mode,
                                               rest_angle_median_deg=median)
        self._is_calibrating = False
        self._set(Cue.CAL_DONE_TIGHT if mode == "shoulders" else Cue.CAL_DONE)
        return True, self.status_message
