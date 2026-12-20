"""Patient-facing controls shared by the drawing and native mouse hit testing."""
from dataclasses import dataclass, replace

from src import layout as L


@dataclass(frozen=True)
class PatientButton:
    action: str
    label: str
    bounds: tuple
    enabled: bool = True
    selected: bool = False
    primary: bool = False
    tone: str = ""        # "pain": the calm, warm "J'ai mal" button


LANGUAGE_BUTTON = L.LANGUAGE_BUTTON


def patient_buttons(mode="running", arm="right", audio_enabled=True, details=False, help_visible=False,
                    silhouette=False, language="fr", results=False, full_camera=False, full_view=False, width=None,
                    silhouette_body="classic"):
    """Every button of the patient screen. Labels are French; the screen translates them when drawing.

    `full_camera`: the patient chose the full-screen camera. `full_view`: that view is drawn now,
    `width` wide (src.layout.full_canvas_size), with only the session's own buttons, stacked in its
    bottom-right corner (the normal screen comes back for the tour, the help and the results).
    """
    primary = {"ready": ("start", "Commencer"), "running": ("pause", "Faire une pause"),
               "paused": ("resume", "Reprendre"), "finished": ("restart", "Nouvelle séance")}[mode]
    if full_view:
        return full_camera_buttons(mode, primary, width or L.CANVAS_SIZE[0])
    buttons = [
        # Both-arm exercise (arm "both"): the two buttons show as chosen and can't be pressed.
        PatientButton("arm_right", "Bras droit", L.ARM_RIGHT_BUTTON, mode in ("ready","paused") and arm != "both",
                      arm in ("right", "both")),
        PatientButton("arm_left", "Bras gauche", L.ARM_LEFT_BUTTON, mode in ("ready","paused") and arm != "both",
                      arm in ("left", "both")),
        PatientButton("audio", "Son activé" if audio_enabled else "Son coupé", L.AUDIO_BUTTON, selected=audio_enabled),
        PatientButton(*primary, L.MAIN_BUTTON, primary=True),
        # "Terminer" during a session; "Mon bilan" (a saved session's results) otherwise.
        PatientButton("finish" if mode in ("running","paused") else "results",
                      "Terminer" if mode in ("running","paused") else "Mon bilan", L.FINISH_BUTTON,
                      mode in ("running","paused") or results),
        PatientButton("fullscreen", "Écran normal" if full_camera else "Plein écran", L.FULLSCREEN_BUTTON,
                      selected=full_camera),
        # During a session this place belongs to "J'ai mal" (key P); "Mesures" stays on key D.
        (PatientButton("hurt", "J'ai mal", L.DETAILS_BUTTON, tone="pain") if mode in ("running", "paused") else
         PatientButton("details", "Masquer les mesures" if details else "Mesures", L.DETAILS_BUTTON, selected=details)),
        PatientButton("help", "Fermer l’aide" if help_visible else "Aide", L.HELP_BUTTON, selected=help_visible),
        PatientButton("quit", "Fermer", L.QUIT_BUTTON),
        # The other language, written in that language: always readable by whoever needs it.
        PatientButton("language", "Français" if language == "en" else "English", LANGUAGE_BUTTON),
    ]
    if help_visible:
        buttons.append(PatientButton("replay_tour", "Revoir la visite", L.REPLAY_TOUR_BUTTON))
    elif mode == "ready":
        buttons.append(PatientButton("program_start", "Programme 3D (2 ex.)", L.PROGRAM_BUTTON))
    if silhouette is not None and not help_visible:
        # Small toggle in the camera view's top-right corner (None: no silhouette to offer).
        buttons.append(PatientButton("silhouette", "Masquer la silhouette" if silhouette else "Silhouette",
                                     L.SILHOUETTE_ON_BUTTON if silhouette else L.SILHOUETTE_OFF_BUTTON, selected=silhouette))
        if silhouette:
            sex_label = "Femme (Rose)" if silhouette_body == "makehuman-female" else "Homme (Bleu)"
            buttons.append(PatientButton("silhouette_sex", sex_label, L.SILHOUETTE_SEX_BUTTON, selected=True))
    return buttons


def full_camera_buttons(mode, primary, width):
    """The full-screen camera's buttons: the main one, Terminer and J'ai mal during a session,
    and the way back to the normal screen (key Échap too)."""
    chosen = [PatientButton(*primary, None, primary=True)]
    if mode in ("running", "paused"):
        chosen += [PatientButton("finish", "Terminer", None), PatientButton("hurt", "J'ai mal", None, tone="pain")]
    chosen.append(PatientButton("fullscreen", "Écran normal", None, selected=True))
    return [replace(button, bounds=bounds) for button, bounds in zip(chosen, L.full_buttons(width, len(chosen)))]


def dashboard_action_at(x, y, **state):
    for button in patient_buttons(**state):
        left,top,right,bottom = button.bounds
        if button.enabled and left <= x < right and top <= y < bottom:
            return button.action
    return None


@dataclass
class PatientControls:
    mode: str = "ready"
    details: bool = False
    help_visible: bool = False
    silhouette: bool = False
    full_camera: bool = False  # the camera fills the screen (13 Dec); the session's end turns it off

    def apply(self, action):
        """Return whether an action is valid; resource effects belong to the app."""
        transitions = {("ready","start"): "running", ("running","pause"): "paused",
                       ("paused","resume"): "running", ("running","finish"): "finished",
                       ("paused","finish"): "finished", ("finished","restart"): "ready"}
        if (self.mode,action) in transitions:
            self.mode = transitions[self.mode,action]
            self.help_visible = False
            if self.mode == "finished":
                self.full_camera = False  # the results are read on the normal screen
            return True
        if action == "details":
            self.details = not self.details
            return True
        if action == "silhouette":
            self.silhouette = not self.silhouette
            return True
        if action == "fullscreen":
            self.full_camera = not self.full_camera
            return True
        if action == "help":
            self.help_visible = not self.help_visible
            if self.help_visible and self.mode == "running":
                self.mode = "paused"
            return True
        if action in ("arm_left","arm_right"):
            return self.mode in ("ready","paused")
        if action == "replay_tour":
            self.help_visible = False
            self.full_camera = False  # the tour shows the normal screen
            return True
        return action in ("audio","quit","mirror","language","silhouette_sex")
