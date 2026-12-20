"""Unit tests for the Edge Neural speech backend, caching, and offline fallback."""
import io
import threading
import wave
from dataclasses import replace

import pytest

from src.config import ExerciseConfig
from src.pronounce import spoken
from src.speech import EdgeNeuralSpeech, create_speech_backend


def _fake_wav(samples=480):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(24000)
        wav.writeframes(b"\x10\x00" * samples)
    return buf.getvalue()


def test_config_accepts_edge_backend_and_voices():
    config = ExerciseConfig.from_yaml()
    assert config.audio.backend == "edge"
    assert config.audio.edge_voice == "fr-FR-EloiseNeural"
    assert config.audio.edge_voice_en == "en-US-AnaNeural"
    with pytest.raises(ValueError):
        replace(config, audio=replace(config.audio, edge_voice="invalid"))


def test_pronounce_can_keep_english_names_natural_for_neural_voices():
    assert spoken("Bonjour ! Je suis Willy à 90°.", "fr") == "Bonjour ! Je suis Houili à 90 degrés."
    assert spoken("Bonjour ! Je suis Willy à 90°.", "fr", include_words=False) == "Bonjour ! Je suis Willy à 90 degrés."


def test_edge_neural_uses_memory_and_disk_cache(monkeypatch, tmp_path):
    calls = []
    expected_wav = _fake_wav()

    monkeypatch.setattr("src.speech._decode_mp3_to_wav", lambda mp3, volume=1.0: expected_wav)

    def fake_fetch(self, text, cancel=None):
        calls.append(text)
        return b"fake-mp3"

    monkeypatch.setattr(EdgeNeuralSpeech, "_fetch_mp3", fake_fetch)

    engine = EdgeNeuralSpeech(language="en", cache_dir=tmp_path)
    try:
        first = engine.synthesize("Hi! I'm Willy.")
        second = engine.synthesize("Hi! I'm Willy.")
        assert first == expected_wav and second is first
        assert len(calls) == 1
    finally:
        engine.close()

    # A fresh instance picks up the persisted disk cache without hitting the network.
    reloaded = EdgeNeuralSpeech(language="en", cache_dir=tmp_path)
    try:
        third = reloaded.synthesize("Hi! I'm Willy.")
        assert third == expected_wav
        assert len(calls) == 1
    finally:
        reloaded.close()


def test_edge_neural_speed_mapping_and_fallback(monkeypatch, tmp_path):
    fallback_calls = []

    class FakeFallback:
        def set_speed(self, length_scale, speech_rate):
            pass

        def say(self, text, cancel, on_start=None):
            fallback_calls.append(text)

        def close(self):
            pass

    engine = EdgeNeuralSpeech(language="fr", cache_dir=tmp_path)
    assert engine.rate == "+8%"
    engine.set_speed(1.56, speech_rate=104)
    assert engine.rate == "-20%"

    def fail_fetch(self, text, cancel=None):
        raise OSError("offline")

    monkeypatch.setattr(EdgeNeuralSpeech, "_fetch_mp3", fail_fetch)
    monkeypatch.setattr(engine, "_get_fallback", lambda: FakeFallback())
    try:
        engine.say("Bonjour ! Je suis Willy.", threading.Event())
        assert fallback_calls == ["Bonjour ! Je suis Willy."]
    finally:
        engine.close()


def test_create_speech_backend_selects_edge(tmp_path, monkeypatch):
    monkeypatch.setenv("MOUVEMENT_DATA_DIR", str(tmp_path))
    engine = create_speech_backend("edge", language="en", edge_voice="en-US-AnaNeural")
    try:
        assert isinstance(engine, EdgeNeuralSpeech)
        assert "Ana" in engine.label
    finally:
        engine.close()


def test_edge_neural_stream_cancel_closes_cleanly(monkeypatch, tmp_path):
    import sys
    import types

    closed = []

    class FakeCommunicate:
        def __init__(self, *args, **kwargs):
            pass

        async def stream(self):
            try:
                yield {"type": "audio", "data": b"part1"}
                cancel.set()
                yield {"type": "audio", "data": b"part2"}
            finally:
                closed.append(True)

    cancel = threading.Event()
    monkeypatch.setitem(sys.modules, "edge_tts", types.SimpleNamespace(Communicate=FakeCommunicate))
    engine = EdgeNeuralSpeech(language="en", cache_dir=tmp_path)
    try:
        assert engine._fetch_mp3("Hello", cancel=cancel) is None
        assert closed == [True]
    finally:
        engine.close()


def test_compact_bubble_sits_near_willy_and_stays_visible_while_speaking(tmp_path):
    import numpy as np
    from src.config import ExerciseConfig
    from src.dashboard import render_dashboard
    from src.session_processor import FrameAnalysis, SessionProcessor
    from src.state_machine import ExercisePhase
    from src.user_profile import Profile
    from src.willy_lines import Line
    from src.willy_overlay import Overlay
    from src.willy_tour import Moment, WillyDirector

    # 1. Compact bubble sits over the right column near Willy when guidance leaves room.
    proc = SessionProcessor(ExerciseConfig.from_yaml())
    cam = np.full((480, 640, 3), 80, np.uint8)
    ana = FrameAnalysis(0., metrics={"abduction": 45.}, status="SUIVI ACTIF", phase=ExercisePhase.RISING)
    ov = Overlay(bubble=["Keep your shoulder down, relaxed."], compact=True, dim=False)
    img = render_dashboard(cam, ana, proc, mode="running", lang="en", overlay=ov)
    assert img.shape[:2] == (840, 1280)
    # Bubble area (x=900..1250, y=350..432) has pure white fill while camera stays untouched.
    assert img[390, 1100].tolist() == [255, 255, 255]

    # 2. Director does not expire the compact bubble while audio is still speaking.
    t = [100.0]
    p = Profile.load(tmp_path / "profile.json")
    p.language = "en"
    p.tour_done = True

    class SpeakingAudio:
        enabled = True
        available = True
        busy = True
        speaking = True
        last_line = Line("E4.07", "Keep your shoulder down, relaxed.", "calm", "en")
        last_line_at = 100.0

    audio = SpeakingAudio()
    director = WillyDirector(p, audio, guide=None, clock=lambda: t[0])
    director.screen = "dashboard"
    director.update(Moment(t[0], "running", ana, proc, None))
    assert director.current is not None
    t[0] = 120.0  # well past reading_seconds + 1.5
    director.update(Moment(t[0], "running", ana, proc, None))
    assert director.current is not None  # kept while speaking=True
    audio.speaking = False
    director.update(Moment(t[0], "running", ana, proc, None))
    assert director.current is None
