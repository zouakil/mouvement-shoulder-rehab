"""MediaPipe Tasks PoseLandmarker detector wrapper.

Adheres strictly to the modern Google AI Edge MediaPipe Tasks API.
Operates fully offline using local .task model bundles.
"""

from pathlib import Path
import hashlib
from typing import List, Optional, Tuple
import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import numpy as np

from src.geometry import Point2D, Point3D, PoseLandmarkIndex



MODELS_DIR = Path(__file__).resolve().parent.parent / "models"
POSE_VARIANTS = ("full", "lite", "heavy")


def installed_pose_model(preferred="full", models_dir=MODELS_DIR):
    """The preferred pose model if it is downloaded, otherwise another installed one; else the preferred name.

    Lets the app open with the model already on the computer instead of stopping at startup.
    """
    for variant in [preferred] + [v for v in POSE_VARIANTS if v != preferred]:
        if (Path(models_dir) / f"pose_landmarker_{variant}.task").exists():
            return variant
    return preferred

FOCUS_MARGIN = .45     # room around the body in the box, in body sizes (the arm moves out)
FOCUS_MIN_POINTS = 6   # landmarks seen clearly enough to place the box
FOCUS_MOVE = .2        # the box only moves when the body leaves its middle by this much...
FOCUS_RESIZE = .2      # ...or changes size by this much: a steady box keeps MediaPipe's tracking smooth
FOCUS_MIN_SIDE = .5    # the box is never smaller than this share of the frame height
FOCUS_SHRINK = .6      # a body found this much smaller than the box expects is a part of it (an arm):
                       # not trusted, the whole frame is searched again


class FocusBox:
    """The part of the frame where the patient is (pixels x0, y0, x1, y1), or None: whole frame."""

    def __init__(self, enabled=True):
        self.enabled = enabled
        self.box = None
        self.size = None   # the body's size when the box was placed (pixels)

    def reset(self):
        self.box = self.size = None

    @staticmethod
    def _extent(points, width, height, min_visibility=.5):
        seen = [(p.x * width, p.y * height) for p in points if (p.visibility or 0.) >= min_visibility]
        if len(seen) < FOCUS_MIN_POINTS:
            return None
        xs, ys = [x for x, _ in seen], [y for _, y in seen]
        return xs, ys, max(max(xs) - min(xs), max(ys) - min(ys))

    def plausible(self, points, width, height):
        """Whether a body found inside the box is the whole patient, not a piece of them."""
        if self.size is None:
            return True
        extent = self._extent(points, width, height)
        return extent is not None and extent[2] >= FOCUS_SHRINK * self.size

    def update(self, points, width, height, min_visibility=.5):
        if not self.enabled:
            return
        extent = self._extent(points, width, height, min_visibility)
        if extent is None:
            return
        xs, ys, size = extent
        if self.size is not None and size < FOCUS_SHRINK * self.size:
            return  # a piece of the patient: keep the box placed on the whole body
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        size = max(size, .1 * height)
        half = max(size * (.5 + FOCUS_MARGIN), FOCUS_MIN_SIDE * height / 2)
        if self.box is not None:
            x0, y0, x1, y1 = self.box
            bcx, bcy, bhalf = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0) / 2
            if (abs(cx - bcx) < FOCUS_MOVE * bhalf and abs(cy - bcy) < FOCUS_MOVE * bhalf
                    and abs(half - bhalf) < FOCUS_RESIZE * bhalf):
                return  # still well inside: keep the box where it is
        x0, x1 = int(max(0, cx - half)), int(min(width, cx + half))
        y0, y1 = int(max(0, cy - half)), int(min(height, cy + half))
        self.size = size
        # A box nearly as big as the frame gains nothing: look at the whole frame then.
        if (x1 - x0) * (y1 - y0) > .8 * width * height or x1 - x0 < 32 or y1 - y0 < 32:
            self.box = None
        else:
            self.box = (x0, y0, x1, y1)


class PoseDetector:
    """Encapsulates MediaPipe Pose Landmarker for real-time video stream analysis."""

    def __init__(
        self,
        model_path: Optional[Path] = None,
        min_detection_confidence: float = 0.45,
        min_tracking_confidence: float = 0.45,
        running_mode: vision.RunningMode = vision.RunningMode.VIDEO,
        model_variant: str = "full",
        num_poses: int = 1,
        focus: bool = True,
    ):
        """Initialize the PoseDetector.

        Args:
            model_path: Optional explicit .task path; otherwise use model_variant (default full).
            min_detection_confidence: Minimum score for person detector.
            min_tracking_confidence: Minimum score for landmark tracking across video frames.
            running_mode: MediaPipe vision running mode (VIDEO or IMAGE).
        """
        if model_path is None:
            if model_variant not in ("lite", "full", "heavy"):
                raise ValueError("Model variant must be lite, full or heavy")
            model_path = Path(__file__).resolve().parent.parent / "models" / f"pose_landmarker_{model_variant}.task"
        model_path = Path(model_path)

        if not model_path.exists():
            raise FileNotFoundError(
                f"MediaPipe model not found at {model_path}. "
                f"Run 'python models/download_models.py {model_path.name}' first."
            )

        self.model_path = model_path
        self.model_info = {"file": model_path.name, "sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(),
                           "mediapipe_version": mp.__version__}
        self.running_mode = running_mode
        self._last_timestamp_ms = 0
        self.last_world_landmarks: Optional[List[Point3D]] = None
        self.last_poses = []  # every person found in the last frame: [(landmarks, world landmarks)]
        self.choose = None    # optional: picks which person to follow, e.g. src.person_lock.PersonLock
        self.focus = FocusBox(focus)  # once found, look around the patient (see detect)

        base_options = python.BaseOptions(model_asset_path=str(self.model_path))
        options = vision.PoseLandmarkerOptions(
            base_options=base_options,
            running_mode=self.running_mode,
            num_poses=max(1, int(num_poses)),
            min_pose_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
            output_segmentation_masks=False,
        )
        self.landmarker = vision.PoseLandmarker.create_from_options(options)

    def detect(
        self, frame_bgr: np.ndarray, timestamp_ms: Optional[int] = None
    ) -> Optional[List[Point2D]]:
        """Detect pose landmarks in a BGR video frame (33 Point2D in frame coordinates, or None).

        Focus: once the patient is found, the next frames look at a steady box around them
        (FocusBox) instead of the whole room. They are bigger for the model there, which matters
        most side-on, where a body is thin; and a coat or a poster elsewhere cannot take over.
        If the box misses them, the whole frame is searched again at once.
        """
        if frame_bgr is None or frame_bgr.size == 0:
            return None
        height, width = frame_bgr.shape[:2]
        focus = getattr(self, "focus", None) or FocusBox(enabled=False)
        if focus.box is not None:
            x0, y0, x1, y1 = focus.box
            points = self._detect_region(frame_bgr[y0:y1, x0:x1], timestamp_ms, (x0, y0, x1 - x0, y1 - y0, width, height))
            if points is not None and focus.plausible(points, width, height):
                focus.update(points, width, height)
                return points
            focus.reset()
            timestamp_ms = None if timestamp_ms is None else timestamp_ms + 1
        points = self._detect_region(frame_bgr, timestamp_ms, None)
        if points is not None:
            focus.update(points, width, height)
        return points

    def _detect_region(self, image_bgr, timestamp_ms, region):
        """Run the model on `image_bgr`; `region` (x, y, w, h, frame_w, frame_h) maps a crop's
        landmarks back to the whole frame."""
        # Mild contrast boost on dim webcams helps side-profile detection without changing UI output.
        # Hysteresis (on below 85, off above 95) so a room near the threshold does not toggle the
        # boost every other frame, which would make the landmarks jump.
        src_bgr = image_bgr
        luma = float(image_bgr[::8, ::8].mean())
        self._boost = luma < (95.0 if getattr(self, "_boost", False) else 85.0)
        if self._boost:
            ycrcb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2YCrCb)
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            ycrcb[:, :, 0] = clahe.apply(ycrcb[:, :, 0])
            src_bgr = cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2BGR)

        # MediaPipe expects RGB format
        frame_rgb = np.ascontiguousarray(cv2.cvtColor(src_bgr, cv2.COLOR_BGR2RGB))
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb)

        if self.running_mode == vision.RunningMode.VIDEO:
            if timestamp_ms is None:
                self._last_timestamp_ms += 33  # ~30 FPS default fallback increment
                ts = self._last_timestamp_ms
            else:
                # Ensure strictly monotonic timestamps
                ts = max(timestamp_ms, self._last_timestamp_ms + 1)
                self._last_timestamp_ms = ts

            result = self.landmarker.detect_for_video(mp_image, ts)
        else:
            result = self.landmarker.detect(mp_image)

        if not result.pose_landmarks or len(result.pose_landmarks) == 0:
            self.last_world_landmarks, self.last_poses = None, []
            return None

        if region is None:
            def place(lm):
                return float(lm.x), float(lm.y)
        else:
            rx, ry, rw, rh, fw, fh = region

            def place(lm):
                return (rx + float(lm.x) * rw) / fw, (ry + float(lm.y) * rh) / fh

        worlds = getattr(result, "pose_world_landmarks", None) or []
        self.last_poses = []
        for index, person in enumerate(result.pose_landmarks):
            points = []
            for lm in person:
                x, y = place(lm)
                points.append(Point2D(x=x, y=y, visibility=float(getattr(lm, "visibility", 0.0) or 0.0)))
            world = None
            if index < len(worlds) and worlds[index]:
                world = [Point3D(x=float(lm.x), y=float(lm.y), z=float(lm.z),
                                 visibility=float(lm.visibility) if lm.visibility is not None else 0.0)
                         for lm in worlds[index]]
            self.last_poses.append((points, world))
        # Several people: follow the one the lock chooses (the patient); one person: the first.
        choose = getattr(self, "choose", None)
        chosen = choose(self.last_poses) if choose is not None else 0
        if chosen is None:
            self.last_world_landmarks = None
            return None
        points, self.last_world_landmarks = self.last_poses[chosen]
        return points

    @staticmethod
    def get_arm_landmarks(
        landmarks: List[Point2D], arm: str = "right"
    ) -> Tuple[Point2D, Point2D, Point2D, Point2D, Point2D]:
        """Extract the keypoints for the chosen arm.

        Args:
            landmarks: 33 Point2D landmarks.
            arm: 'left' or 'right' (anatomical patient arm).

        Returns:
            Tuple of (shoulder, hip, elbow, wrist, ear).
        """
        arm_lower = arm.lower().strip()
        if arm_lower == "left":
            shoulder = landmarks[PoseLandmarkIndex.LEFT_SHOULDER]
            hip = landmarks[PoseLandmarkIndex.LEFT_HIP]
            elbow = landmarks[PoseLandmarkIndex.LEFT_ELBOW]
            wrist = landmarks[PoseLandmarkIndex.LEFT_WRIST]
            ear = landmarks[PoseLandmarkIndex.LEFT_EAR]
        elif arm_lower == "right":
            shoulder = landmarks[PoseLandmarkIndex.RIGHT_SHOULDER]
            hip = landmarks[PoseLandmarkIndex.RIGHT_HIP]
            elbow = landmarks[PoseLandmarkIndex.RIGHT_ELBOW]
            wrist = landmarks[PoseLandmarkIndex.RIGHT_WRIST]
            ear = landmarks[PoseLandmarkIndex.RIGHT_EAR]
        else:
            raise ValueError(f"Unknown arm selection '{arm}'. Must be 'left' or 'right'.")

        return shoulder, hip, elbow, wrist, ear

    @staticmethod
    def get_drift_landmarks(
        world_landmarks: List[Point3D], arm: str = "right"
    ) -> Tuple[Point3D, Point3D, Point3D, Point3D, Point3D]:
        """Extract the 5 3D landmarks required for anterior drift evaluation.

        Args:
            world_landmarks: 33 Point3D world landmarks in metric units.
            arm: 'left' or 'right'.

        Returns:
            Tuple of (active_shoulder, other_shoulder, active_hip, other_hip, active_elbow).
        """
        arm_lower = arm.lower().strip()
        if arm_lower == "left":
            act_sh = world_landmarks[PoseLandmarkIndex.LEFT_SHOULDER]
            oth_sh = world_landmarks[PoseLandmarkIndex.RIGHT_SHOULDER]
            act_hip = world_landmarks[PoseLandmarkIndex.LEFT_HIP]
            oth_hip = world_landmarks[PoseLandmarkIndex.RIGHT_HIP]
            act_el = world_landmarks[PoseLandmarkIndex.LEFT_ELBOW]
        elif arm_lower == "right":
            act_sh = world_landmarks[PoseLandmarkIndex.RIGHT_SHOULDER]
            oth_sh = world_landmarks[PoseLandmarkIndex.LEFT_SHOULDER]
            act_hip = world_landmarks[PoseLandmarkIndex.RIGHT_HIP]
            oth_hip = world_landmarks[PoseLandmarkIndex.LEFT_HIP]
            act_el = world_landmarks[PoseLandmarkIndex.RIGHT_ELBOW]
        else:
            raise ValueError(f"Unknown arm selection '{arm}'. Must be 'left' or 'right'.")

        return act_sh, oth_sh, act_hip, oth_hip, act_el

    def close(self) -> None:
        """Release underlying MediaPipe landmarker resources."""
        if hasattr(self, "landmarker") and self.landmarker:
            self.landmarker.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
