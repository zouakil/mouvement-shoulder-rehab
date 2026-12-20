"""Multi-patient account storage with 6-digit login codes and isolated per-patient history.

Stores patient profiles and session JSON logs under `<data_dir>/patients/<code>/` so each
patient sees only their own baseline, previous peaks, and progress charts. Includes two
pre-seeded demo patients (`123456` and `456123`) created only when not yet present.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import datetime as dt
import json
import os
import random
import tempfile
from pathlib import Path

from src import session_store
from src.user_profile import data_dir

SEED_MARKER = ".seeded_v1"

SEED_ACCOUNTS = (
    {
        "code": "123456",
        "name": "Demo Patient",
        "age": 34,
        "sex": "male",
        "arm": "right",
        "seated": True,
        "reason": "Post-injury shoulder stiffness",
        "language": "en",
        "seed_sessions": [
            {"days_ago": 5, "exercise": "abduction", "arm": "right", "peaks": [24.0, 27.0], "pain_before": 4, "pain_after": 4},
            {"days_ago": 5, "exercise": "flexion", "arm": "right", "peaks": [26.0, 29.0], "pain_before": 4, "pain_after": 4},
            {"days_ago": 2, "exercise": "abduction", "arm": "right", "peaks": [28.0, 31.0], "pain_before": 3, "pain_after": 3},
            {"days_ago": 2, "exercise": "flexion", "arm": "right", "peaks": [31.0, 35.0], "pain_before": 3, "pain_after": 3},
        ],
    },
    {
        "code": "456123",
        "name": "Sarah Mansour",
        "age": 29,
        "sex": "female",
        "arm": "left",
        "seated": True,
        "reason": "Rotator cuff recovery",
        "language": "fr",
        "seed_sessions": [
            {"days_ago": 3, "exercise": "abduction", "arm": "left", "peaks": [39.0, 44.0], "pain_before": 3, "pain_after": 2},
            {"days_ago": 3, "exercise": "flexion", "arm": "left", "peaks": [37.0, 41.0], "pain_before": 3, "pain_after": 2},
        ],
    },
)


@dataclass
class PatientAccount:
    """Registered patient identity and rehab preferences."""

    code: str
    name: str
    age: int = 35
    sex: str = "male"       # "male" | "female"
    arm: str = "right"      # "right" | "left"
    seated: bool = True
    reason: str = ""
    language: str = "en"    # "en" | "fr"
    created_at: str = ""

    @property
    def silhouette_body(self) -> str:
        return "makehuman-female" if self.sex == "female" else "makehuman-male"

    @classmethod
    def from_dict(cls, raw: dict) -> "PatientAccount":
        return cls(
            code=str(raw.get("code", "")).strip(),
            name=str(raw.get("name", "")).strip() or "Patient",
            age=max(5, min(120, int(raw.get("age", 35) or 35))),
            sex="female" if raw.get("sex") == "female" else "male",
            arm="left" if raw.get("arm") == "left" else "right",
            seated=bool(raw.get("seated", True)),
            reason=str(raw.get("reason", "")).strip(),
            language="fr" if raw.get("language") == "fr" else "en",
            created_at=str(raw.get("created_at", "")),
        )


def patients_root(base_dir: Path | None = None) -> Path:
    return (Path(base_dir) if base_dir is not None else data_dir()) / "patients"


def patient_dir(code: str, base_dir: Path | None = None) -> Path:
    return patients_root(base_dir) / str(code).strip()


def patient_sessions_dir(code: str, base_dir: Path | None = None) -> Path:
    return patient_dir(code, base_dir) / "sessions"


def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except OSError:
        Path(tmp).unlink(missing_ok=True)
        raise


def save_patient(account: PatientAccount, base_dir: Path | None = None) -> Path:
    profile_path = patient_dir(account.code, base_dir) / "profile.json"
    _atomic_write_json(profile_path, asdict(account))
    return profile_path


def _write_seed_session(sess_dir: Path, entry: dict) -> None:
    when = dt.datetime.now().replace(hour=10, minute=0, second=0, microsecond=0) - dt.timedelta(days=entry["days_ago"])
    if entry["exercise"] == "flexion":
        when += dt.timedelta(minutes=6)
    peaks = entry["peaks"]
    record = {
        "schema": session_store.SCHEMA,
        "app_version": "0.3.0",
        "exercise": entry["exercise"],
        "arm": entry["arm"],
        "plan": {"progressive_rom": True, "reps_per_set": 2, "sets": 1, "seated": True},
        "started_at": when.isoformat(timespec="seconds"),
        "ended_at": (when + dt.timedelta(minutes=3)).isoformat(timespec="seconds"),
        "duration_s": 120.0,
        "pain_before": entry["pain_before"],
        "pain_after": entry["pain_after"],
        "gentle": False,
        "stops": [],
        "reps": [
            {
                "n": i + 1,
                "t": round(12.0 + i * 16.0, 1),
                "peak_deg": pk,
                "hold_s": 0.7,
                "rise_s": 1.4,
                "lower_s": 1.2,
                "target_reached": True,
                "quality": "correct",
                "issues": [],
                "tip": None,
            }
            for i, pk in enumerate(peaks)
        ],
        "totals": {
            "reps": len(peaks),
            "correct": len(peaks),
            "to_fix": 0,
            "unknown": 0,
            "best_peak_deg": max(peaks),
            "mean_peak_deg": round(sum(peaks) / len(peaks), 1),
            "goal": 2,
            "goal_reached": True,
            "sets_done": 1,
        },
        "pose_model": "full",
        "fps": 30.0,
        "resting_angle": 6.0,
        "partial": False,
    }
    session_store.save_session(record, directory=sess_dir)


def ensure_seed_patients(base_dir: Path | None = None) -> None:
    """Create the two demo test accounts (`123456` and `456123`) once if not yet created."""
    root = patients_root(base_dir)
    root.mkdir(parents=True, exist_ok=True)
    for spec in SEED_ACCOUNTS:
        code = spec["code"]
        pdir = root / code
        profile_path = pdir / "profile.json"
        if profile_path.is_file():
            continue
        account = PatientAccount(
            code=code,
            name=spec["name"],
            age=spec["age"],
            sex=spec["sex"],
            arm=spec["arm"],
            seated=spec["seated"],
            reason=spec["reason"],
            language=spec["language"],
            created_at=(dt.datetime.now() - dt.timedelta(days=7)).isoformat(timespec="seconds"),
        )
        save_patient(account, base_dir)
        sdir = patient_sessions_dir(code, base_dir)
        for sess in spec["seed_sessions"]:
            _write_seed_session(sdir, sess)


def normalize_code(raw: str) -> str:
    return "".join(ch for ch in str(raw or "") if ch.isdigit())


def authenticate_patient(code: str, base_dir: Path | None = None) -> PatientAccount | None:
    """Look up a patient by their 6-digit code; returns None if missing/invalid."""
    ensure_seed_patients(base_dir)
    clean = normalize_code(code)
    if len(clean) != 6:
        return None
    profile_path = patient_dir(clean, base_dir) / "profile.json"
    if not profile_path.is_file():
        return None
    try:
        raw = json.loads(profile_path.read_text(encoding="utf-8"))
        return PatientAccount.from_dict(raw)
    except (OSError, ValueError):
        return None


def _generate_unique_code(base_dir: Path | None = None) -> str:
    root = patients_root(base_dir)
    for _ in range(500):
        candidate = f"{random.randint(100000, 999999)}"
        if not (root / candidate).exists():
            return candidate
    raise RuntimeError("Could not allocate a free 6-digit patient code")


def register_patient(
    *,
    name: str,
    age: int,
    sex: str,
    arm: str,
    seated: bool = True,
    reason: str = "",
    language: str = "en",
    base_dir: Path | None = None,
) -> PatientAccount:
    """Create a new patient profile with a unique 6-digit access code."""
    ensure_seed_patients(base_dir)
    clean_name = " ".join(str(name or "").split())
    if not clean_name:
        raise ValueError("Name is required")
    age_val = int(age)
    if not 5 <= age_val <= 120:
        raise ValueError("Age must be between 5 and 120")
    code = _generate_unique_code(base_dir)
    account = PatientAccount(
        code=code,
        name=clean_name,
        age=age_val,
        sex="female" if sex == "female" else "male",
        arm="left" if arm == "left" else "right",
        seated=bool(seated),
        reason=" ".join(str(reason or "").split()),
        language="fr" if language == "fr" else "en",
        created_at=dt.datetime.now().isoformat(timespec="seconds"),
    )
    save_patient(account, base_dir)
    patient_sessions_dir(code, base_dir).mkdir(parents=True, exist_ok=True)
    return account


def list_accounts(base_dir: Path | None = None) -> list[dict]:
    """Return compact account summaries including seeded demo users first."""
    ensure_seed_patients(base_dir)
    root = patients_root(base_dir)
    out = []
    if not root.exists():
        return out
    for pdir in sorted(root.iterdir()):
        profile_path = pdir / "profile.json"
        if not pdir.is_dir() or not profile_path.is_file():
            continue
        try:
            acc = PatientAccount.from_dict(json.loads(profile_path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
        sdir = patient_sessions_dir(acc.code, base_dir)
        abd_best, abd_last = session_store.previous_best_peak("abduction", acc.arm, directory=sdir)
        flx_best, flx_last = session_store.previous_best_peak("flexion", acc.arm, directory=sdir)
        out.append({
            "code": acc.code,
            "name": acc.name,
            "age": acc.age,
            "sex": acc.sex,
            "arm": acc.arm,
            "seated": acc.seated,
            "reason": acc.reason,
            "seeded": acc.code in ("123456", "456123"),
            "abduction_best": abd_best,
            "abduction_last": abd_last,
            "flexion_best": flx_best,
            "flexion_last": flx_last,
            "sessions_count": len(session_store.load_sessions(directory=sdir)),
        })
    out.sort(key=lambda r: (not r["seeded"], r["code"]))
    return out


VISIT_GAP_MIN = 20  # an exercise started within this time of the previous one belongs to its visit


def _next_visit(rec, start, exercises, visit):
    """One visit = the exercises done in one sitting (abduction then flexion): a chart column."""
    from datetime import datetime
    try:
        when = datetime.fromisoformat(str(rec.get("started_at", "")))
    except ValueError:
        when = None
    exercise = rec.get("exercise", "abduction")
    same = (start is not None and when is not None and exercise not in exercises
            and 0 <= (when - start).total_seconds() <= VISIT_GAP_MIN * 60)
    if same:
        return when, exercises | {exercise}, visit
    return when, {exercise}, visit + 1


def patient_history(code: str, base_dir: Path | None = None) -> dict:
    """Return per-exercise bests and chronological points for progression charts."""
    sdir = patient_sessions_dir(code, base_dir)
    records = session_store.load_sessions(directory=sdir)
    account = authenticate_patient(code, base_dir)
    arm = account.arm if account else None
    abd_best, abd_last = session_store.previous_best_peak("abduction", arm, directory=sdir)
    flx_best, flx_last = session_store.previous_best_peak("flexion", arm, directory=sdir)
    timeline = []
    visit, visit_start, visit_exercises = 0, None, set()
    for rec in sorted(records, key=lambda r: str(r.get("started_at", ""))):
        totals = rec.get("totals") or {}
        visit_start, visit_exercises, visit = _next_visit(rec, visit_start, visit_exercises, visit)
        timeline.append({
            "visit": visit,
            "started_at": rec.get("started_at", ""),
            "date": str(rec.get("started_at", ""))[:10],
            "exercise": rec.get("exercise", "abduction"),
            "arm": rec.get("arm", arm or "right"),
            "reps": totals.get("reps", 0),
            "correct": totals.get("correct", 0),
            "best_peak_deg": totals.get("best_peak_deg"),
            "mean_peak_deg": totals.get("mean_peak_deg"),
            "pain_before": rec.get("pain_before"),
            "pain_after": rec.get("pain_after"),
            "reps_detail": rec.get("reps", []),
        })
    return {
        "code": code,
        "abduction_best": abd_best,
        "abduction_last": abd_last,
        "flexion_best": flx_best,
        "flexion_last": flx_last,
        "sessions": timeline,
    }
