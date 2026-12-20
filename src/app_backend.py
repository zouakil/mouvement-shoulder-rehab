"""Backend session coordinator for the clinical Shoulder Rehab Studio UI.

Manages multi-user login/registration (6-digit codes), pre/post pain checks, the fixed
2-exercise x 2-rep protocol (abduction -> flexion) with progressive hold-at-max ROM,
live camera/pose streaming, audio cues during active exercise only, and PDF report export.
"""
from __future__ import annotations

import base64
import json
from collections import OrderedDict
import math
import os
import sys
import threading
import time
from dataclasses import asdict, replace
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

from src import ai_report, history_export, patient_store, session_store, studio_devices
from src.audio_feedback import AudioCoach
from src.capture import VideoCaptureManager
from src.app_log import logger
from src.config import ExerciseConfig
from src.cues import Cue
from src.exercise_preview import render_3d_stage
from src.exercises import get_exercise
from src.i18n import tr
from src.live_stabilizer import Latch, MonotonicProgress, Settled
from src.patient_store import PatientAccount
from src.person_lock import PersonLock
from src.pose_detector import PoseDetector, installed_pose_model
from src.pose_worker import PoseWorker
from src.rules_engine import FeedbackLevel
from src.willy_lines import cue_line_id, result_line, shared_script
from src.session_processor import FrameAnalysis, SessionProcessor
from src.session_store import SessionLog
from src.silhouette import (BodyFit, SilhouetteGuide, draw_silhouette, fit_front, fit_side, framing_tip_front,
                            framing_tip_side, side_facing, use_body)
from src.state_machine import ExercisePhase, MIN_EXCURSION_DEG
from src.user_profile import Plan
from src.willy import WillyGuide, exercise_screen_side

EXERCISES_ORDER = ("abduction", "flexion")
FIXED_REPS = 2
HIGH_PAIN_THRESHOLD = 7

# How long a new on-screen instruction must persist before it replaces the current one, by kind.
# Posture warnings and framing problems flicker the most on a webcam, so they wait longest;
# movement phases follow the patient closely. Urgent ones (recorded peak, pause) show at once.
SETTLE_SEC = {"calibrating": .3, "setup": .6, "framing": .8, "warning": .9, "phase": .2, "rest": .5}
WILLY_LINE_SHOW_SEC = 6.5      # Willy's spoken line stays in his bubble this long
LIVE_REPEAT_GAP_SEC = 8.      # the same live line ("got it", "up slowly") at most once in this time
LIVE_LINE_TTL_SEC = 2.5       # a live coaching line not started by then is dropped, never said late
FRAMING_SPEAK_AFTER_SEC = 2.5  # a framing problem must last this long before Willy mentions it
CAL_STALL_HINT_SEC = 12.       # calibration still not done: one calm, practical tip
REST_NUDGE_SEC = 30.           # waiting at rest this long between movements: one gentle nudge
LOST_STATUSES = ("SUIVI PERDU", "POSITION A AJUSTER", "EPAULES PRETES")


def detect_cameras(max_indices: int = 3) -> list[dict]:
    """Probe available camera indices cleanly without stalling startup."""
    found = []
    for idx in range(max_indices):
        backend = cv2.CAP_DSHOW if (sys.platform == "win32" and idx == 0) else cv2.CAP_ANY
        try:
            cap = cv2.VideoCapture(idx, backend)
            opened = cap.isOpened()
            cap.release()
            if opened:
                label = f"Camera {idx}" if idx == 0 else f"External / Virtual Camera {idx}"
                found.append({"index": idx, "label": label})
        except Exception:
            continue
    return found or [{"index": 0, "label": "Camera 0"}]


class RehabController:
    """Thread-safe state & hardware controller backing both the web UI and headless tests."""

    def __init__(
        self,
        config: Optional[ExerciseConfig] = None,
        *,
        camera_index: Optional[int] = None,
        use_hardware: bool = True,
        base_dir: Optional[Path] = None,
        audio=None,
    ):
        self.config = config or ExerciseConfig.from_yaml()
        self.base_dir = base_dir
        self.use_hardware = use_hardware
        # The end-of-session reports may ask an AI (see src/ai_report.py); MOUVEMENT_AI=off keeps them built-in.
        self.ai_reports = use_hardware and ai_report.ai_backend() != "off"
        self.reports = None          # {"status": "pending" | "ready", "source", "patient", "physio"}
        self._reports_token = 0
        # The last camera used on this computer, and its own mirror setting (studio_devices).
        self._devices = studio_devices.load(base_dir)
        if camera_index is None:
            camera_index = self._devices["camera_index"]
        self.camera_index = camera_index if camera_index is not None else self.config.camera.index
        self.cameras = [{"index": self.camera_index, "label": f"Camera {self.camera_index}"}]

        self.lock = threading.RLock()
        self.stage = "auth"          # auth | registered | pain | rest | preview | exercise | pain_after | summary
        self.language = "en"
        self.muted = False
        self.mirror = studio_devices.mirror_for(self._devices, self.camera_index)
        self.paused = False
        self.error = ""
        self.loading_pose = False

        self.patient: Optional[PatientAccount] = None
        self.just_registered_code: Optional[str] = None
        self.pain_before: Optional[int] = None
        self.pain_after: Optional[int] = None
        self.gentle_mode = False
        self.high_pain_prompt = False

        self.ex_index = 0
        self.processor: Optional[SessionProcessor] = None
        self.analysis: Optional[FrameAnalysis] = None
        self.alignment: Optional[tuple] = None
        self.log: Optional[SessionLog] = None
        self.session_t0 = 0.0
        self.now_sec = 0.0
        self.last_seq = 0
        self.fps = 0.0
        self.latest_frame: Optional[np.ndarray] = None
        self.guide = SilhouetteGuide()
        self.completed_records: dict[str, dict] = {}
        self.previous_bests: dict[str, Optional[float]] = {"abduction": None, "flexion": None}
        self._best_announced = False
        self._last_recorded_flash_at = 0.0
        self._cal_done_flash_until = 0.0
        self._was_calibrating = False
        self._spoken_text = ""
        self._spoken_at = 0.0
        self._spoken_cues_in_ex: set[str] = set()
        self._last_spoken_hold_rep = -1
        self._coach_phase = None
        self._hold_spoken = False
        self._live_said_at: dict[str, float] = {}
        # Calm presentation layer (src.live_stabilizer): what the patient sees and hears.
        self._instr = Settled(settle=.3, hold=1.0)
        self._align = Settled(settle=.6, hold=1.0)
        self._status = Settled(settle=.6, hold=1.0)
        self._cal_progress = MonotonicProgress()
        self._recorded = Latch(2.2)
        self._not_counted = Latch(3.0)   # "not counted: pause at the top" toast
        self._hello_said: set[str] = set()  # sign-in page welcomes Willy already said this visit
        self._uncounted_streak = 0       # movements in a row without the hold at the top
        self._not_counted_small = False  # the last uncounted movement was too small (not unheld)
        self._small_streak = 0           # too-small movements in a row (the first one is ignored)
        self._cal_done = Latch(2.4)
        self._willy_said: tuple[str, float] = ("", float("-inf"))
        self._ex_started_wall = 0.0
        self._cal_announced = False
        self._stall_hinted = False
        self._rest_nudged = False
        self._rest_since: Optional[float] = None
        self._history_cache: Optional[tuple[str, dict]] = None
        self.person_lock = PersonLock()
        self.body_fit = BodyFit()          # the silhouette's place on the patient, smoothed
        self._sil_angle = 0.0              # the silhouette's arm: the patient's last measured angle
        self._demo_t0 = time.monotonic()
        self.last_export_folder: Optional[str] = None

        self.audio = audio
        self.capture: Optional[VideoCaptureManager] = None
        self.detector: Optional[PoseDetector] = None
        self.worker: Optional[PoseWorker] = None
        self._stop_event = threading.Event()
        self._pump_thread: Optional[threading.Thread] = None
        self._pose_ready_thread: Optional[threading.Thread] = None

        self._willy_lock = threading.Lock()
        self._willy: Optional[WillyGuide] = None
        self._willy_failed = False
        self._willy_last_stage: Optional[str] = None
        self._willy_png_cache: OrderedDict[tuple, tuple[bytes, str]] = OrderedDict()

        patient_store.ensure_seed_patients(self.base_dir)
        if self.use_hardware:
            self._start_background_init()

    # ------------------------------------------------------------------ Hardware lifecycle
    def _start_background_init(self) -> None:
        if self.audio is None:
            try:
                self.audio = AudioCoach.from_config(self.config.audio, enabled=True, language=self.language)
            except Exception:
                self.audio = None
        self._pose_ready_thread = threading.Thread(target=self._warmup_hardware, name="rehab-hw-init", daemon=True)
        self._pose_ready_thread.start()

    def _warmup_hardware(self) -> None:
        with self.lock:
            self.loading_pose = True
        try:
            self.cameras = detect_cameras()
            if all(c["index"] != self.camera_index for c in self.cameras):
                self.cameras.insert(0, {"index": self.camera_index, "label": f"Camera {self.camera_index}"})
            model_variant = installed_pose_model(self.config.pose.model)
            det = PoseDetector(model_variant=model_variant, num_poses=self.config.pose.num_poses)
            det.choose = self._choose_person
            with self.lock:
                self.detector = det
            # The side-on model is loaded now too, so exercise 2 starts without a pause.
            side = installed_pose_model(self.config.pose.side_model)
            if side != model_variant:
                side_det = PoseDetector(model_variant=side, num_poses=self.config.pose.num_poses)
                side_det.choose = self._choose_person
                with self.lock:
                    self.__dict__.setdefault("_detectors", {}).update({model_variant: det, side: side_det})
        except Exception as exc:
            with self.lock:
                self.error = str(exc)
        finally:
            with self.lock:
                self.loading_pose = False

    def _ensure_camera_running(self) -> None:
        if not self.use_hardware:
            return
        if self._pose_ready_thread is not None and self._pose_ready_thread.is_alive():
            self._pose_ready_thread.join(timeout=15.0)
        if self.detector is None:
            model_variant = installed_pose_model(self.config.pose.model)
            self.detector = PoseDetector(model_variant=model_variant, num_poses=self.config.pose.num_poses)
            self.detector.choose = self._choose_person
        if self.capture is None:
            c = self.config.camera
            cap = VideoCaptureManager(
                camera_index=self.camera_index, width=c.width, height=c.height,
                target_fps=c.fps, zoom=c.zoom, mirror=False,
            )
            if not cap.open():
                self.error = f"Unable to open camera {self.camera_index}"
                return
            self.capture = cap
            self.error = ""
        if self.worker is None and self.capture is not None and self.detector is not None:
            self.worker = PoseWorker(
                self.capture, self.detector,
                threaded=self.config.performance.pose_thread,
                clock=lambda: time.monotonic(),
            )
            self.worker.want_pose = True
            self.worker.start()
        if self._pump_thread is None or not self._pump_thread.is_alive():
            self._stop_event.clear()
            self._pump_thread = threading.Thread(target=self._pump_loop, name="rehab-pump", daemon=True)
            self._pump_thread.start()

    def _choose_person(self, poses) -> Optional[int]:
        """Which detected person is the patient (MediaPipe runs with num_poses=2).

        Alone in view: always that person (the lock just follows them). Several people: the one
        nearest the patient's last place (src.person_lock), else the biggest, i.e. the closest to
        the camera. Without this, MediaPipe's order can swap between frames and the measured arm
        jumps from one person (or a poster, a reflection) to another.
        """
        if not poses:
            return None
        if len(poses) == 1:
            self.person_lock.reset()
            self.person_lock.choose(poses)
            return 0
        index = self.person_lock.choose(poses)
        if index is not None:
            return index

        def spread(item):
            pts = [p for p in item[1][0] if getattr(p, "visibility", 0.) >= .5]
            if len(pts) < 2:
                return 0.
            return (max(p.x for p in pts) - min(p.x for p in pts)) * (max(p.y for p in pts) - min(p.y for p in pts))

        index = max(enumerate(poses), key=spread)[0]
        self.person_lock.reset()
        self.person_lock.choose([poses[index]])
        return index

    def _use_pose_model(self, side_view: bool) -> None:
        """The pose model for this exercise: config pose.model facing the camera, pose.side_model
        side-on (heavy: MediaPipe's full model often loses a body in profile). Each model is
        loaded once; the camera thread simply moves on to the other one."""
        if not self.use_hardware or self.detector is None:
            return
        wanted = installed_pose_model(self.config.pose.side_model if side_view else self.config.pose.model)
        current = Path(self.detector.model_path).stem.replace("pose_landmarker_", "")
        if wanted == current:
            return
        cache = self.__dict__.setdefault("_detectors", {})
        cache.setdefault(current, self.detector)
        det = cache.get(wanted)
        if det is None:
            try:
                det = PoseDetector(model_variant=wanted, num_poses=self.config.pose.num_poses)
            except Exception as error:
                logger().warning("pose model %s unavailable: %s", wanted, error)
                return
            det.choose = self._choose_person
            cache[wanted] = det
        self.detector = det
        if self.worker is not None:
            self.worker.detector = det
        logger().info("pose model: %s (%s)", wanted, "side-on" if side_view else "facing")

    def _set_pose_active(self, active: bool) -> None:
        if self.worker is not None:
            self.worker.want_pose = bool(active)

    def _pump_loop(self) -> None:
        while not self._stop_event.is_set():
            worker = self.worker
            if worker is None:
                time.sleep(0.03)
                continue
            try:
                result = worker.poll()
            except Exception as exc:
                with self.lock:
                    self.error = str(exc)
                time.sleep(0.1)
                continue
            if result is not None and not result.ok and result.error:
                with self.lock:
                    self.error = str(result.error)
            elif result is not None and result.ok and result.seq != self.last_seq:
                self.last_seq = result.seq
                with self.lock:
                    if self.error:
                        self.error = ""
                self._on_worker_result(result)
            time.sleep(0.015)

    def _on_worker_result(self, result) -> None:
        frame = result.frame
        if frame is None:
            return
        with self.lock:
            self.latest_frame = frame
            self.fps = result.fps or 0.0
            ts_sec = max(self.now_sec + 1e-4, result.timestamp_ms / 1000.0)
            self.now_sec = ts_sec
            if self.stage == "exercise" and not self.paused and self.processor is not None:
                landmarks = result.landmarks if result.detected else None
                world = result.world if result.detected else None
                self.process_frame(frame, landmarks, world, ts_sec)

    def close(self) -> None:
        self._stop_event.set()
        if self.worker is not None:
            self.worker.stop()
            self.worker = None
        if self.capture is not None:
            self.capture.release()
            self.capture = None
        for det in {id(d): d for d in [self.detector, *self.__dict__.get("_detectors", {}).values()] if d}.values():
            det.close()
        self.detector = None
        self.__dict__.pop("_detectors", None)
        if self.audio is not None:
            try:
                self.audio.stop()
            except Exception:
                pass

    # ------------------------------------------------------------------ Auth & Navigation
    def list_accounts(self) -> list[dict]:
        return patient_store.list_accounts(self.base_dir)

    def login_with_code(self, code: str) -> dict:
        acc = patient_store.authenticate_patient(code, self.base_dir)
        if acc is None:
            raise ValueError("Invalid 6-digit access code")
        with self.lock:
            self._reset_session_state()
            self.patient = acc
            self.language = acc.language
            use_body(acc.silhouette_body)
            self._sync_audio_language()
            self.stage = "pain"
            self._greet()
            return self.state_snapshot()

    def signup_patient(self, payload: dict) -> dict:
        lang = payload.get("language") or self.language
        acc = patient_store.register_patient(
            name=payload.get("name", ""),
            age=int(payload.get("age", 35)),
            sex=payload.get("sex", "male"),
            arm=payload.get("arm", "right"),
            seated=bool(payload.get("seated", True)),
            reason=payload.get("reason", ""),
            language="fr" if lang == "fr" else "en",
            base_dir=self.base_dir,
        )
        with self.lock:
            self._reset_session_state()
            self.patient = acc
            self.language = acc.language
            self._sync_audio_language()
            self.just_registered_code = acc.code
            use_body(acc.silhouette_body)
            self.stage = "registered"
            self._hello_said.clear()
            self._say("R0.03", interrupt=True)
            return self.state_snapshot()

    def continue_from_code(self) -> dict:
        with self.lock:
            if self.patient is None:
                self.stage = "auth"
            else:
                self.stage = "pain"
                self._greet()
            return self.state_snapshot()

    def logout(self) -> dict:
        with self.lock:
            self._stop_active_exercise()
            self._reset_session_state()
            self.patient = None
            self.stage = "auth"
            self._hello_said.clear()
            return self.state_snapshot()

    HELLO_LINES = {"auth": "R0.01", "signup": "R0.02"}

    def willy_hello(self, page: str) -> dict:
        """Willy welcomes the visitor of the sign-in page (and of the sign-up form), once a visit."""
        with self.lock:
            line = self.HELLO_LINES.get(page)
            if line and self.stage == "auth" and page not in self._hello_said:
                self._hello_said.add(page)
                self._say(line, interrupt=True)
            return {"ok": True}

    def _reset_session_state(self) -> None:
        self.pain_before = None
        self.pain_after = None
        self.gentle_mode = False
        self.high_pain_prompt = False
        self.ex_index = 0
        self.completed_records = {}
        self.previous_bests = {"abduction": None, "flexion": None}
        self.last_export_folder = None
        self.reports = None
        self._reports_token = getattr(self, "_reports_token", 0) + 1  # a late report never lands on a new session
        self._best_announced = False
        self._last_recorded_flash_at = 0.0
        self._cal_done_flash_until = 0.0
        self._was_calibrating = False
        self._spoken_text = ""
        self._spoken_at = 0.0
        self.error = ""
        self._history_cache = None
        self._stop_active_exercise()

    def _reset_live_presentation(self) -> None:
        for stabilizer in (self._instr, self._align, self._status):
            stabilizer.reset()
        self._cal_progress.reset()
        self._recorded.reset()
        self._not_counted.reset()
        self._uncounted_streak = self._small_streak = 0
        self._cal_done.reset()
        self._cal_announced = False
        self._stall_hinted = False
        self._rest_nudged = False
        self._rest_since = None
        self.person_lock.reset()
        self.body_fit.reset()
        self._sil_angle = 0.0
        self._coach_phase = None
        self._hold_spoken = False
        self._live_said_at = {}

    def _stop_active_exercise(self, silence: bool = True) -> None:
        self._set_pose_active(False)
        self.paused = False
        self.processor = None
        self.analysis = None
        self.alignment = None
        self.log = None
        self._was_calibrating = False
        self._cal_done_flash_until = 0.0
        self._spoken_text = ""
        self._spoken_at = 0.0
        self._spoken_cues_in_ex.clear()
        self._last_spoken_hold_rep = -1
        self._reset_live_presentation()
        if silence and self.audio is not None:
            try:
                self.audio.silence()
            except Exception:
                pass

    # ------------------------------------------------------------------ Willy's voice
    def _say(self, line_id: str, *, interrupt: bool = False, ttl: float = 20., **values) -> str:
        """Willy says one line of assets/willy/lines.yaml (or shows it, when muted)."""
        try:
            text = shared_script().text(line_id, self.language, **values)
        except (KeyError, ValueError):
            return ""
        return self._say_text(text, interrupt=interrupt, ttl=ttl)

    def _say_now(self, line_id: str, **values) -> str:
        """A line about what the patient is doing right now: it cuts Willy off, and is dropped
        rather than said late (a "lift" heard while holding is worse than silence)."""
        return self._say(line_id, interrupt=True, ttl=LIVE_LINE_TTL_SEC, **values)

    def _say_live(self, line_id: str, now: float) -> str:
        """A live line with a tempo: the same line is never said again within LIVE_REPEAT_GAP_SEC,
        so a shaky detection cannot make Willy repeat himself ("got it, got it, got it")."""
        said_at = self._live_said_at.get(line_id)
        if said_at is not None and now - said_at < LIVE_REPEAT_GAP_SEC:
            return ""
        self._live_said_at[line_id] = now
        return self._say_now(line_id)

    def _say_text(self, text: str, *, interrupt: bool = False, ttl: float = 20.) -> str:
        if not text:
            return ""
        self._willy_said = (text, time.monotonic())
        if self.audio is not None and not self.muted:
            try:
                self.audio.say(text, self.language, interrupt=interrupt, ttl=ttl)
            except Exception:
                pass
        return text

    def _first_name(self) -> str:
        return self.patient.name.split()[0] if self.patient and self.patient.name.strip() else ""

    @staticmethod
    def _day_part() -> int:
        hour = time.localtime().tm_hour
        return 0 if hour < 12 else 1 if hour < 18 else 2

    def _announce_preview(self, *, interrupt: bool = True) -> None:
        ex_id = EXERCISES_ORDER[self.ex_index]
        if ex_id == "flexion":
            arm = self.patient.arm if self.patient else "right"
            self._say("R1.02", interrupt=interrupt, choice=0 if arm == "right" else 1)
        else:
            self._say("R1.01", interrupt=interrupt)

    def _greet(self) -> None:
        self._say("R1.03", interrupt=True, choice=self._day_part(), name=self._first_name())

    def _history(self) -> Optional[dict]:
        """The patient's history, read from disk only when it may have changed (not 12x a second)."""
        if self.patient is None:
            return None
        code = self.patient.code
        if self._history_cache is None or self._history_cache[0] != code:
            self._history_cache = (code, patient_store.patient_history(code, self.base_dir))
        return self._history_cache[1]

    # ------------------------------------------------------------------ Pain & Protocol flow
    def set_posture(self, seated: bool) -> dict:
        with self.lock:
            if self.patient is not None:
                self.patient = replace(self.patient, seated=bool(seated))
                patient_store.save_patient(self.patient, self.base_dir)
            return self.state_snapshot()

    def submit_pain_before(self, level: int, *, seated: Optional[bool] = None, force_continue: bool = False) -> dict:
        pain = max(0, min(10, int(level)))
        with self.lock:
            if self.patient is None:
                raise RuntimeError("No signed-in patient")
            if seated is not None and bool(seated) != self.patient.seated:
                self.patient = replace(self.patient, seated=bool(seated))
                patient_store.save_patient(self.patient, self.base_dir)
            self.pain_before = pain
            if pain >= HIGH_PAIN_THRESHOLD and not force_continue:
                self.high_pain_prompt = True
                return self.state_snapshot()
            self.high_pain_prompt = False
            self.gentle_mode = pain >= 4
            self.ex_index = 0
            self.completed_records = {}
            self._load_previous_bests()
            self._prepare_preview(0)
            return self.state_snapshot()

    def stop_for_pain(self, level: Optional[int] = None, seated: Optional[bool] = None) -> dict:
        """Stop gently on severe pain, log a rest-day check-in, and show Willy's rest summary."""
        with self.lock:
            if self.patient is None:
                raise RuntimeError("No signed-in patient")
            if seated is not None:
                self.patient = replace(self.patient, seated=bool(seated))
                patient_store.save_patient(self.patient, self.base_dir)
            if level is not None:
                self.pain_before = max(0, min(10, int(level)))
            self.high_pain_prompt = False
            plan = Plan(exercise="abduction", arm=self.patient.arm, reps_per_set=FIXED_REPS, sets=1, seated=self.patient.seated)
            log = SessionLog.start("abduction", self.patient.arm, plan)
            log.pain_before = self.pain_before
            log.pain_after = self.pain_before
            log.gentle = True
            log.add_stop("pain", 0.0)
            rec = log.record(partial=True)
            sdir = patient_store.patient_sessions_dir(self.patient.code, self.base_dir)
            session_store.save_session(rec, directory=sdir)
            self._history_cache = None
            self.stage = "rest"
            self._say("R3.05", interrupt=True)
            return self.state_snapshot()

    def redo_exercise(self, index: int = 0) -> dict:
        with self.lock:
            if self.patient is None:
                raise RuntimeError("No signed-in patient")
            idx = max(0, min(len(EXERCISES_ORDER) - 1, int(index)))
            self._load_previous_bests()
            self._prepare_preview(idx)
            return self.state_snapshot()

    def _load_previous_bests(self) -> None:
        if self.patient is None:
            return
        sdir = patient_store.patient_sessions_dir(self.patient.code, self.base_dir)
        for ex_id in EXERCISES_ORDER:
            best, _ = session_store.previous_best_peak(ex_id, self.patient.arm, directory=sdir)
            self.previous_bests[ex_id] = best

    def _prepare_preview(self, index: int, *, natural: bool = False) -> None:
        """Show an exercise's demonstration. `natural`: right after the previous exercise ended on
        its own, so Willy's last words (the final movement) are not cut off."""
        self._stop_active_exercise(silence=not natural)
        self.ex_index = index
        self._demo_t0 = time.monotonic()
        self.stage = "preview"
        self._announce_preview(interrupt=not natural)

    def start_current_exercise(self) -> dict:
        with self.lock:
            if self.patient is None:
                raise RuntimeError("No signed-in patient")
            ex_id = EXERCISES_ORDER[self.ex_index]
            exercise = get_exercise(ex_id)
            use_body(self.patient.silhouette_body)
            plan = Plan(
                exercise=ex_id,
                arm=self.patient.arm,
                reps_per_set=FIXED_REPS,
                sets=1,
                seated=self.patient.seated,
            )
            self.processor = SessionProcessor(
                self.config,
                self.patient.arm,
                exercise=exercise,
                plan=plan,
                progressive_rom=True,
            )
            self.processor.previous_best_deg = self.previous_bests.get(ex_id)
            shared_script().variant = exercise.variant  # Willy's wording for this exercise (forward...)
            self._reset_live_presentation()
            self._spoken_cues_in_ex.clear()
            self._last_spoken_hold_rep = -1
            self._ex_started_wall = time.monotonic()
            self._best_announced = False
            self._last_recorded_flash_at = 0.0
            self._cal_done_flash_until = 0.0
            self._was_calibrating = True
            self.paused = False
            self.guide = SilhouetteGuide()
            self.analysis = FrameAnalysis(self.now_sec, metrics={})
            self.alignment = None
            self.log = SessionLog.start(ex_id, self.patient.arm, plan)
            self.log.plan["progressive_rom"] = True
            self.log.pain_before = self.pain_before
            self.log.gentle = self.gentle_mode
            self.session_t0 = self.now_sec
            self.stage = "exercise"
            if self.audio is not None:
                self.audio.begin_session()
            # One calm setup line; then Willy waits until there is something worth saying.
            self._say("E3.14" if exercise.side_view else "E3.01", interrupt=True)
        self._ensure_camera_running()
        with self.lock:
            self._use_pose_model(exercise.side_view)
        self._set_pose_active(True)
        with self.lock:
            return self.state_snapshot()

    def jump_to_exercise(self, ex_id: str, code: str = "123456") -> dict:
        """Dev helper (--exercise 2 --skip-home): sign into demo account and enter exercise."""
        self.login_with_code(code)
        with self.lock:
            self.pain_before = 0
            self.gentle_mode = False
            self._load_previous_bests()
            idx = EXERCISES_ORDER.index(ex_id) if ex_id in EXERCISES_ORDER else 0
            self.ex_index = idx
        return self.start_current_exercise()

    def process_frame(self, frame: np.ndarray, landmarks, world_landmarks, ts_sec: float) -> FrameAnalysis:
        """Run one pose frame through SessionProcessor, advance reps, and handle completion."""
        proc = self.processor
        if proc is None:
            return FrameAnalysis(ts_sec, metrics={})
        h, w = frame.shape[:2]
        analysis = proc.process(landmarks, world_landmarks, w, h, ts_sec)
        self.analysis = analysis
        min_vis = proc.config.filtering.min_landmark_visibility
        now_wall = time.monotonic()
        # The silhouette follows the patient: fit it on their shoulders, and only give a position
        # tip when they (or their raised arm) would leave the picture.
        place = None
        if landmarks and len(landmarks) >= 33:
            if proc.side_view:
                # The processor's labels: put right so the working arm is the side nearest the camera.
                side_lm, side_world = analysis.landmarks or landmarks, analysis.world_landmarks or world_landmarks
                place = fit_side(side_lm, w, h, proc.arm, self.mirror, min_vis)
                self.alignment = framing_tip_side(side_lm, side_world, place, w, h, proc.arm,
                                                  self.mirror, min_vis)
            else:
                place = fit_front(landmarks, w, h, self.mirror, min_vis)
                self.alignment = framing_tip_front(place, w, h, exercise_screen_side(proc.arm, self.mirror),
                                                   self.mirror)
        else:
            self.alignment = None
        self.body_fit.update(place, now_wall)
        measured = (analysis.metrics or {}).get("abduction")
        if measured is not None:
            self._sil_angle = float(measured)

        is_cal = analysis.status == "CALIBRATION"
        if self._was_calibrating and not is_cal:
            self._cal_done.fire(now_wall)
            self._cal_done_flash_until = now_wall + self._cal_done.hold
        self._was_calibrating = is_cal
        if analysis.cue.code == Cue.HOLD_DONE_LOWER and not self._recorded.on(now_wall):
            self._recorded.fire(now_wall)
            self._last_recorded_flash_at = now_wall

        # Calm presentation: what the patient sees changes only once it has settled.
        key, kind, title, subtitle = self._instruction(analysis, is_cal)
        urgent = kind == "urgent"
        before = self._instr.shown_key
        self._instr.update(key, (kind, title, subtitle, analysis.cue.code), now_wall,
                           settle=SETTLE_SEC.get(kind, .3), urgent=urgent)
        changed = self._instr.shown_key != before
        align_key = "none" if self.alignment is None else (bool(self.alignment[0]), self.alignment[1])
        self._align.update(align_key, self.alignment, now_wall,
                           settle=.4 if align_key != "none" and self.alignment[0] else .8)
        self._status.update(self._status_group(analysis.status), analysis.status, now_wall)
        self._journal_not_green(analysis, w, h, now_wall)
        if is_cal and analysis.calibration_progress:
            self._cal_progress.update(analysis.calibration_progress[0], now_wall)
        self._coach(analysis, changed, now_wall)

        if analysis.new_evaluation is not None:
            ev = analysis.new_evaluation
            m = getattr(ev, "metrics", None)
            logger().info("movement: peak=%.1f rest=%s hold=%.2fs counted=%s missing=%s",
                          float(getattr(m, "peak_abduction_deg", 0.) or 0.), proc.resting_angle,
                          float(getattr(m, "hold_duration_sec", 0.) or 0.), self.rep_counts(ev, proc),
                          getattr(m, "missing_metrics", ()))
            if not self.rep_counts(ev, proc):
                # A movement, not a repetition. Say what is missing.
                small = not self._moved_enough(ev, proc)
                self._small_streak = self._small_streak + 1 if small else 0
                if small and self._small_streak < 2:
                    return analysis  # one small shift (settling in the chair): say nothing
                self._uncounted_streak += 1
                self._not_counted.fire(now_wall)
                self._not_counted_small = small
                line = "R5.03" if small else "R5.02" if self._uncounted_streak >= 2 else "R5.01"
                # Each "not counted" tip keeps its tempo: quick attempts in a row get "almost",
                # then the clearer how-to once, never the same line again and again.
                self._say_live(line, now_wall)
                return analysis
            self._uncounted_streak = self._small_streak = 0
            if self.log is not None:
                self.log.add_rep(ev, max(0.0, ts_sec - self.session_t0))
                self.log.reps[-1]["n"] = len(self.log.reps)  # 1, 2: uncounted movements leave no gap
            self._speak_result(ev, proc)
            if self.log is not None and len(self.log.reps) >= FIXED_REPS:
                self._complete_current_exercise()
        return analysis

    @staticmethod
    def rep_counts(ev, proc: SessionProcessor) -> bool:
        """A repetition counts when it went up, held at the top, and came back down to rest.

        The height is free (progressive ROM: any pain-free height is a good rep, beating the old
        best is a bonus, never a requirement). Speed and posture remarks do not stop it counting;
        they become the tip for the next one. Lowering is implied: a movement only ends at rest."""
        m = getattr(ev, "metrics", None)
        if m is None or not RehabController._moved_enough(ev, proc):
            return False
        hold = float(getattr(m, "hold_duration_sec", 0.0) or 0.0)
        return hold + 1e-6 >= proc.config.timing.min_hold_time_sec

    @staticmethod
    def _moved_enough(ev, proc: SessionProcessor) -> bool:
        """At least MIN_EXCURSION_DEG above the patient's own resting arm (not above the trunk:
        a wider body rests the arm further out), so shifting the arm in the chair never counts."""
        peak = getattr(getattr(ev, "metrics", None), "peak_abduction_deg", None)
        if peak is None:
            return False
        resting = getattr(proc, "resting_angle", None)
        return float(peak) - float(resting or 0.0) >= MIN_EXCURSION_DEG

    # ------------------------------------------------------------------ Calm live coaching
    def _journal_not_green(self, analysis, w, h, now):
        """Once a second while the guide is not green, write why in the journal (camera tests)."""
        group = self._status_group(analysis.status)
        tip = self.alignment
        if group in ("tracking", "rest") and (tip is None or tip[0]):
            return
        if now - getattr(self, "_journal_at", 0.) < 1.:
            return
        self._journal_at = now
        proc = self.processor
        focus = getattr(getattr(self.detector, "focus", None), "box", None)
        swapped = proc.near_side.swapped if proc is not None and proc.side_view else None
        logger().info("guide amber: status=%s cue=%s angle=%s tip=%s frame=%dx%d mirror=%s arm=%s "
                      "labels_swapped=%s focus=%s checks=%s",
                      analysis.status, getattr(analysis.cue.code, "name", analysis.cue.code),
                      (analysis.metrics or {}).get("abduction"), tip, w, h, self.mirror,
                      getattr(proc, "arm", None), swapped, focus, getattr(proc, "checks", {}))

    @staticmethod
    def _status_group(status: str) -> str:
        if status == "CALIBRATION":
            return "calibrating"
        if status in LOST_STATUSES:
            return "lost"
        if status == "REPOS REQUIS":
            return "rest"
        return "tracking"

    def _status_label(self, group: str) -> str:
        fr = self.language == "fr"
        return {
            "calibrating": "Calibrage…" if fr else "Calibrating…",
            "lost": "Je vous cherche…" if fr else "Looking for you…",
            "rest": "Baissez le bras" if fr else "Lower your arm",
            "tracking": "Suivi actif" if fr else "Tracking",
        }.get(group, "")

    def _coach(self, ana: FrameAnalysis, changed: bool, now: float) -> None:
        """What Willy says during a movement, from the settled instruction (never raw frames).

        Each kind of message has its moment: the calibration result once, "got it" once per
        movement, each posture warning once per exercise, a framing problem only once it has
        lasted, and at most one calm tip when calibration stalls or the patient waits at rest.
        """
        shown = self._instr.shown_value
        if shown is None or self.processor is None:
            return
        kind, _title, _sub, code = shown
        reps = len(self.log.reps) if self.log else 0
        # Willy follows the movement itself (not the settled banner, which a posture warning can
        # replace): "up slowly, pause at the top" as the arm leaves rest, "got it, lower" once held.
        # The phase is the rep counter's, not the frame's: a frame where the camera lost the
        # patient says "rest", but the movement goes on, and must not restart Willy's lines.
        seen = ana.status not in LOST_STATUSES and ana.status != "CALIBRATION"
        phase, before = self.processor.state_machine.current_phase, self._coach_phase
        if seen:
            self._coach_phase = phase
            if phase == ExercisePhase.REST:
                self._hold_spoken = False          # each movement gets its own "got it"
            if before == ExercisePhase.REST and phase == ExercisePhase.RISING and self._cal_announced:
                self._say_live("R2.02", now)
                return
            if ana.cue.code == Cue.HOLD_DONE_LOWER and not self._hold_spoken:
                self._hold_spoken = True
                self._say_live("R2.04", now)
                return
        if changed and code in (Cue.CAL_DONE, Cue.CAL_DONE_TIGHT) and not self._cal_announced:
            self._cal_announced = True
            self._say("R2.01", interrupt=True)
            return
        if kind == "warning" and code is not None and code.value not in self._spoken_cues_in_ex:
            line_id = cue_line_id(code)
            if line_id is not None and phase != ExercisePhase.HOLD:  # never over "hold / lower"
                self._spoken_cues_in_ex.add(code.value)
                self._say_now(line_id)
            return
        if (kind in ("framing", "setup") and code is not None and code.value not in self._spoken_cues_in_ex
                and now - self._instr.shown_at >= FRAMING_SPEAK_AFTER_SEC):
            line_id = "E6.16" if code == Cue.NO_SKELETON else cue_line_id(code)
            if line_id is not None:
                self._spoken_cues_in_ex.add(code.value)
                self._say(line_id)
            return
        if (kind in ("calibrating", "setup") and not self._stall_hinted
                and now - self._ex_started_wall >= CAL_STALL_HINT_SEC):
            self._stall_hinted = True
            self._say("R4.01")
            return
        at_rest = kind == "phase" and ana.phase == ExercisePhase.REST and self._cal_announced
        if not at_rest:
            self._rest_since = None
        elif self._rest_since is None:
            self._rest_since = now
        elif not self._rest_nudged and reps < FIXED_REPS and now - self._rest_since >= REST_NUDGE_SEC:
            self._rest_nudged = True
            self._say("R4.02")

    def _speak_result(self, ev, proc: SessionProcessor) -> None:
        """One line per counted movement: a record first, else encouragement or a single tip."""
        reps = len(self.log.reps) if self.log else 0
        last = reps >= FIXED_REPS
        peak = getattr(ev.metrics, "peak_abduction_deg", None)
        prev = proc.previous_best_deg
        if prev is not None and peak is not None and not self._best_announced and peak >= prev + 1.0:
            self._best_announced = True
            self._say("E6.17", interrupt=True, n=max(1, round(peak - prev)))
            if last:
                self._say("R3.03")
            return
        if getattr(ev, "status_label", "") != "INDETERMINE" and getattr(ev, "is_correct", False):
            self._say("R3.03" if last else shared_script().rotate("R3.01", "R3.02"), interrupt=True)
            return
        try:
            self._say_text(result_line(shared_script(), ev, self.language).text, interrupt=True)
        except Exception:
            pass

    def _complete_current_exercise(self, *, partial: bool = False) -> None:
        if self.patient is None or self.log is None or self.processor is None:
            return
        ex_id = EXERCISES_ORDER[self.ex_index]
        rec = self.log.record(
            model=str(self.processor.model_info.get("file", "")),
            fps=self.fps,
            resting_angle=self.processor.resting_angle,
            partial=partial,
        )
        sdir = patient_store.patient_sessions_dir(self.patient.code, self.base_dir)
        session_store.save_session(rec, directory=sdir)
        self._history_cache = None
        self.completed_records[ex_id] = rec
        self._stop_active_exercise(silence=partial)
        if not partial and self.ex_index + 1 < len(EXERCISES_ORDER):
            self._prepare_preview(self.ex_index + 1, natural=True)
        elif not partial:
            self.stage = "pain_after"
            self._say("R0.04")
        else:
            self.stage = "pain_after" if self.completed_records else "summary"

    def finish_exercise_early(self) -> dict:
        with self.lock:
            if self.stage == "exercise" and self.log is not None:
                if self.log.reps:
                    self._complete_current_exercise(partial=False)
                else:
                    self._stop_active_exercise()
                    if self.ex_index + 1 < len(EXERCISES_ORDER):
                        self._prepare_preview(self.ex_index + 1)
                    else:
                        self.stage = "pain_after" if self.completed_records else "summary"
                        if self.stage == "summary":
                            self._say("R3.04", interrupt=True, name=self._first_name())
            return self.state_snapshot()

    def submit_pain_after(self, level: int) -> dict:
        pain = max(0, min(10, int(level)))
        with self.lock:
            self.pain_after = pain
            # Update pain_after on saved logs from this session if any.
            if self.patient is not None:
                sdir = patient_store.patient_sessions_dir(self.patient.code, self.base_dir)
                for path in session_store.session_files(sdir):
                    try:
                        raw = path.read_text(encoding="utf-8")
                        import json
                        data = json.loads(raw)
                        if data.get("started_at") in {r.get("started_at") for r in self.completed_records.values()}:
                            data["pain_after"] = pain
                            patient_store._atomic_write_json(path, data)
                    except Exception:
                        continue
                for rec in self.completed_records.values():
                    rec["pain_after"] = pain
            self._history_cache = None
            self.stage = "summary"
            self._say("R3.04", interrupt=True, name=self._first_name())
            self._start_reports()
            return self.state_snapshot()

    # ------------------------------------------------------------------ end-of-session reports
    def _start_reports(self) -> None:
        """Write the patient's and the physio's reports in the background (src.ai_report): the
        summary shows at once, the patient's words follow when ready (a few seconds with agy)."""
        if self.patient is None or not self.completed_records:
            return
        sdir = patient_store.patient_sessions_dir(self.patient.code, self.base_dir)
        today = sorted(self.completed_records.values(), key=lambda r: str(r.get("started_at", "")))
        starts = {r.get("started_at") for r in today}
        earlier = [r for r in session_store.load_sessions(directory=sdir) if r.get("started_at") not in starts]
        facts = ai_report.session_facts(today, earlier, arm=self.patient.arm, seated=self.patient.seated)
        language, use_ai = self.language, self.ai_reports
        self._reports_token += 1
        token = self._reports_token
        self.reports = {"status": "pending"}

        def work():
            try:
                reports = ai_report.make_reports(facts, language, use_ai=use_ai)
            except Exception as error:  # never let a report break the session
                logger().warning("report failed: %s", error)
                reports = ai_report.builtin_reports(facts, language)
            with self.lock:
                if token != self._reports_token:
                    return
                self.reports = dict(reports, status="ready", language=language)
                self._save_reports(sdir, starts)
                if self.stage == "summary" and reports.get("patient"):
                    self._say_text(reports["patient"][0], interrupt=False)
            logger().info("session report ready (%s)", reports.get("source"))

        if self.use_hardware:
            threading.Thread(target=work, name="session-report", daemon=True).start()
        else:
            work()

    def _save_reports(self, sdir, starts) -> None:
        """Kept with the session files, so the physio's PDF has them later too."""
        stored = {k: self.reports.get(k) for k in ("source", "language", "patient", "physio")}
        for path in session_store.session_files(sdir):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if data.get("started_at") in starts:
                    data["report"] = stored
                    patient_store._atomic_write_json(path, data)
            except Exception:
                continue
        for rec in self.completed_records.values():
            rec["report"] = stored
        self._history_cache = None

    def toggle_pause(self) -> dict:
        with self.lock:
            if self.stage == "exercise":
                self.paused = not self.paused
                self._set_pose_active(not self.paused)
                if self.paused and self.processor is not None:
                    self.processor.finish()
            return self.state_snapshot()

    def recalibrate(self) -> dict:
        with self.lock:
            if self.stage == "exercise" and self.processor is not None:
                self.paused = False
                self._spoken_cues_in_ex.clear()
                self._last_spoken_hold_rep = -1
                self._reset_live_presentation()
                self._ex_started_wall = time.monotonic()
                self._set_pose_active(True)
                self.processor.recalibrate(self.processor.arm, self.now_sec)
            return self.state_snapshot()

    def report_pain_stop(self) -> dict:
        with self.lock:
            if self.stage == "exercise":
                if self.log is not None:
                    self.log.add_stop("pain", max(0.0, self.now_sec - self.session_t0))
                    if self.log.reps:
                        self._complete_current_exercise(partial=True)
                        return self.state_snapshot()
                self._stop_active_exercise()
                self.stage = "pain_after" if self.completed_records else "rest"
            return self.state_snapshot()

    def switch_camera(self, index: int) -> dict:
        idx = int(index)
        with self.lock:
            if idx == self.camera_index and self.capture is not None:
                return self.state_snapshot()
            previous = self.camera_index
            self.camera_index = idx
            if all(c["index"] != idx for c in self.cameras):
                self.cameras.append({"index": idx, "label": f"Camera {idx}" if idx == 0 else f"External / Virtual Camera {idx}"})
            if self.capture is not None:
                if self.worker is not None:
                    self.worker.stop()
                self.capture.camera_index = idx
                if not self.capture.reconnect():
                    self.capture.camera_index = previous
                    self.camera_index = previous
                    self.capture.reconnect()
                    self.error = f"Camera {idx} unavailable"
                else:
                    self.error = ""
                    self._remember_camera()
                if self.worker is not None:
                    self.worker.start()
            else:
                self._remember_camera()
                if self.stage == "exercise":
                    self._ensure_camera_running()
                    self._set_pose_active(not self.paused)
            return self.state_snapshot()

    def refresh_cameras(self) -> dict:
        probed = detect_cameras(max_indices=4)
        with self.lock:
            current_label = f"Camera {self.camera_index}" if self.camera_index == 0 else f"External / Virtual Camera {self.camera_index}"
            if all(c["index"] != self.camera_index for c in probed):
                probed.insert(0, {"index": self.camera_index, "label": current_label})
            self.cameras = probed
            return self.state_snapshot()

    def set_language(self, lang: str) -> dict:
        with self.lock:
            self.language = "fr" if lang == "fr" else "en"
            self._sync_audio_language()
            return self.state_snapshot()

    def _sync_audio_language(self) -> None:
        if self.audio is not None:
            try:
                self.audio.set_language(self.language)
            except Exception:
                pass

    def toggle_mute(self) -> dict:
        with self.lock:
            self.muted = not self.muted
            if self.audio is not None:
                try:
                    self.audio.enabled = not self.muted
                    if self.muted:
                        self.audio.silence()
                except Exception:
                    pass
            return self.state_snapshot()

    def toggle_mirror(self) -> dict:
        with self.lock:
            self.mirror = not self.mirror
            self._devices["mirror"][str(self.camera_index)] = self.mirror  # remembered for this camera
            studio_devices.save(self._devices, self.base_dir)
            return self.state_snapshot()

    def _remember_camera(self) -> None:
        """The camera now in use: its own mirror setting comes back, and it opens next time."""
        self.mirror = studio_devices.mirror_for(self._devices, self.camera_index)
        self._devices["camera_index"] = self.camera_index
        studio_devices.save(self._devices, self.base_dir)

    def restart_assessment(self) -> dict:
        with self.lock:
            self.pain_before = None
            self.pain_after = None
            self.completed_records = {}
            self.ex_index = 0
            self.last_export_folder = None
            self.reports = None
            self._reports_token += 1
            self.stage = "pain"
            return self.state_snapshot()

    def export_pdf(self) -> dict:
        with self.lock:
            if self.patient is None:
                raise RuntimeError("No signed-in patient")
            sdir = patient_store.patient_sessions_dir(self.patient.code, self.base_dir)
            records = session_store.load_sessions(directory=sdir)
            ex_name = "Abduction & Flexion"
            plan_dict = asdict(Plan(arm=self.patient.arm, reps_per_set=FIXED_REPS, sets=1, seated=self.patient.seated))
            plan_dict["progressive_rom"] = True
            folder = history_export.export_history(
                records, "30", self.language,
                plan_dict,
                self.patient.name, self.patient.arm, exercise=ex_name,
            )
            self.last_export_folder = str(folder)
            pdf = Path(folder) / "bilan.pdf"
            if self.use_hardware and sys.platform == "win32" and pdf.exists():
                try:
                    os.startfile(str(pdf))  # opens in the PDF reader, ready to send or print
                except OSError:
                    pass
            return {"folder": str(folder), "state": self.state_snapshot()}

    # ------------------------------------------------------------------ MJPEG Video Renders
    def render_live_jpeg(self) -> bytes:
        with self.lock:
            frame = self.latest_frame.copy() if self.latest_frame is not None else None
            proc = self.processor
            ana = self.analysis
            align = self._align.shown_value  # settled: the rim does not flash green/orange
            status_group = self._status.shown_key
            place = dict(self.body_fit.value) if self.body_fit.value else None
            sil_angle = self._sil_angle
            mirror = self.mirror
            lang = self.language
            patient = self.patient
            err = self.error

        if frame is None:
            frame = np.full((540, 960, 3), 38, dtype=np.uint8)
            msg = err or ("Connexion camera..." if lang == "fr" else "Connecting camera...")
            cv2.putText(frame, msg[:56], (48, 275), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (210, 224, 232), 2, cv2.LINE_AA)
        elif mirror:
            frame = cv2.flip(frame, 1)
        if patient is not None:
            use_body(patient.silhouette_body)
        if proc is not None and ana is not None:
            h, w = frame.shape[:2]
            status = getattr(ana, "status", "")
            calibrating = status == "CALIBRATION"
            user_angle = (ana.metrics or {}).get("abduction")
            target = min(125.0, proc.previous_best_deg + 5.0) if proc.previous_best_deg is not None else 90.0
            hold = proc.config.timing.min_hold_time_sec
            tracking_ok = (status_group or self._status_group(status)) in ("tracking", "rest")
            self.guide.advance("running", time.monotonic(), phase=ana.phase, angle=user_angle,
                               target=target, hold=hold, tracking_ok=tracking_ok)
            ghost = self.guide.ghost_angle(target, hold)
            side = side_facing(proc.arm, mirror) if proc.side_view else exercise_screen_side(proc.arm, mirror)
            seated_now = bool(patient.seated) if patient is not None else False
            if place is None:
                # Nobody seen yet (or gone for a while): a faint "sit here" outline in the middle.
                draw_silhouette(frame, 5.0, side, None, opacity=.10, side_view=proc.side_view,
                                show_guides=False, seated=seated_now, tone="placeholder")
            else:
                # On the patient, their own arm angle: green when tracked, amber when they would be
                # cut off by the picture's edge.
                good = tracking_ok and (align is None or bool(align[0]))
                draw_silhouette(
                    frame, sil_angle, side, align, opacity=.22, side_view=proc.side_view,
                    show_guides=not calibrating, patient_angle=user_angle,
                    ghost_angle=ghost, lang=lang, progressive_rom=True,
                    previous_best=proc.previous_best_deg, session_best=proc.session_best_deg,
                    seated=seated_now, place=place, tone="tracked" if good else "adjust",
                )
        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
        return buf.tobytes() if ok else b""

    def render_demo_jpeg(self) -> bytes:
        with self.lock:
            ex_id = EXERCISES_ORDER[self.ex_index]
            arm = self.patient.arm if self.patient else "right"
            body = self.patient.silhouette_body if self.patient else "makehuman-male"
            seated_now = bool(self.patient.seated) if self.patient else False
            prev_best = self.previous_bests.get(ex_id)
            lang = self.language
            elapsed = time.monotonic() - self._demo_t0
        img = render_3d_stage(
            640, 480, ex_id, elapsed,
            arm=arm, body_name=body, hold=0.8, language=lang,
            previous_best=prev_best, progressive_rom=True, seated=seated_now,
        )
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return buf.tobytes() if ok else b""

    # ------------------------------------------------------------------ Animated Willy Companion
    def _ensure_willy(self) -> Optional[WillyGuide]:
        if self._willy_failed:
            return None
        if self._willy is None:
            try:
                self._willy = WillyGuide()
            except Exception:
                self._willy_failed = True
                return None
        return self._willy

    def render_willy_png(self, width: int = 260, height: int = 310) -> tuple[Optional[tuple], bytes, str]:
        """Advance Willy companion synced to live analysis/voice and return (cache_key, png_bytes, b64)."""
        with self.lock:
            stage = self.stage
            paused = self.paused
            ana = self.analysis
            proc = self.processor
            mirror = self.mirror
            arm = self.patient.arm if self.patient else "right"
            ex_id = EXERCISES_ORDER[self.ex_index]
            demo_t0 = self._demo_t0
            audio = self.audio

        now = time.monotonic()
        speaking = audio.mouth(now) if audio is not None else False
        if stage in ("summary", "pain_after", "rest"):
            mode = "finished" if stage != "rest" else "ready"
        elif stage == "exercise":
            mode = "paused" if paused else "running"
        else:
            mode = "ready"

        with self._willy_lock:
            willy = self._ensure_willy()
            if willy is None:
                return None, b"", ""
            stage_changed = stage != self._willy_last_stage
            self._willy_last_stage = stage

            if stage == "preview":
                side_view = ex_id == "flexion"
                if stage_changed or willy._act != "demo":
                    willy.perform("demo", now=now)
                willy.demo_side = exercise_screen_side(arm, mirror)
                willy.demo_angle = 48.0 + 44.0 * math.sin((now - demo_t0) * 1.4 - math.pi / 2.0)

                class _DemoProc:
                    def __init__(self, sv, a):
                        self.side_view = sv
                        self.arm = a

                proc_for_willy = _DemoProc(side_view, arm)
                ana_for_willy = None
            else:
                if stage_changed and stage != "exercise":
                    act = "wave" if stage in ("auth", "registered", "pain") else "cheer" if stage == "summary" else "nod" if stage == "rest" else "idle"
                    willy.perform(act, now=now)
                elif stage == "exercise" and stage_changed:
                    willy._act = None
                proc_for_willy = proc
                ana_for_willy = ana

            pose = willy.update(ana_for_willy, mode, proc_for_willy, mirror=mirror, speaking=speaking, now=now)
            # The web page breathes Willy with CSS; here only real pose changes make a new PNG.
            # The idle bob (+-2.5 px) and sway (+-2 deg) changed the image on nearly every frame,
            # sending a fresh PNG 12 times a second and making the sprite shimmer.
            pose.bob = float(round(pose.bob / 5.) * 5.)
            pose.tilt = float(round(pose.tilt / 3.) * 3.)
            key = (
                width, height, pose.side,
                willy._arm_layer("L", pose), willy._arm_layer("R", pose),
                willy._head_layer(pose), round(pose.bob), round(pose.tilt, 1),
            )
            cached = self._willy_png_cache.get(key)
            if cached is not None:
                self._willy_png_cache.move_to_end(key)
                return key, cached[0], cached[1]

            rgba = willy.render(width, height)
            bgra = cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGRA)
            ok, buf = cv2.imencode(".png", bgra)
            if not ok:
                return key, b"", ""
            png_bytes = buf.tobytes()
            b64 = base64.b64encode(png_bytes).decode("ascii")
            self._willy_png_cache[key] = (png_bytes, b64)
            if len(self._willy_png_cache) > 160:
                self._willy_png_cache.popitem(last=False)
            return key, png_bytes, b64

    def render_willy_b64(self, width: int = 260, height: int = 310) -> tuple[Optional[tuple], str]:
        key, _png, b64 = self.render_willy_png(width=width, height=height)
        return key, b64

    def render_willy_bytes(self, width: int = 260, height: int = 310) -> bytes:
        _key, png_bytes, _b64 = self.render_willy_png(width=width, height=height)
        return png_bytes

    # ------------------------------------------------------------------ JSON State Snapshot
    def state_snapshot(self) -> dict:
        with self.lock:
            ex_id = EXERCISES_ORDER[self.ex_index]
            exercise = get_exercise(ex_id)
            arm = self.patient.arm if self.patient else "right"
            prev_best = self.previous_bests.get(ex_id)
            # Only the screens that show it get the history (it is large; the socket sends 12/s).
            history = self._history() if self.stage in ("pain", "pain_after", "rest", "summary") else None

            live_info = None
            now_wall = time.monotonic()
            said_text, said_at = self._willy_said
            willy_line = said_text if now_wall - said_at < WILLY_LINE_SHOW_SEC else ""
            audio_speaking = bool(getattr(self.audio, "speaking", False)) if self.audio is not None else False
            if self.stage == "exercise" and self.processor is not None:
                ana = self.analysis or FrameAnalysis(0.0, metrics={})
                m = ana.metrics or {}
                calibrating = ana.status == "CALIBRATION"
                shown = self._instr.shown_value
                if shown is None or self.paused:
                    # Before the first frame (or paused): the instruction straight from the state.
                    _key, kind, title, subtitle = self._instruction(ana, calibrating)
                else:
                    kind, title, subtitle, _code = shown  # refreshed every frame (language, wording)
                reps = self.log.reps if self.log else []
                align = self._align.shown_value
                status_group = self._status.shown_key or self._status_group(ana.status)
                cal_prog = ana.calibration_progress
                cal_value = self._cal_progress.value if self._cal_progress.value else (cal_prog[0] if cal_prog else 0.0)
                phase_name = ana.phase.value if ana.phase else "REST"
                live_info = {
                    "status": ana.status,
                    "status_group": status_group,
                    "status_label": self._status_label(status_group),
                    "phase": phase_name,
                    "angle": round(float(m["abduction"]), 1) if m.get("abduction") is not None else None,
                    "lean": round(float(m["lean"]), 1) if m.get("lean") is not None else None,
                    "shrug_pct": round(float(m["shrug"]) * 100, 1) if m.get("shrug") is not None else None,
                    "calibrating": calibrating,
                    "cal_progress": round(float(cal_value) * 100),
                    "cal_remaining": round(float(cal_prog[1]), 1) if cal_prog else 0.0,
                    "alignment_ok": None if align is None else bool(align[0]),
                    "alignment_msg": "" if align is None else tr(align[1], self.language),
                    "instruction_key": self._instr.shown_key or "",
                    "kind": kind,
                    "title": title,
                    "subtitle": subtitle,
                    "willy_line": willy_line,
                    "willy_speaking": bool(audio_speaking or (willy_line and now_wall - said_at < 2.5)),
                    "warning": kind == "warning",
                    "recorded_flash": self._recorded.on(now_wall),
                    "not_counted_flash": self._not_counted.on(now_wall),
                    "not_counted_small": self._not_counted_small,
                    "cal_done_flash": self._cal_done.on(now_wall),
                    "reps_done": len(reps),
                    "target_reps": FIXED_REPS,
                    "session_best": round(float(self.processor.session_best_deg), 1),
                    "reps": reps,
                }

            summary_cards = []
            if self.stage in ("summary", "rest"):
                for eid in EXERCISES_ORDER:
                    ex = get_exercise(eid)
                    rec = self.completed_records.get(eid)
                    prev = self.previous_bests.get(eid)
                    best_now = (rec.get("totals") or {}).get("best_peak_deg") if rec else None
                    delta = round(best_now - prev, 1) if (best_now is not None and prev is not None) else None
                    summary_cards.append({
                        "id": eid,
                        "name": ex.name(self.language),
                        "reps_done": (rec.get("totals") or {}).get("reps", 0) if rec else 0,
                        "best_now": best_now,
                        "previous_best": prev,
                        "delta": delta,
                        "reps": rec.get("reps", []) if rec else [],
                    })

            ex1_rec = self.completed_records.get("abduction")
            ex1_best = (ex1_rec.get("totals") or {}).get("best_peak_deg") if ex1_rec else None
            ex1_prev = self.previous_bests.get("abduction")
            ex1_summary = ({
                "best_now": ex1_best,
                "previous_best": ex1_prev,
                "delta": round(ex1_best - ex1_prev, 1) if (ex1_best is not None and ex1_prev is not None) else None,
            } if ex1_rec else None)

            return {
                "stage": self.stage,
                "language": self.language,
                "muted": self.muted,
                "mirror": self.mirror,
                "paused": self.paused,
                "loading_pose": self.loading_pose,
                "error": self.error,
                "camera_index": self.camera_index,
                "cameras": self.cameras,
                "patient": asdict(self.patient) if self.patient else None,
                "just_registered_code": self.just_registered_code,
                "pain_before": self.pain_before,
                "pain_after": self.pain_after,
                "high_pain_prompt": self.high_pain_prompt,
                "gentle_mode": self.gentle_mode,
                "willy_bubble": self._willy_stage_copy(),
                "willy_line": willy_line,
                "willy_speaking": audio_speaking,
                "ex1_record": ex1_summary,
                "exercise": {
                    "index": self.ex_index,
                    "total": len(EXERCISES_ORDER),
                    "id": ex_id,
                    "name": exercise.name(self.language),
                    "side_view": exercise.side_view,
                    "arm": arm,
                    "previous_best": prev_best,
                    "target_reps": FIXED_REPS,
                    "shoulder_hint": self._shoulder_hint(ex_id, arm),
                },
                "live": live_info,
                "summary": summary_cards,
                # The patient's words only: the physio's notes go to the PDF, not on this screen.
                "patient_report": (None if not self.reports else
                                   {"status": self.reports.get("status"), "lines": self.reports.get("patient") or []}),
                "history": history,
                "last_export_folder": self.last_export_folder,
            }

    def _willy_stage_copy(self) -> dict:
        """Localized speech bubble line for non-exercise stages so Willy always speaks on-screen."""
        fr = self.language == "fr"
        name = self._first_name()
        script = shared_script()
        if self.stage == "pain":
            return {
                "title": script.text("R1.03", self.language, choice=self._day_part(), name=name),
                "subtitle": ("Dites-moi comment va votre épaule, et je règle la séance pour vous."
                             if fr else "Tell me how it feels, and I'll set today's session to match."),
            }
        if self.stage == "pain_after":
            return {
                "title": ("Les deux exercices sont faits, bravo !" if fr else "Both exercises done, well done!"),
                "subtitle": ("Une dernière question : comment va votre épaule maintenant ?"
                             if fr else "One last question: how does your shoulder feel now?"),
            }
        if self.stage == "rest":
            return {
                "title": script.text("R3.05", self.language),
                "subtitle": ("La sécurité passe avant tout. Revenez quand la douleur sera plus calme !"
                             if fr else "Safety comes first. Come back for gentle motion when it feels calmer."),
            }
        if self.stage == "preview":
            return {
                "title": ("Regardez-moi d'abord, puis à vous." if fr
                          else "Watch me first, then it's your turn."),
                "subtitle": ("Pas de hauteur à atteindre : montez jusqu'où c'est confortable et marquez une petite pause en haut."
                             if fr else "No height to reach: go as high as is comfortable and pause briefly at the top."),
            }
        if self.stage == "summary":
            return {
                "title": script.text("R3.04", self.language, name=name),
                "subtitle": ("Tout est enregistré. Vous pouvez faire un PDF pour votre kiné."
                             if fr else "Everything is saved. You can make a PDF for your physio."),
            }
        return {"title": "", "subtitle": ""}

    def _shoulder_hint(self, ex_id: str, arm: str) -> str:
        if ex_id != "flexion":
            return ("Levez le bras sur le côté à votre maximum, maintenez 1 s, puis redescendez."
                    if self.language == "fr"
                    else "Raise your arm sideways to your comfortable max, hold 1 s, then lower down.")
        if self.language == "fr":
            side = "droite" if arm == "right" else "gauche"
            return f"Tournez-vous pour que l'épaule {side} soit face à la caméra. Un léger angle vers l'écran convient."
        side = "right" if arm == "right" else "left"
        return f"Turn so your {side} shoulder faces the camera. A slight angle toward the screen is fine."

    def _instruction_copy(self, ana: FrameAnalysis, calibrating: bool) -> tuple[str, str]:
        _key, _kind, title, subtitle = self._instruction(ana, calibrating)
        return title, subtitle

    def _instruction(self, ana: FrameAnalysis, calibrating: bool) -> tuple[str, str, str, str]:
        """(key, kind, title, subtitle) of the instruction for one frame.

        The key names the message (not its wording, so a language switch keeps it); the kind sets
        how long it must persist before it is shown (SETTLE_SEC) and whether Willy may say it.
        """
        fr = self.language == "fr"
        side = bool(self.processor is not None and self.processor.side_view)
        arm = self.processor.arm if self.processor is not None else "right"

        def pick(en, fr_text):
            return fr_text if fr else en

        if self.paused:
            return ("paused", "urgent", pick("Session paused", "Séance en pause"),
                    pick("Press Resume whenever you are ready.", "Appuyez sur Reprendre quand vous voulez."))
        code = ana.cue.code
        if calibrating:
            if code in (Cue.SIDE_ON, Cue.WRONG_SIDE):
                return (f"setup:{code.value}", "setup",
                        pick("Turn side-on", "Tournez-vous de profil"), self._shoulder_hint("flexion", arm))
            if code == Cue.CAL_LOWER_ARM:
                return ("setup:lower", "setup", pick("Let your arm hang down", "Laissez le bras descendre"),
                        pick("Relax it along your body for a moment.", "Relâchez-le le long du corps un instant."))
            if code == Cue.CAL_STRAIGHTEN:
                return ("setup:straighten", "setup", pick("Sit or stand tall", "Redressez le dos"),
                        pick("Back straight, shoulders relaxed.", "Dos droit, épaules relâchées."))
            if code in (Cue.SHOW_SIDE, Cue.CAL_SHOW_SHOULDERS, Cue.CAL_SHOULDERS_LOW_VISIBILITY,
                        Cue.CAL_SHOULDERS_APART, Cue.NO_SKELETON):
                return (f"setup:{code.value}", "setup", pick("Step into the picture", "Placez-vous dans l'image"),
                        pick("Keep your shoulder and elbow on the camera's side visible.",
                             "Gardez l'épaule et le coude côté caméra visibles.") if side else
                        pick("Keep both shoulders and your working elbow visible.",
                             "Gardez les deux épaules et le coude travaillé visibles."))
            return ("calibrating", "calibrating", pick("Hold still a moment…", "Restez immobile un instant…"),
                    pick("Arm relaxed down — I'm getting your starting position.",
                         "Bras relâché — je repère votre position de départ."))
        if code == Cue.HOLD_DONE_LOWER:
            return ("recorded", "urgent", pick("Recorded! Lower slowly", "Enregistré ! Redescendez doucement"),
                    pick("Your peak is saved. Bring your arm back down.", "Votre maximum est noté. Ramenez le bras en bas."))
        if code in (Cue.SIDE_ON, Cue.WRONG_SIDE):
            title = (pick("Turn side-on", "Tournez-vous de côté") if code == Cue.SIDE_ON
                     else pick("Other shoulder to the camera", "L'autre épaule vers la caméra"))
            return (f"framing:{code.value}", "framing", title, self._shoulder_hint("flexion", arm))
        if ana.status in LOST_STATUSES or code == Cue.NO_SKELETON:
            return ("framing:lost", "framing", pick("I can't see your arm", "Je ne vois pas votre bras"),
                    pick("Keep your shoulder and elbow in the picture.", "Gardez l'épaule et le coude dans l'image."))
        if ana.cue.level == FeedbackLevel.WARNING:
            line_id = cue_line_id(code) if code is not None else None
            message = shared_script().text(line_id, self.language) if line_id else (
                ana.cue.message if fr else tr(ana.cue.message, "en"))
            return (f"warning:{code.value if code else message}", "warning", message,
                    pick("Gently — no need to force.", "Doucement, sans forcer."))
        if ana.status == "REPOS REQUIS":
            return ("rest", "rest", pick("Lower your arm first", "Baissez d'abord le bras"),
                    pick("Start each movement from rest.", "Commencez chaque mouvement depuis le repos."))
        if ana.phase == ExercisePhase.HOLD:
            return ("phase:hold", "phase", pick("Hold it there…", "Restez là…"),
                    pick("Stay still a moment to record your peak.", "Restez immobile un instant pour noter votre maximum."))
        if ana.phase == ExercisePhase.RISING:
            return ("phase:rising", "phase", pick("Lift slowly", "Levez doucement"),
                    pick("Only as high as feels comfortable.", "Seulement jusqu'où c'est confortable."))
        if ana.phase == ExercisePhase.LOWERING:
            return ("phase:lowering", "phase", pick("Lower slowly", "Redescendez doucement"),
                    pick("All the way back down to rest.", "Jusqu'en bas, au repos."))
        motion = (pick("forward", "devant vous") if side else pick("out to the side", "sur le côté"))
        return ("phase:ready", "phase", pick("Ready when you are", "À vous de jouer"),
                pick(f"Lift your arm {motion}, pause at the top, then lower.",
                     f"Levez le bras {motion}, marquez une pause en haut, puis redescendez."))
