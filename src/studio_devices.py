"""This computer's camera choices for the studio: the last camera used and, for each camera, whether
its picture is shown mirrored. A phone used as a webcam (DroidCam) and the laptop's own camera
usually want opposite settings, so the choice is remembered per camera, not once for all."""
import json
import os
import tempfile
from pathlib import Path

from src.user_profile import data_dir

FILE = "studio_devices.json"


def _path(base_dir=None) -> Path:
    return (Path(base_dir) if base_dir is not None else data_dir()) / FILE


def _valid_index(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 9 else None


def load(base_dir=None) -> dict:
    try:
        raw = json.loads(_path(base_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    raw = raw if isinstance(raw, dict) else {}
    mirror = raw.get("mirror") if isinstance(raw.get("mirror"), dict) else {}
    return {"camera_index": _valid_index(raw.get("camera_index")),
            "mirror": {str(k): v for k, v in mirror.items()
                       if isinstance(v, bool) and str(k).isdigit() and _valid_index(int(k)) is not None}}


def mirror_for(devices: dict, index: int, default: bool = True) -> bool:
    return devices.get("mirror", {}).get(str(index), default)


def save(devices: dict, base_dir=None) -> bool:
    """Best effort: a setting that cannot be written never stops the session."""
    path = _path(base_dir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".devices-", suffix=".json")
        with os.fdopen(handle, "w", encoding="utf-8") as file:
            json.dump(devices, file, indent=2)
        os.replace(temporary, path)
        return True
    except OSError:
        return False
