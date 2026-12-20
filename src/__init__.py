"""Shoulder Rehabilitation Pose Analysis Package."""
import sys

__version__ = "0.2.0"


def _sound_or_silence():
    """Let the app start on a computer whose sound system cannot start.

    MediaPipe imports `sounddevice`, which starts PortAudio as it is imported. Where PortAudio is
    installed but cannot start (no sound server, as on the Linux test runner, or a broken sound
    driver), that error is not one MediaPipe expects, and nothing that uses MediaPipe could be
    imported: the app could not open at all. Marking the module as missing instead makes MediaPipe
    skip its audio part, which the app never uses, and Willy's voice reports itself unavailable,
    so his bubble carries the lines (E6.07).
    """
    if "sounddevice" in sys.modules:
        return
    try:
        import sounddevice  # noqa: F401
    except ImportError:
        pass  # not installed: MediaPipe and the voice already cope
    except Exception:  # PortAudioError, or OSError when the PortAudio library is missing
        sys.modules["sounddevice"] = None


_sound_or_silence()
