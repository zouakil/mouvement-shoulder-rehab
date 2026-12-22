# RehabLens: shoulder rehabilitation at home, with a webcam

RehabLens guides a patient through the shoulder exercises their physiotherapist prescribed,
using an ordinary webcam (or a phone used as a webcam). It watches the movement, tells the
patient what to adjust while it happens, counts only the repetitions done properly, and
writes two reports at the end of the session: a short, encouraging one for the patient and a
clinical one, in PDF, for the physiotherapist.

Everything runs on the patient's computer. No video ever leaves it.

The interface and the voice guide, Willy, speak English and French.

> **Not a medical device.** RehabLens is a student prototype. It supports exercises a
> physiotherapist has already prescribed; it does not diagnose, prescribe or replace a
> clinician. Patients should stop at once if they feel sharp pain.

## What a session looks like

1. **The patient signs in** with a 6-digit code, then rates their pain from 0 to 10.
2. **A short preview** shows the exercise. Willy explains where to stand, and a silhouette on
   the camera image shows the position to take. The silhouette fits itself to the patient's
   size.
3. **A few seconds of calibration** learn the patient's own resting position, so a stiff or
   heavier patient is measured from where their arm really rests.
4. **The exercise.** A repetition counts only when the arm is lifted, held still at the top,
   and lowered. Any pain-free height counts; beating the previous best is a bonus. Willy's
   cues follow what the patient is doing at that moment.
5. **Pain after**, then a short "writing your report" screen.
6. **The summary.** The patient sees a few lines from Willy and their progress over the
   visits. One button saves the physiotherapist's report as a PDF.

### Exercises

| Exercise | Camera | What is measured |
|---|---|---|
| Arm out to the side (abduction), one arm | Facing the patient | Shoulder angle in the frontal plane, shrugging, trunk lean, bent elbow |
| Both arms out to the side | Facing the patient | Both shoulders together |
| Arm forward (flexion) | Beside the patient | Shoulder angle seen side-on, trunk lean |

The physiotherapist sets the arm, seated or standing, targets and sets in the physio settings,
which are protected by a 4-digit PIN (`0000` until it is changed).

### How it stays on the patient

- **One person, locked.** If someone walks behind the patient, the app keeps following the
  patient. The patient is recognised by position and body size.
- **Zoom on the patient.** Once found, the pose model is given a steady box around the patient
  instead of the whole room. If the box misses them, the whole picture is searched again in
  the same frame.
- **Side-on (arm forward).** A heavier pose model is used, and the arm nearest the camera is
  measured even when the model swaps the left and right labels in profile.
- **Short tracking gaps.** A lift already held at the top still counts if tracking drops for
  a moment on the way down.

## Installation (Windows)

Tested on Windows 11 with Python 3.13. Python 3.11 or newer should work.

```powershell
git clone https://github.com/zouakil/mouvement-shoulder-rehab.git
cd mouvement-shoulder-rehab

python -m venv .env
.\.env\Scripts\Activate.ps1

# The exact versions that were tested
python -m pip install -r requirements.txt -c constraints-windows-py313.txt

# The MediaPipe pose models (lite, full, heavy) and Willy's two offline voices
python models/download_models.py
```

Models and voices are downloaded, not stored in the repository (see
[models/voices/README.md](models/voices/README.md)).

## Running it

Double-click **`Ouvrir RehabLens.cmd`**, or:

```powershell
.\.env\Scripts\python.exe app_live_cv.py
```

The demo account uses code **`123456`**. It comes with a few earlier visits, so the progress
chart has something to show.

Useful options:

```powershell
# Choose the camera (e.g. a USB webcam or a phone through DroidCam) and its resolution
.\.env\Scripts\python.exe app_live_cv.py --camera 1 --width 1280 --height 720

# Force a pose model (full by default facing the camera, heavy side-on)
.\.env\Scripts\python.exe app_live_cv.py --model lite

# Start directly on an exercise, or open in the browser instead of the app window
.\.env\Scripts\python.exe app_live_cv.py --exercise flexion
.\.env\Scripts\python.exe app_live_cv.py --browser

# Timing of each step, on screen and in timings.csv
.\.env\Scripts\python.exe app_live_cv.py --debug
```

**Phone as a webcam.** A phone's back camera gives a mirrored picture. The mirror button in
the app fixes the display, and the app remembers the setting for each camera. The measurement
always uses the real, unmirrored image, so the left and right arms are never confused.

## AI-written reports (optional)

At the end of a session RehabLens writes two reports with different content:

- **For the patient:** encouragement, progress since earlier visits, and, if pain went up,
  the advice to rest and tell their physiotherapist. It never gives a diagnosis, names a
  medicine or an injury, or suggests a new exercise. A word filter enforces this.
- **For the physiotherapist:** a summary, the trend over visits, points that need attention
  (repeated compensations, unfinished exercises), suggestions for the plan, and **red flags**.

Red flags are computed by fixed rules in the app, whatever the AI writes:
- pain up by 2 points or more;
- pain at 7 or more;
- a stop because of pain;
- a range 15° or more below the last visit.

The app can ask an AI to write these reports more naturally, either through a command-line
tool that is already signed in on the computer, or through an API key. Only anonymous numbers
are sent: no name, no patient code, no dates (earlier visits become "N days ago"). If the AI
is not set up, offline, slow or gives a bad answer, the built-in reports are used, and the
session is never blocked.

Choose the AI with environment variables:

| `MOUVEMENT_AI` | What it uses | What it needs |
|---|---|---|
| `agy` (default) | The Antigravity command line | `agy` installed and signed in |
| `cli` | Any AI command line that reads the prompt on stdin, e.g. Claude Code, Gemini CLI, Codex | `MOUVEMENT_AI_CMD`, e.g. `claude -p`, `gemini`, `codex exec -` |
| `claude` | Anthropic API | `pip install anthropic`, and `ANTHROPIC_API_KEY` (or `ant auth login`) |
| `openai` | OpenAI API (ChatGPT models) | `pip install openai`, `OPENAI_API_KEY` and `MOUVEMENT_AI_MODEL` |
| `gemini` | Google Gemini API | `pip install google-genai`, `GEMINI_API_KEY` and `MOUVEMENT_AI_MODEL` |
| `off` | Nothing: built-in reports only | |

For example, to use a Claude model through the API in PowerShell:

```powershell
pip install anthropic
$env:MOUVEMENT_AI = "claude"
$env:ANTHROPIC_API_KEY = "<your key>"
.\.env\Scripts\python.exe app_live_cv.py
```

`MOUVEMENT_AI_MODEL` chooses the model; with `claude` it defaults to `claude-opus-5-5`. The
command line runs in an empty temporary folder, so it cannot read the app or the patients'
files.

## Where data is kept

| What | Where |
|---|---|
| Patients, sessions, settings | `%APPDATA%\Mouvement` on Windows, `~/.mouvement` elsewhere (`MOUVEMENT_DATA_DIR` overrides it) |
| Exported reports (PDF, CSV) | `Documents\RehabLens` (`MOUVEMENT_EXPORT_DIR` overrides it) |
| Log | `%APPDATA%\Mouvement\logs\mouvement.log` |

Patient data and recordings are excluded from the repository by `.gitignore`.

## Project layout

```
app_live_cv.py            Starts the app (native window, or --browser)
Ouvrir RehabLens.cmd      Double-click launcher for Windows
config/                   Exercise definitions and thresholds (YAML)
src/
  app_backend.py          Session flow: sign-in, pain, preview, exercise, report
  web_server.py           Local server behind the interface
  ui/                     The interface (HTML, CSS, JavaScript)
  pose_detector.py        MediaPipe pose model, with the zoom on the patient
  person_lock.py          Follows the patient only
  session_processor.py    Angles, posture checks and repetition counting per frame
  calibration.py          The patient's resting position
  state_machine.py        Rest, lift, hold, lower
  silhouette.py           The fitted guide silhouette and framing tips
  ai_report.py            Patient and physiotherapist reports, red flags, AI backends
  history_export.py       PDF and CSV export
  patient_store.py        Patient accounts and visits
  audio_feedback.py       Willy's voice (neural, offline Piper, or system voices)
assets/                   Willy's sprites and lines, silhouette images
models/                   Download script for the pose models and voices
tests/                    Automated tests (pytest)
tools/                    Benchmarks, rendering and licence scripts
docs/                     Licences, risk analysis, validation protocol
app_streamlit.py, demo.py Earlier Streamlit dashboard and simulation demo
record_clip.py, evaluate_dataset.py   Validation recording and evaluation tools
```

## Tests

```powershell
.\.env\Scripts\python.exe -m pytest tests -q
.\.env\Scripts\python.exe -m ruff check .
```

The tests use synthetic poses and rendered bodies, so they need no camera. Tests that need a
pose model or a voice are skipped with a clear reason until `models/download_models.py` has
run. GitHub Actions runs the lint and the tests on Windows and Linux for every push.

## Measurement and validation

- [docs/validation-protocol.md](docs/validation-protocol.md): how to check the angles against
  a goniometer, in English and French.
- [docs/reliability-and-evaluation.md](docs/reliability-and-evaluation.md): what has been
  measured so far and how to evaluate recorded clips (`record_clip.py`,
  `evaluate_dataset.py`).
- [docs/risk-analysis.md](docs/risk-analysis.md): risks and their controls, in the style of
  ISO 14971.

### Known limits

- One camera sees in 2D. A trunk turned toward or away from the camera changes the measured
  angle a little; the app asks the patient to face the camera (or stand side-on) and checks it.
- Very loose clothes, a dark room or a busy background lower the pose model's confidence.
- Side-on, the body is narrow in the picture and tracking can still drop for a moment. Short
  gaps are tolerated; long ones pause the count.

## Licences

Every library, model, voice, font and image the app uses, with its licence and whether it may
be shared, is listed in [docs/licences.md](docs/licences.md). In short:
- Willy's offline voice engine, Piper, is GPL-3.0.
- The English offline voice is non-commercial (CC BY-NC-SA 4.0).
- The French offline voice comes with its author's own conditions.

The default silhouette body has no known licence; licence-free CC0 bodies are included as an
alternative.

RehabLens's own code is under the [MIT licence](LICENSE). The third-party packages, models and
voices keep their own licences above: Piper and the voices are installed or downloaded separately,
not shipped in this repository.

### References

1. Google MediaPipe Pose Landmarker ([documentation](https://developers.google.com/mediapipe)), Apache 2.0.
2. NgoQuocBao1010/Exercise-Correction ([GitHub](https://github.com/NgoQuocBao1010/Exercise-Correction)), MIT: exercise-correction pipeline.
3. Pythonpreran/Posecheck-Pro ([GitHub](https://github.com/Pythonpreran/Posecheck-Pro)), MIT: joint-angle analysis and feedback.
4. Python-kunal/physio_app ([GitHub](https://github.com/Python-kunal/physio_app)), MIT: structure of a physiotherapy app.
5. sing1ee/my-pose ([GitHub](https://github.com/sing1ee/my-pose)), MIT: geometric normalisation of poses.
6. IEEE DataPort, "Shoulder Exercise Quality Dataset": annotated shoulder abduction videos, academic research access.
7. Piper and the Tom, Ryan and Siwis voices: see [docs/licences.md](docs/licences.md) and [models/voices/README.md](models/voices/README.md).
