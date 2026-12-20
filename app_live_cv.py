"""Local webcam coach with shared analysis and a readable dashboard.

The app opens on Willy's home screen. The first time, Willy runs the guided tour (in English
or French); afterwards he greets the patient and the session starts from his Start button.
This file reads the command line; the app itself is `src.desktop_app.App`.
"""
import sys
import argparse
import platform
from dataclasses import replace

from src import __version__, app_log
from src.app_backend import RehabController
from src.config import ExerciseConfig
from src.desktop_app import App, show_startup_error, window_size  # noqa: F401  (kept importable for legacy tests)
from src.exercises import load_exercises
from src.pose_detector import installed_pose_model
from src.user_profile import Profile
from src.web_server import start_server
from src.window_viewport import enable_high_dpi

EXERCISE_ALIASES = {"1": "abduction", "2": "flexion"}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Coach epaule : cadrage serre ou webcam externe large")
    parser.add_argument("--camera", type=int, help="Index camera, par exemple 1 pour une webcam USB")
    parser.add_argument("--width", type=int, help="Largeur de capture demandee, sans recadrage")
    parser.add_argument("--height", type=int, help="Hauteur de capture demandee")
    parser.add_argument("--zoom", type=float, help="Zoom du pilote, si pris en charge (unites du fabricant)")
    parser.add_argument("--model", choices=("lite", "full", "heavy"), help="Modele : full par defaut")
    # The 3D coach and the hand model were removed (13 Dec): their old options are still accepted, and do nothing.
    for removed in ("--no-avatars", "--no-hands", "--hands"):
        parser.add_argument(removed, action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--tour", action="store_true", help="Rejouer la visite guidee de Willy / replay Willy's tour")
    parser.add_argument("--skip-home", action="store_true", help="Ouvrir directement la seance, sans l'accueil de Willy")
    parser.add_argument("--exercise", help="Demarrer sur un exercice (1/abduction, both_arms, 2/flexion)")
    parser.add_argument("--browser", action="store_true", help="Ouvrir dans le navigateur au lieu de la fenetre native")
    parser.add_argument("--legacy", action="store_true", help="Lancer l'ancien ecran OpenCV/Willy")
    parser.add_argument("--debug", action="store_true", help="Temps de chaque etape a l'ecran et dans timings.csv")
    return parser, parser.parse_args(argv)


def resolve_exercise_arg(value, parser=None):
    """Resolve CLI --exercise alias (`1`, `2`, `abduction`, `both_arms`, `flexion`)."""
    if not value:
        return None
    ex_id = EXERCISE_ALIASES.get(str(value).strip().lower(), str(value).strip().lower())
    available = load_exercises()
    if ex_id not in available:
        msg = f"Exercice inconnu {value!r} : choisissez parmi 1/abduction, both_arms, 2/flexion"
        if parser is not None:
            parser.error(msg)
        raise ValueError(msg)
    return ex_id


def build_config(parser, args):
    """The exercise configuration with the command-line overrides and an installed pose model."""
    config = ExerciseConfig.from_yaml()
    overrides = {name: getattr(args, arg) for name, arg in (("index", "camera"), ("width", "width"),
                                                            ("height", "height"), ("zoom", "zoom"))
                 if getattr(args, arg) is not None}
    try:
        config = replace(config, camera=replace(config.camera, **overrides),
                         pose=replace(config.pose, model=args.model or config.pose.model))
    except ValueError as exc:
        parser.error(str(exc))
    model = installed_pose_model(config.pose.model)
    if model != config.pose.model:
        print(f"[MODELE] pose_landmarker_{config.pose.model}.task absent : modele {model} utilise. "
              "Pour le suivi le plus precis : python models/download_models.py")
        config = replace(config, pose=replace(config.pose, model=model))
    return config


def main(argv=None):
    parser, args = parse_args(argv)
    args.exercise = resolve_exercise_arg(args.exercise, parser)
    journal = app_log.setup()  # %APPDATA%\Mouvement\logs\mouvement.log
    app_log.logger().info("Mouvement %s, Python %s, %s ; journal : %s", __version__, platform.python_version(),
                          platform.platform(), journal.path)
    profile = Profile.load()
    config = build_config(parser, args)
    if args.legacy:
        return App(args, config, profile).run()

    controller = RehabController(config, camera_index=args.camera)
    if args.exercise:
        controller.jump_to_exercise(args.exercise)
    elif args.skip_home:
        controller.jump_to_exercise("abduction")

    server, url = start_server(controller)
    app_log.logger().info("Rehab Studio running at %s", url)
    try:
        if not args.browser:
            try:
                import webview
                enable_high_dpi()
                w, h = window_size()
                webview.create_window(
                    "Mouvement · Shoulder Rehab Studio",
                    url,
                    width=max(1180, w),
                    height=max(780, h),
                    min_size=(960, 680),
                )
                webview.start()
                return 0
            except Exception as exc:
                app_log.logger().warning("PyWebView fallback to browser (%s)", exc)
        import webbrowser
        webbrowser.open(url)
        print(f"Mouvement Rehab Studio running at {url} — press Ctrl+C to quit.")
        while server.started:
            import time
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.should_exit = True
        controller.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
