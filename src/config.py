"""Typed configuration loader for exercise thresholds and signal filtering."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import math
import yaml


@dataclass
class AbductionThresholds:
    rest_threshold_deg: float = 25.0
    rising_start_deg: float = 32.0
    target_min_deg: float = 80.0
    target_max_deg: float = 100.0
    overshoot_warn_deg: float = 110.0


@dataclass
class CompensationThresholds:
    max_trunk_lean_deg: float = 10.0
    max_shrug_ratio: float = 0.12
    min_elbow_angle_deg: float = 155.0
    max_anterior_drift_deg: float = 25.0
    max_asymmetry_deg: float = 15.0  # both-arm exercises: difference between the arms
    min_fluidity_pct: float = 60.0
    evaluate_fluidity: bool = False  # Experimental proxy; not a validated quality criterion.


@dataclass
class TimingThresholds:
    min_concentric_time_sec: float = 1.0
    max_concentric_time_sec: float = 4.5
    min_hold_time_sec: float = 0.5
    min_eccentric_time_sec: float = 1.0
    max_eccentric_time_sec: float = 4.5


@dataclass
class FilteringConfig:
    ema_alpha: float = 0.35
    min_landmark_visibility: float = 0.60
    tracking_reset_sec: float = 0.75
    max_turn_depth_ratio: float = 0.40  # shoulders' depth gap / their distance: above, the body is turned (~24 deg)
    min_facing_ratio: float = 0.85      # shoulder width / torso height vs calibration: below, turned (~32 deg)


@dataclass
class CalibrationConfig:
    duration_sec: float = 3.0
    max_variance_ratio: float = 0.05


@dataclass
class SafetyConfig:
    """Gentle stop rules (Phase 4.3). The longest session is in the physio's plan."""
    fatigue_drop_deg: float = 15.0      # last reps peak this much lower than the first ones: suggest a break
    fatigue_window_reps: int = 3        # how many first and last reps are compared
    compensation_streak: int = 3        # this many reps in a row with compensations: suggest a break
    fatigue_cooldown_sec: float = 180.0 # at most one break suggestion per this many seconds
    max_pain_stops: int = 2             # "It hurts" this many times in one session ends it


@dataclass
class PerformanceConfig:
    pose_thread: bool = True      # camera and pose model in their own thread (the screen keeps its pace)
    auto_lite_fps: float = 15.0   # below this pose rate with the full model, switch to lite (0 = never)


@dataclass
class CameraConfig:
    index: int = 0
    width: int = 1280
    height: int = 720
    fps: int = 30
    zoom: Optional[float] = None  # Device-native units; None leaves the camera unchanged.


@dataclass
class PoseConfig:
    model: str = "full"
    num_poses: int = 2   # 2: find a second person so the app can keep following the patient; 1: faster
    side_model: str = "heavy"  # side-on exercises (flexion): heavy finds a body in profile far better


@dataclass
class AudioConfig:
    backend: str = "auto"  # Local Piper first, then a French Windows voice only; "edge" uses HD neural voices.
    voice: str = "fr_FR-tom-medium"  # male base voice of Willy's cartoon voice
    voice_en: str = "en_US-ryan-medium"  # English base voice (the approved sample's voice)
    edge_voice: str = "fr-FR-EloiseNeural"
    edge_voice_en: str = "en-US-AnaNeural"
    length_scale: float = 1.30
    volume: float = 0.85
    speech_rate: int = 130
    min_interval_sec: float = 8.0
    repeat_cooldown_sec: float = 40.0
    guidance_mode: str = "essential"
    warning_persistence_sec: float = 1.5
    announce_every_reps: int = 5
    willy_pitch: float = 1.45  # Willy's cartoon voice (the approved "Cartoon buddy"); 1 = natural voice


@dataclass
class ExerciseConfig:
    abduction: AbductionThresholds
    compensation: CompensationThresholds
    timing: TimingThresholds
    filtering: FilteringConfig
    calibration: CalibrationConfig
    camera: CameraConfig = field(default_factory=CameraConfig)
    pose: PoseConfig = field(default_factory=PoseConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    safety: SafetyConfig = field(default_factory=SafetyConfig)
    performance: PerformanceConfig = field(default_factory=PerformanceConfig)

    def __post_init__(self):
        # Dataclasses used by pure rule tests may omit camera-only settings.
        groups = (self.abduction, self.compensation, self.timing, self.filtering, self.calibration)
        for group in groups:
            if group is not None:
                for value in vars(group).values():
                    if isinstance(value, (int, float)) and not math.isfinite(value):
                        raise ValueError("Configuration values must be finite")
        a = self.abduction
        if not 0 <= a.rest_threshold_deg < a.rising_start_deg < a.target_min_deg <= a.target_max_deg <= a.overshoot_warn_deg <= 180:
            raise ValueError("Expected rest < rising < target min <= target max <= overshoot <= 180")
        c = self.compensation
        if not (0 < c.max_trunk_lean_deg <= 90 and 0 < c.max_shrug_ratio <= 1
                and 0 < c.min_elbow_angle_deg <= 180 and 0 < c.max_anterior_drift_deg <= 90
                and 0 < c.max_asymmetry_deg <= 90
                and 0 <= c.min_fluidity_pct <= 100):
            raise ValueError("Invalid compensation thresholds")
        t = self.timing
        if not (0 < t.min_concentric_time_sec <= t.max_concentric_time_sec
                and 0 < t.min_eccentric_time_sec <= t.max_eccentric_time_sec and t.min_hold_time_sec >= 0):
            raise ValueError("Invalid phase durations")
        if self.filtering is not None:
            f = self.filtering
            if not (0 < f.ema_alpha <= 1 and 0 <= f.min_landmark_visibility <= 1 and f.tracking_reset_sec > 0
                    and 0 < f.max_turn_depth_ratio <= 1 and 0 < f.min_facing_ratio <= 1):
                raise ValueError("Invalid filtering settings")
        if self.calibration is not None and (self.calibration.duration_sec <= 0 or self.calibration.max_variance_ratio <= 0):
            raise ValueError("Invalid calibration settings")
        if self.pose.num_poses not in (1, 2, 3):
            raise ValueError("pose.num_poses must be 1, 2 or 3")
        if self.pose.model not in ("lite", "full", "heavy") or self.pose.side_model not in ("lite", "full", "heavy"):
            raise ValueError("Pose model must be lite, full or heavy")
        audio = self.audio
        import re
        if (audio.backend not in ("auto", "edge", "piper", "system")
                or not re.fullmatch(r"fr_FR-[a-zA-Z0-9_]+-(?:low|medium|high)", audio.voice)
                or not re.fullmatch(r"en_(?:US|GB)-[a-zA-Z0-9_]+-(?:x_low|low|medium|high)", audio.voice_en)
                or not re.fullmatch(r"[a-z]{2}-[A-Z]{2}-[A-Za-z0-9]+", audio.edge_voice)
                or not re.fullmatch(r"[a-z]{2}-[A-Z]{2}-[A-Za-z0-9]+", audio.edge_voice_en)
                or audio.guidance_mode not in ("essential", "complete")
                or any(not math.isfinite(v) for v in (audio.length_scale, audio.volume, audio.speech_rate, audio.min_interval_sec, audio.repeat_cooldown_sec, audio.warning_persistence_sec))
                or not .5 <= audio.length_scale <= 2 or not 0 <= audio.volume <= 1
                or not 80 <= audio.speech_rate <= 250 or audio.min_interval_sec < 0 or audio.repeat_cooldown_sec < 0
                or audio.warning_persistence_sec < 0 or not isinstance(audio.announce_every_reps, int)
                or isinstance(audio.announce_every_reps, bool) or audio.announce_every_reps < 1
                or not math.isfinite(audio.willy_pitch) or not 1 <= audio.willy_pitch <= 1.6):
            raise ValueError("Invalid French audio settings")
        safety = self.safety
        if not (0 < safety.fatigue_drop_deg <= 90 and 1 <= safety.fatigue_window_reps <= 10
                and 1 <= safety.compensation_streak <= 20 and safety.fatigue_cooldown_sec >= 0
                and 1 <= safety.max_pain_stops <= 5):
            raise ValueError("Invalid safety settings")
        camera = self.camera
        if (any(not isinstance(v, int) or isinstance(v, bool) for v in (camera.index, camera.width, camera.height, camera.fps))
                or camera.index < 0 or min(camera.width, camera.height, camera.fps) <= 0
                or (camera.zoom is not None and (not math.isfinite(camera.zoom) or camera.zoom < 0))):
            raise ValueError("Invalid camera settings")

    @classmethod
    def from_yaml(cls, path: Optional[Path] = None) -> "ExerciseConfig":
        """Load and validate prototype settings; missing files are explicit errors."""
        if path is None:
            path = Path(__file__).resolve().parent.parent / "config" / "exercise_config.yaml"

        if not path.exists():
            raise FileNotFoundError(f"Exercise configuration not found: {path}")

        with open(path, "r", encoding="utf-8") as f:
            raw = yaml.safe_load(f) or {}

        thresh = raw.get("thresholds", {})
        abd = thresh.get("abduction", {})
        comp = thresh.get("compensation", {})
        tim = thresh.get("timing", {})
        filt = raw.get("filtering", {})
        calib = raw.get("calibration", {})
        camera = raw.get("camera", {})
        audio = raw.get("audio", {})

        return cls(
            audio=AudioConfig(**audio),
            camera=CameraConfig(index=camera.get("index", 0), width=camera.get("width", 1280),
                height=camera.get("height", 720), fps=camera.get("fps", 30), zoom=camera.get("zoom")),
            pose=PoseConfig(model=raw.get("pose", {}).get("model", "full"),
                            num_poses=int(raw.get("pose", {}).get("num_poses", 2)),
                            side_model=raw.get("pose", {}).get("side_model", "heavy")),
            abduction=AbductionThresholds(
                rest_threshold_deg=float(abd.get("rest_threshold_deg", 25.0)),
                rising_start_deg=float(abd.get("rising_start_deg", 32.0)),
                target_min_deg=float(abd.get("target_min_deg", 80.0)),
                target_max_deg=float(abd.get("target_max_deg", 100.0)),
                overshoot_warn_deg=float(abd.get("overshoot_warn_deg", 110.0)),
            ),
            compensation=CompensationThresholds(
                max_trunk_lean_deg=float(comp.get("max_trunk_lean_deg", 10.0)),
                max_shrug_ratio=float(comp.get("max_shrug_ratio", 0.12)),
                min_elbow_angle_deg=float(comp.get("min_elbow_angle_deg", 155.0)),
                max_anterior_drift_deg=float(comp.get("max_anterior_drift_deg", 25.0)),
                max_asymmetry_deg=float(comp.get("max_asymmetry_deg", 15.0)),
                min_fluidity_pct=float(comp.get("min_fluidity_pct", 60.0)),
                evaluate_fluidity=comp.get("evaluate_fluidity", False) is True,
            ),
            timing=TimingThresholds(
                min_concentric_time_sec=float(tim.get("min_concentric_time_sec", 1.0)),
                max_concentric_time_sec=float(tim.get("max_concentric_time_sec", 4.5)),
                min_hold_time_sec=float(tim.get("min_hold_time_sec", 0.5)),
                min_eccentric_time_sec=float(tim.get("min_eccentric_time_sec", 1.0)),
                max_eccentric_time_sec=float(tim.get("max_eccentric_time_sec", 4.5)),
            ),
            filtering=FilteringConfig(
                ema_alpha=float(filt.get("ema_alpha", 0.35)),
                min_landmark_visibility=float(filt.get("min_landmark_visibility", 0.60)),
                tracking_reset_sec=float(filt.get("tracking_reset_sec", 0.75)),
                max_turn_depth_ratio=float(filt.get("max_turn_depth_ratio", 0.40)),
                min_facing_ratio=float(filt.get("min_facing_ratio", 0.85)),
            ),
            calibration=CalibrationConfig(
                duration_sec=float(calib.get("duration_sec", 3.0)),
                max_variance_ratio=float(calib.get("max_variance_ratio", 0.05)),
            ),
            safety=SafetyConfig(**{k: v for k, v in (raw.get("safety") or {}).items()
                                   if k in SafetyConfig.__dataclass_fields__}),
            performance=PerformanceConfig(**{k: v for k, v in (raw.get("performance") or {}).items()
                                             if k in PerformanceConfig.__dataclass_fields__}),
        )
