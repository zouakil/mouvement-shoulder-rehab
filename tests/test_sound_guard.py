"""The app still opens when the computer's sound system cannot start (no sound server or driver)."""
import os
from pathlib import Path
import subprocess
import sys
import textwrap

ROOT = Path(__file__).resolve().parents[1]


def test_the_app_opens_silently_when_the_sound_system_cannot_start(tmp_path):
    # A stand-in for sounddevice failing as it does without a sound server ("Error initializing
    # PortAudio"). MediaPipe imports sounddevice, and that error used to stop every import.
    (tmp_path / "sounddevice.py").write_text("raise Exception('Error initializing PortAudio')\n", encoding="utf-8")
    code = textwrap.dedent("""
        import sys, threading
        import src.desktop_app  # imports MediaPipe through the pose detector
        assert sys.modules["sounddevice"] is None
        from src.speech import play_wav
        try:
            play_wav(b"", threading.Event())
        except ImportError:
            print("voice unavailable")  # the voice worker turns this into the bubble-only mode
    """)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(tmp_path), str(ROOT)])}
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True,
                            timeout=300)
    assert result.returncode == 0, result.stderr[-2000:]
    assert "voice unavailable" in result.stdout
