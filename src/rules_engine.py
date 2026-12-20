"""Rule-based clinical quality engine and French feedback generator.

Evaluates biomechanical thresholds from exercise_config.yaml, providing:
1. Real-time live coaching cues in French during the exercise.
2. Comprehensive per-repetition evaluation ('CORRECT' vs 'A CORRIGER').
3. End-of-session clinical summary metrics and error histograms.
"""

from collections import Counter
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Tuple

from src.config import ExerciseConfig
from src.cues import Cue, text as cue_text
from src.state_machine import ExercisePhase, RepetitionMetrics


class FeedbackLevel(str, Enum):
    """Visual priority level for user feedback cues."""
    INFO = "INFO"          # Neutral status/guidance
    SUCCESS = "SUCCESS"    # Excellent form affirmation
    WARNING = "WARNING"    # Postural compensation or speed alert


@dataclass
class LiveFeedback:
    """Current live cue displayed to the patient in real time.

    `code` (src.cues.Cue) identifies the message; consumers use it instead of the French text.
    """
    message: str
    level: FeedbackLevel
    code: Optional[Cue] = None


def cue_feedback(code: Cue, level: FeedbackLevel = FeedbackLevel.INFO, **values) -> LiveFeedback:
    """A live cue with its screen text taken from src.cues."""
    return LiveFeedback(cue_text(code, **values), level, code)


# Standard diagnostic error categories (used for session histograms and statistics)
ERR_INSUFFICIENT_ROM = "Amplitude insuffisante"
ERR_OVERSHOOT_ROM = "Elevation excessive"
ERR_SHOULDER_SHRUG = "Haussement d'epaule excessif"
ERR_TRUNK_LEAN = "Inclinaison du tronc"
ERR_ELBOW_BENT = "Coude plie"
ERR_ANTERIOR_DRIFT = "Bras projete vers l'avant (hors plan)"
ERR_ARMS_UNEVEN = "Bras a des hauteurs differentes"
ERR_JERKY_MOVEMENT = "Mouvement saccade (manque de fluidite)"
ERR_FAST_CONCENTRIC = "Montee trop rapide"
ERR_SHORT_HOLD = "Maintien trop court"
ERR_FAST_ECCENTRIC = "Descente trop rapide"


@dataclass
class ClinicalError:
    """Represents a specific flagged compensation or execution defect."""
    category: str
    detail: str


@dataclass
class RepetitionEvaluation:
    """Diagnostic evaluation for one completed repetition."""
    rep_index: int
    arm: str
    is_correct: bool
    status_label: str       # 'CORRECT' or 'A CORRIGER'
    reasons: List[str]      # User-facing French explanation details
    errors: List[ClinicalError] = field(default_factory=list)
    metrics: Optional[RepetitionMetrics] = None


class SessionSummary:
    """Aggregates session statistics and error frequency distributions."""

    def __init__(self):
        self.evaluations: List[RepetitionEvaluation] = []
        self.error_counter: Counter = Counter()
        self.interrupted_attempts = 0

    def record(self, eval_result: RepetitionEvaluation) -> None:
        """Record a completed repetition evaluation and aggregate error categories."""
        self.evaluations.append(eval_result)
        for err in eval_result.errors:
            self.error_counter[err.category] += 1

    @property
    def total_repetitions(self) -> int:
        return len(self.evaluations)

    @property
    def correct_repetitions(self) -> int:
        return sum(1 for e in self.evaluations if e.is_correct)

    @property
    def assessed_repetitions(self) -> int:
        return sum(e.status_label != "INDETERMINE" for e in self.evaluations)

    @property
    def success_rate_percent(self) -> float:
        if self.assessed_repetitions == 0:
            return 0.0
        return (self.correct_repetitions / self.assessed_repetitions) * 100.0

    def get_most_frequent_errors(self, top_n: int = 5) -> List[Tuple[str, int]]:
        """Return the top most frequent error categories with occurrence counts."""
        return self.error_counter.most_common(top_n)

    def reset(self) -> None:
        """Reset all session history."""
        self.evaluations.clear()
        self.error_counter.clear()
        self.interrupted_attempts = 0


class RulesEngine:
    """Biomechanical quality evaluator based on configurable clinical thresholds."""

    def __init__(self, config: Optional[ExerciseConfig] = None, progressive_rom: bool = False):
        """Initialize RulesEngine with typed thresholds."""
        self.config = config if config is not None else ExerciseConfig.from_yaml()
        self.progressive_rom = progressive_rom
        self.session = SessionSummary()

    def evaluate_live_frame(
        self,
        current_angle: Optional[float],
        current_lean: Optional[float],
        current_shrug: Optional[float],
        current_elbow: Optional[float],
        current_phase: ExercisePhase,
        current_drift: Optional[float] = None,
    ) -> LiveFeedback:
        """Generate real-time live French feedback cue for the current video frame.

        Prioritizes postural safety corrections before coaching speed or range.
        """
        if current_angle is None:
            return cue_feedback(Cue.FACE_CAMERA)

        # 1. Postural Compensation Checks (Highest Priority)
        if current_shrug is not None and current_shrug > self.config.compensation.max_shrug_ratio:
            return cue_feedback(Cue.KEEP_SHOULDER_LOW, FeedbackLevel.WARNING)

        if current_lean is not None and current_lean > self.config.compensation.max_trunk_lean_deg:
            return cue_feedback(Cue.KEEP_TRUNK_STRAIGHT, FeedbackLevel.WARNING)

        if current_elbow is not None and current_elbow < self.config.compensation.min_elbow_angle_deg:
            return cue_feedback(Cue.KEEP_ARM_STRAIGHT, FeedbackLevel.WARNING)

        if current_drift is not None and current_drift > self.config.compensation.max_anterior_drift_deg:
            return cue_feedback(Cue.KEEP_ARM_IN_PLANE, FeedbackLevel.WARNING)

        # 2. Phase-Specific Real-time Guidance
        if current_phase == ExercisePhase.REST:
            return cue_feedback(Cue.READY_RAISE)

        elif current_phase == ExercisePhase.RISING:
            if self.progressive_rom:
                return cue_feedback(Cue.RISE_SLOWLY)
            if current_angle < self.config.abduction.target_min_deg - 10.0:
                return cue_feedback(Cue.RISE_SLOWLY)
            else:
                return cue_feedback(Cue.ALMOST_TARGET)

        elif current_phase == ExercisePhase.HOLD:
            if not self.progressive_rom and current_angle > self.config.abduction.overshoot_warn_deg:
                return cue_feedback(Cue.LOWER_A_LITTLE, FeedbackLevel.WARNING)
            return cue_feedback(Cue.HOLD_TARGET)

        elif current_phase == ExercisePhase.LOWERING:
            return cue_feedback(Cue.CONTROL_DESCENT)

        return cue_feedback(Cue.CONTINUE)

    def evaluate_repetition(self, rep: RepetitionMetrics) -> RepetitionEvaluation:
        """Perform comprehensive clinical check on a finished repetition.

        Returns an evaluation with French reasons for any flagged compensations.
        """
        errors: List[ClinicalError] = []

        # 1. Target Range of Motion Check (fixed clinical target only; progressive ROM records peak)
        if not self.progressive_rom:
            if not rep.target_reached or rep.peak_abduction_deg < self.config.abduction.target_min_deg:
                errors.append(ClinicalError(
                    category=ERR_INSUFFICIENT_ROM,
                    detail=f"Amplitude insuffisante : {rep.peak_abduction_deg:.1f} deg (cible : >={self.config.abduction.target_min_deg:.0f} deg)",
                ))
            elif rep.peak_abduction_deg > self.config.abduction.target_max_deg:
                errors.append(ClinicalError(
                    category=ERR_OVERSHOOT_ROM,
                    detail=f"Elevation hors cible : {rep.peak_abduction_deg:.1f} deg (cible max : {self.config.abduction.target_max_deg:.0f} deg)",
                ))

        # 2. Shoulder Shrug Compensation
        if rep.max_shrug_ratio > self.config.compensation.max_shrug_ratio:
            errors.append(ClinicalError(
                category=ERR_SHOULDER_SHRUG,
                detail=f"Haussement d'epaule excessif ({rep.max_shrug_ratio * 100:.1f}% > {self.config.compensation.max_shrug_ratio * 100:.0f}%)",
            ))

        # 3. Lateral Trunk Lean Compensation
        if rep.max_trunk_lean_deg > self.config.compensation.max_trunk_lean_deg:
            errors.append(ClinicalError(
                category=ERR_TRUNK_LEAN,
                detail=f"Inclinaison du tronc excessive ({rep.max_trunk_lean_deg:.1f} deg > {self.config.compensation.max_trunk_lean_deg:.0f} deg)",
            ))

        # 4. Elbow Flexion Compensation (only when wrist was observed)
        if getattr(rep, "elbow_measured", True) and rep.min_elbow_angle_deg < self.config.compensation.min_elbow_angle_deg:
            errors.append(ClinicalError(
                category=ERR_ELBOW_BENT,
                detail=f"Coude plie pendant le geste ({rep.min_elbow_angle_deg:.1f} deg < {self.config.compensation.min_elbow_angle_deg:.0f} deg)",
            ))

        # 5. Out-of-Plane Forward Drift Compensation
        if rep.max_drift_deg is not None and rep.max_drift_deg > self.config.compensation.max_anterior_drift_deg:
            errors.append(ClinicalError(
                category=ERR_ANTERIOR_DRIFT,
                detail=f"Bras projete vers l'avant ({rep.max_drift_deg:.1f} deg > {self.config.compensation.max_anterior_drift_deg:.0f} deg)",
            ))

        # 5b. Both arms together: the two arms at different heights
        if rep.max_asymmetry_deg is not None and rep.max_asymmetry_deg > self.config.compensation.max_asymmetry_deg:
            errors.append(ClinicalError(
                category=ERR_ARMS_UNEVEN,
                detail=f"Bras a des hauteurs differentes ({rep.max_asymmetry_deg:.1f} deg d'ecart > {self.config.compensation.max_asymmetry_deg:.0f} deg)",
            ))

        # 6. Motor Control Fluidity (Smoothness / Normalized Jerk)
        if (self.config.compensation.evaluate_fluidity and rep.fluidity_score_pct is not None
                and rep.fluidity_score_pct < self.config.compensation.min_fluidity_pct):
            errors.append(ClinicalError(
                category=ERR_JERKY_MOVEMENT,
                detail=f"Mouvement saccade ({rep.fluidity_score_pct:.1f}% < {self.config.compensation.min_fluidity_pct:.0f}%)",
            ))

        # 7. Timing / Speed Controls (scale with active excursion above rest so low-ROM and wider profiles validate cleanly)
        excursion = max(0.0, rep.peak_abduction_deg - self.config.abduction.rest_threshold_deg)
        speed_scale = min(1.0, max(0.20, excursion / 55.0)) if self.progressive_rom else 1.0
        min_rise = self.config.timing.min_concentric_time_sec * speed_scale
        min_desc = self.config.timing.min_eccentric_time_sec * speed_scale
        if rep.concentric_duration_sec < min_rise:
            errors.append(ClinicalError(
                category=ERR_FAST_CONCENTRIC,
                detail=f"Montee trop rapide ({rep.concentric_duration_sec:.1f}s < {min_rise:.1f}s)",
            ))

        if rep.hold_duration_sec < self.config.timing.min_hold_time_sec:
            errors.append(ClinicalError(
                category=ERR_SHORT_HOLD,
                detail=f"Maintien au sommet trop bref ({rep.hold_duration_sec:.1f}s < {self.config.timing.min_hold_time_sec:.1f}s)",
            ))

        if rep.eccentric_duration_sec < min_desc:
            errors.append(ClinicalError(
                category=ERR_FAST_ECCENTRIC,
                detail=f"Descente trop rapide ({rep.eccentric_duration_sec:.1f}s < {min_desc:.1f}s)",
            ))

        is_correct = not errors and not rep.missing_metrics
        status_label = "INDETERMINE" if rep.missing_metrics else ("CORRECT" if is_correct else "A CORRIGER")
        reasons = [err.detail for err in errors]
        if rep.missing_metrics:
            reasons.insert(0, "Evaluation incomplete : " + ", ".join(rep.missing_metrics))

        result = RepetitionEvaluation(
            rep_index=rep.rep_index,
            arm=rep.arm,
            is_correct=is_correct,
            status_label=status_label,
            reasons=reasons,
            errors=errors,
            metrics=rep,
        )

        # Record into session summary
        self.session.record(result)
        return result
