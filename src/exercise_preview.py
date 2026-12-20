"""Guided multi-exercise program state and 3D movement preview screen."""
from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace

import cv2
import numpy as np
from PIL import Image

from src.dashboard import CANVAS_SIZE, MUTED, TEAL, TEXT, _Painter, draw_brand_badge
from src.exercises import get_exercise
from src.home_screen import _background
from src.i18n import tr
from src.silhouette import (
    current_body,
    demonstration_angle,
    draw_silhouette,
    side_facing,
    use_body,
)
from src.state_machine import ExercisePhase
from src.willy import exercise_screen_side
from src.willy_overlay import draw_button
from src.window_viewport import canvas_viewport

DEFAULT_EXERCISES = ("abduction", "flexion")
DEFAULT_REPS = 5
MIN_REPS = 1
MAX_REPS = 20

_PREVIEW_INFO = {
    "abduction": {
        "line_id": "P1.01",
        "view": "Vue de face · Assis ou debout",
        "bullets": (
            "Gardez la tête, les épaules et le coude visibles à l'écran.",
            "Levez le bras sur le côté jusque dans la zone verte, maintenez, puis redescendez.",
        ),
    },
    "both_arms": {
        "line_id": "P1.02",
        "view": "Vue de face · Les deux bras",
        "bullets": (
            "Placez vos deux épaules et vos deux coudes dans l'image.",
            "Montez les deux bras ensemble à la même hauteur jusque dans les zones vertes.",
        ),
    },
    "flexion": {
        "line_id": "P1.03",
        "view": "Profil · Épaule DROITE vers la caméra",
        "bullets": (
            "Épaule DROITE face caméra (regardez à gauche), assis ou debout.",
            "Gardez épaule, coude et tête visibles ; levez devant dans la zone verte.",
        ),
    },
}


def _preview_copy(exercise_id: str, arm: str) -> dict:
    """Return display copy for a preview card, customizing side-on direction by active arm."""
    if exercise_id != "flexion":
        return _PREVIEW_INFO.get(exercise_id, _PREVIEW_INFO["abduction"])
    if arm == "left":
        return {
            "line_id": "P1.03",
            "view": "Profil · Épaule GAUCHE vers la caméra",
            "bullets": (
                "Épaule GAUCHE face caméra (regardez à droite), assis ou debout.",
                "Gardez épaule, coude et tête visibles ; levez devant dans la zone verte.",
            ),
        }
    return _PREVIEW_INFO["flexion"]


@dataclass
class GuidedProgram:
    """Tracks the ordered exercise sequence and per-exercise target reps."""

    exercises: list[str] = field(default_factory=lambda: list(DEFAULT_EXERCISES))
    index: int = 0
    reps_per_exercise: int = DEFAULT_REPS
    between_exercises: bool = False
    pain_before: int | None = None

    @property
    def total(self) -> int:
        return len(self.exercises)

    @property
    def current_id(self) -> str:
        return self.exercises[self.index]

    @property
    def has_next(self) -> bool:
        return self.index + 1 < len(self.exercises)

    @property
    def include_both_arms(self) -> bool:
        return "both_arms" in self.exercises

    def step_reps(self, delta: int) -> int:
        self.reps_per_exercise = min(MAX_REPS, max(MIN_REPS, self.reps_per_exercise + delta))
        return self.reps_per_exercise

    def toggle_both_arms(self) -> bool:
        """Toggle optional Both Arms sideways cleanly between Exercise 1 and Flexion."""
        if "both_arms" in self.exercises:
            if len(self.exercises) > 1:
                current = self.current_id
                self.exercises = [e for e in self.exercises if e != "both_arms"]
                if current == "both_arms":
                    self.index = min(self.index, len(self.exercises) - 1)
                else:
                    self.index = self.exercises.index(current)
            return False
        current = self.current_id
        insert_at = min(1, len(self.exercises))
        self.exercises = self.exercises[:insert_at] + ["both_arms"] + self.exercises[insert_at:]
        self.index = self.exercises.index(current)
        return True

    def advance(self) -> bool:
        """Move to the next exercise in the sequence; False when none left."""
        if not self.has_next:
            return False
        self.index += 1
        self.between_exercises = True
        return True


def _demo_phase(elapsed: float, hold: float = 1.0) -> tuple[str, ExercisePhase]:
    t = max(0., elapsed) % (6.5 + max(.5, hold))
    if t < 1.5:
        return "01 Repos", ExercisePhase.REST
    if t < 4.0:
        return "02 Lever", ExercisePhase.RISING
    if t < 4.0 + max(.5, hold):
        return "03 Maintenir", ExercisePhase.HOLD
    return "04 Redescendre", ExercisePhase.LOWERING


def render_3d_stage(width: int, height: int, exercise_id: str, elapsed: float, *,
                    arm: str = "right", body_name: str | None = None,
                    target_range: tuple[float, float] = (80., 100.),
                    hold: float = 1.0, language: str = "fr",
                    previous_best: float | None = None, progressive_rom: bool = True,
                    seated: bool = False) -> np.ndarray:
    """Render an animated 3D MakeHuman demonstration frame with target slice & curved guide."""
    if body_name:
        use_body(body_name)
    exercise = get_exercise(exercise_id)
    # Dark teal studio backdrop so blue and pink 3D figures stand out cleanly.
    stage = np.zeros((height, width, 3), dtype=np.uint8)
    stage[:] = (42, 34, 26)  # BGR
    target_mid = (min(125., previous_best + 5.) if previous_best is not None else 90.) if progressive_rom else (target_range[0] + target_range[1]) / 2.
    angle = demonstration_angle(elapsed, target_mid, hold)
    side = side_facing(arm, True) if exercise.side_view else exercise_screen_side("both" if exercise.both_arms else arm, True)
    draw_silhouette(
        stage,
        angle,
        side,
        alignment=(True, ""),
        opacity=0.46,
        side_view=exercise.side_view,
        target_range=target_range,
        show_guides=True,
        patient_angle=angle,
        ghost_angle=target_mid,
        lang=language,
        progressive_rom=progressive_rom,
        previous_best=previous_best,
        seated=seated,
    )
    return stage


def render_preview(program: GuidedProgram, profile, config, guide=None,
                   output_size: tuple[int, int] | None = None,
                   language: str = "fr", elapsed: float = 0.,
                   speaking: bool = False, previous_best: float | None = None,
                   progressive_rom: bool = True) -> tuple[np.ndarray, list]:
    """Full-screen Exercise Preview with animated 3D demonstration, rep selector, and Start button."""
    width, height = output_size or CANVAS_SIZE
    if width <= 0 or height <= 0:
        width, height = CANVAS_SIZE
    canvas = _background(width, height)
    p = _Painter(canvas, canvas_viewport(CANVAS_SIZE, width, height), language)
    exercise = get_exercise(program.current_id)
    ex_cfg = exercise.apply(config)
    target_range = (ex_cfg.abduction.target_min_deg, ex_cfg.abduction.target_max_deg)
    arm = profile.arm if profile.arm in ("left", "right") else "right"
    info = _preview_copy(exercise.id, arm)
    hold = ex_cfg.timing.min_hold_time_sec

    p.rect((0, 0, 1280, 96), fill=(255, 255, 255))
    p.rule(0, 96, 1280, 96, (214, 224, 228))
    draw_brand_badge(p, 48, 24)
    p.text((94, 20), "mouvement", 28 / p.text_scale)
    if program.between_exercises and program.index > 0:
        header_tag = f"EXERCICE {program.index} TERMINÉ ! · PROCHAIN : {program.index + 1}/{program.total}"
        if language == "en":
            header_tag = f"EXERCISE {program.index} DONE! · NEXT: {program.index + 1}/{program.total}"
    else:
        header_tag = f"PROGRAMME GUIDÉ · EXERCICE {program.index + 1}/{program.total}"
        if language == "en":
            header_tag = f"GUIDED PROGRAM · EXERCISE {program.index + 1}/{program.total}"
    p.text((96, 62), header_tag, 14, TEAL, True)

    hit_boxes = []
    # Top-right controls: silhouette sex 1-click toggle & language switcher.
    if profile.silhouette_body:
        use_body(profile.silhouette_body)
    sex_label = "Femme (Rose)" if current_body() == "makehuman-female" else "Homme (Bleu)"
    sex_box = (836, 26, 1044, 72)
    draw_button(p, sex_box, sex_label, primary=False, size=16)
    hit_boxes.append(("silhouette_sex", sex_box))
    lang_box = (1060, 26, 1232, 72)
    draw_button(p, lang_box, "Français" if language == "en" else "English", primary=False, size=16)
    hit_boxes.append(("language", lang_box))

    # Left card: live animated 3D human model performing the movement.
    sx0, sy0, sx1, sy1 = 48, 106, 628, 704
    p.rect((sx0, sy0, sx1, sy1), fill=(26, 34, 42), outline=(190, 204, 202), radius=18)
    stage_box = p.box((sx0 + 12, sy0 + 48, sx1 - 12, sy1 - 56))
    sw, sh = max(64, stage_box[2] - stage_box[0]), max(64, stage_box[3] - stage_box[1])
    demo_bgr = render_3d_stage(
        sw, sh, exercise.id, elapsed,
        arm=arm, body_name=profile.silhouette_body,
        target_range=target_range, hold=hold, language=language,
        previous_best=previous_best, progressive_rom=progressive_rom,
    )
    canvas.paste(Image.fromarray(cv2.cvtColor(demo_bgr, cv2.COLOR_BGR2RGB)), (stage_box[0], stage_box[1]))
    p.text((sx0 + 22, sy0 + 16), tr(info["view"], language), 14, (200, 224, 218), True)
    phase_lbl, _ = _demo_phase(elapsed, hold)
    p.text((sx0 + 22, sy1 - 40), f"Démonstration 3D · {tr(phase_lbl, language)}", 15, (236, 246, 244), True)
    angle_now = round(demonstration_angle(elapsed, (target_range[0] + target_range[1]) / 2., hold))
    p.right((sx1 - 22, sy1 - 40), f"{angle_now}°", 16, (128, 232, 206), True)

    # Right card: instructions, rep chooser (default 5), arm/both toggle, and Willy.
    rx0, ry0, rx1, ry1 = 656, 106, 1232, 704
    p.rect((rx0, ry0, rx1, ry1), fill=(255, 255, 255), outline=(210, 216, 220), radius=18)
    y = p.wrap((rx0 + 28, ry0 + 24), exercise.name(language), 520, 28, TEXT, True, max_lines=2) + 14
    for bullet in info["bullets"]:
        y = p.wrap((rx0 + 28, y), f"• {tr(bullet, language)}", 520, 15, MUTED, max_lines=3) + 10

    best_msg = (
        f"Record précédent : {previous_best:.0f}° · Objectif : aller un peu plus haut"
        if previous_best is not None
        else "Première séance · Maintenez 1 s à votre maximum pour l'enregistrer"
    )
    p.rect((rx0 + 24, y, rx1 - 24, y + 36), fill=(235, 246, 243), outline=(176, 214, 206), radius=10)
    p.text((rx0 + 38, y + 9), best_msg, 13, TEAL, True)
    y += 42

    # Repetitions selector card inside the right column.
    rep_top = max(y + 4, ry0 + 226)
    p.rect((rx0 + 24, rep_top, rx1 - 24, rep_top + 114), fill=(244, 248, 247), outline=(206, 218, 215), radius=14)
    p.text((rx0 + 42, rep_top + 14), "Répétitions à faire", 14, MUTED, True)
    minus_box = (rx0 + 42, rep_top + 46, rx0 + 104, rep_top + 96)
    plus_box = (rx0 + 206, rep_top + 46, rx0 + 268, rep_top + 96)
    draw_button(p, minus_box, "−", primary=False, size=22)
    draw_button(p, plus_box, "+", primary=False, size=22)
    hit_boxes.extend([("preview_reps:-", minus_box), ("preview_reps:+", plus_box)])
    rep_txt = str(program.reps_per_exercise)
    rw = p.draw.textlength(rep_txt, font=p.font(32, True)) / p.sx
    p.text((rx0 + 155 - rw / 2, rep_top + 50), rep_txt, 32, TEXT, True)

    if not exercise.both_arms:
        arm_label = "Bras : Droit" if arm == "right" else "Bras : Gauche"
        arm_box = (rx0 + 300, rep_top + 46, rx1 - 42, rep_top + 96)
        draw_button(p, arm_box, arm_label, primary=False, size=16)
        hit_boxes.append(("preview_arm", arm_box))

    # Optional "Include Both arms" toggle pill below the rep selector.
    both_top = rep_top + 128
    both_label = (
        "✓ Inclure « Les deux bras »" if program.include_both_arms
        else "+ Ajouter « Les deux bras »"
    )
    both_box = (rx0 + 24, both_top, rx1 - 24, both_top + 48)
    draw_button(p, both_box, both_label, primary=False, size=16)
    hit_boxes.append(("preview_both", both_box))

    # Willy helper sprite + target hint at bottom-right of the card.
    if guide is not None:
        state = SimpleNamespace(status="READY", metrics={}, phase=None, cue=None)
        guide.point_side = guide.glance_side = "L"
        guide.point_at(None, (rx1 - 150, ry1 - 165, rx1 - 20, ry1 - 10))
        guide.update(state, "ready", SimpleNamespace(arm=arm), speaking=speaking)
        wx1, wy1, wx2, wy2 = p.box((rx1 - 150, ry1 - 165, rx1 - 20, ry1 - 10))
        sprite = guide.render(wx2 - wx1, wy2 - wy1)
        canvas.paste(Image.fromarray(sprite, "RGBA"), (wx1, wy1), Image.fromarray(sprite[..., 3]))
    hint = (
        "Regardez le modèle 3D, choisissez vos répétitions puis cliquez sur « J'ai compris »."
        if not program.between_exercises
        else f"Bravo pour l'exercice {program.index} ! Prêt pour celui-ci ?"
    )
    p.wrap((rx0 + 28, both_top + 66), hint, 360, 15, TEXT, max_lines=3)

    # Bottom action bar.
    start_label = "J'ai compris — Commencer" if not program.between_exercises else "Prêt — Exercice suivant"
    start_box = (48, 730, 420, 792)
    draw_button(p, start_box, start_label, primary=True, size=20)
    hit_boxes.append(("preview_start", start_box))

    if program.has_next:
        skip_box = (444, 730, 680, 792)
        draw_button(p, skip_box, "Passer cet exercice", primary=False, size=18)
        hit_boxes.append(("preview_skip", skip_box))

    back_action = "preview_finish" if program.between_exercises else "preview_cancel"
    back_label = "Terminer la séance" if program.between_exercises else "Retour"
    back_box = (960, 730, 1232, 792)
    draw_button(p, back_box, back_label, primary=False, size=18)
    hit_boxes.append((back_action, back_box))

    p.text((48, 812), "Prototype éducatif · Arrêtez l'exercice en cas de douleur.", 12, MUTED)
    return cv2.cvtColor(np.asarray(canvas), cv2.COLOR_RGB2BGR), hit_boxes
