"""End-of-session reports: one for the patient, one for the physiotherapist.

They do not say the same things. The patient gets encouragement and, when the shoulder is more
sore, the advice to rest; never a diagnosis, a medicine or a new exercise. The physio gets the
facts, the red flags and what needs attention.

The red flags are computed here, by fixed rules, and always reach the physio whatever the AI
writes. The wording can be asked of an AI, chosen with the MOUVEMENT_AI environment variable:

    agy      the Antigravity command line, signed in on this computer (the default)
    cli      any other command line that reads the prompt on stdin and prints the answer:
             MOUVEMENT_AI_CMD, e.g. "claude -p", "gemini", "codex exec -"
    claude   the Anthropic API  (pip install anthropic;     ANTHROPIC_API_KEY or `ant auth login`)
    openai   the OpenAI API     (pip install openai;        OPENAI_API_KEY, MOUVEMENT_AI_MODEL)
    gemini   the Gemini API     (pip install google-genai;  GEMINI_API_KEY, MOUVEMENT_AI_MODEL)
    off      never: the built-in text only

Only anonymous numbers leave the computer: no name, no patient code, no date (earlier visits
are "N days ago"). When the AI is missing, offline, slow or answers badly, the built-in text
is used instead.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile

AGY_TIMEOUT_SEC = 45   # with low effort agy answers in about 8 s; the default effort takes a minute
AI_TIMEOUT_SEC = 45    # any other command line or API
CLAUDE_MODEL = "claude-opus-5-5"   # MOUVEMENT_AI_MODEL overrides it
BACKENDS = ("agy", "cli", "claude", "openai", "gemini", "off")
PAIN_RISE_FLAG = 2        # pain after minus pain before: a rise this big is a red flag
PAIN_HIGH_FLAG = 7        # pain at or above this, before or after
ROM_DROP_FLAG_DEG = 15.   # best height this much below the last visit's
COMPENSATION_REPEAT = 2   # the same posture issue on this many movements of the visit

# Words the patient's text must never contain: diagnosis, medicine, injury, procedures.
PATIENT_FORBIDDEN = re.compile(
    r"diagnos|m[ée]dicament|medic(ation|ine)|pill|comprim|ibuprof|parac[ée]tamol|dolipran|aspirin|"
    r"anti-?inflam|opio|cortico|inject|infiltr|chirurg|surg|op[ée]ration|rupture|d[ée]chir|tear|"
    r"tendin|tendon|fracture|lu?xation|disloc|arthros|arthrit|capsul|bursit|dose|dosage|mg\b",
    re.IGNORECASE)

DIP_DEG = 5.   # best height this much below the last visit: told to the patient, gently

# How-to tips from what the app saw in this patient's movements: how to do the movement, never
# medical advice. The most frequent issue of the visit (on 2+ movements) gives one tip.
TECHNIQUE_TIPS = {
    "en": {"maintien trop court": "At the top, count to two before lowering: that pause is what makes a movement count.",
           "montee trop rapide": "Lift more slowly, as if the arm were floating up.",
           "descente trop rapide": "Lower the arm slowly, as if you were braking it.",
           "haussement d'epaule excessif": "Keep your shoulder low, away from your ear, while the arm goes up.",
           "inclinaison du tronc": "Keep your back straight and still: only the arm moves.",
           "coude plie": "Keep your elbow straight, the arm long, all the way up.",
           "bras projete vers l'avant (hors plan)": "Keep the arm in line with your body, not drifting forward.",
           "mouvement saccade (manque de fluidite)": "Aim for one smooth, steady movement rather than in steps."},
    "fr": {"maintien trop court": "En haut, comptez jusqu'à deux avant de redescendre : c'est cette pause qui fait compter le mouvement.",
           "montee trop rapide": "Montez plus lentement, comme si le bras flottait.",
           "descente trop rapide": "Redescendez lentement, comme si vous freiniez le bras.",
           "haussement d'epaule excessif": "Gardez l'épaule basse, loin de l'oreille, pendant que le bras monte.",
           "inclinaison du tronc": "Gardez le dos droit et immobile : seul le bras bouge.",
           "coude plie": "Gardez le coude tendu, le bras bien long, jusqu'en haut.",
           "bras projete vers l'avant (hors plan)": "Gardez le bras dans l'alignement du corps, sans partir vers l'avant.",
           "mouvement saccade (manque de fluidite)": "Cherchez un seul mouvement régulier, plutôt que par à-coups."},
}


def technique_tip(facts: dict, language: str = "fr") -> str | None:
    """One how-to tip from the visit's most frequent movement issue (on 2+ movements), or None."""
    counts = {}
    for ex in facts["exercises"]:
        for move in ex["movements"]:
            for issue in set(move["issues"]):
                counts[issue] = counts.get(issue, 0) + 1
    tips = TECHNIQUE_TIPS["fr" if language == "fr" else "en"]
    known = [(n, issue) for issue, n in counts.items() if issue in tips and n >= COMPENSATION_REPEAT]
    return tips[max(known)[1]] if known else None


ISSUE_WORDS = {
    "en": {"amplitude insuffisante": "range below target", "elevation excessive": "raised too high",
           "haussement d'epaule excessif": "shoulder shrug", "inclinaison du tronc": "trunk lean",
           "coude plie": "bent elbow", "bras projete vers l'avant (hors plan)": "arm out of plane",
           "mouvement saccade (manque de fluidite)": "jerky movement", "montee trop rapide": "lift too fast",
           "maintien trop court": "hold too short", "descente trop rapide": "lowering too fast"},
    "fr": {"amplitude insuffisante": "amplitude insuffisante", "elevation excessive": "élévation excessive",
           "haussement d'epaule excessif": "haussement d'épaule", "inclinaison du tronc": "inclinaison du tronc",
           "coude plie": "coude plié", "bras projete vers l'avant (hors plan)": "bras hors du plan",
           "mouvement saccade (manque de fluidite)": "mouvement saccadé", "montee trop rapide": "montée trop rapide",
           "maintien trop court": "maintien trop court", "descente trop rapide": "descente trop rapide"},
}
EXERCISE_WORDS = {"en": {"abduction": "abduction (arm to the side)", "flexion": "flexion (arm forward)"},
                  "fr": {"abduction": "abduction (bras sur le côté)", "flexion": "flexion (bras devant)"}}


def _date(record):
    try:
        return dt.datetime.fromisoformat(str(record.get("started_at", "")))
    except ValueError:
        return None


def _num(value, digits=1):
    return None if value is None else round(float(value), digits)


# ------------------------------------------------------------------ the facts (anonymous)
def session_facts(today: list[dict], earlier: list[dict], *, arm: str = "", seated: bool = False,
                  now: dt.datetime | None = None) -> dict:
    """What happened, as numbers only. `today`: this visit's session records; `earlier`: older ones."""
    now = now or dt.datetime.now()
    pain_before = next((r.get("pain_before") for r in today if r.get("pain_before") is not None), None)
    pain_after = next((r.get("pain_after") for r in reversed(today) if r.get("pain_after") is not None), None)
    exercises = []
    for r in today:
        totals = r.get("totals") or {}
        exercises.append({
            "exercise": r.get("exercise", "abduction"),
            "best_peak_deg": _num(totals.get("best_peak_deg")),
            "mean_peak_deg": _num(totals.get("mean_peak_deg")),
            "resting_angle_deg": _num(r.get("resting_angle")),
            "stopped_early": bool(r.get("partial")),
            "stops": [s.get("reason") for s in r.get("stops") or [] if isinstance(s, dict)],
            "gentle_mode": bool(r.get("gentle")),
            "movements": [{"peak_deg": _num(m.get("peak_deg")), "hold_s": _num(m.get("hold_s")),
                           "lift_s": _num(m.get("rise_s")), "lower_s": _num(m.get("lower_s")),
                           "quality": m.get("quality"), "issues": list(m.get("issues") or [])}
                          for m in r.get("reps") or []],
        })
    history = []
    for r in earlier[-12:]:
        when = _date(r)
        history.append({"days_ago": None if when is None else max(0, (now.date() - when.date()).days),
                        "exercise": r.get("exercise", "abduction"),
                        "best_peak_deg": _num((r.get("totals") or {}).get("best_peak_deg")),
                        "pain_before": r.get("pain_before"), "pain_after": r.get("pain_after")})
    return {"arm": arm, "posture": "seated" if seated else "standing", "progressive_range": True,
            "pain_before": pain_before, "pain_after": pain_after, "exercises": exercises, "earlier_visits": history}


def _last_best(facts, exercise):
    for visit in reversed(facts["earlier_visits"]):
        if visit["exercise"] == exercise and visit["best_peak_deg"] is not None:
            return visit["best_peak_deg"]
    return None


# ------------------------------------------------------------------ fixed rules
def red_flags(facts: dict, language: str = "fr") -> list[str]:
    """What the physio must see, decided by rules (never left to the AI)."""
    fr = language == "fr"
    flags = []
    before, after = facts["pain_before"], facts["pain_after"]
    if before is not None and after is not None and after - before >= PAIN_RISE_FLAG:
        flags.append(f"Douleur en hausse pendant la séance : {before}/10 → {after}/10." if fr
                     else f"Pain rose during the session: {before}/10 → {after}/10.")
    worst = max([p for p in (before, after) if p is not None], default=None)
    if worst is not None and worst >= PAIN_HIGH_FLAG:
        flags.append(f"Douleur élevée signalée ({worst}/10)." if fr else f"High pain reported ({worst}/10).")
    for ex in facts["exercises"]:
        name = EXERCISE_WORDS["fr" if fr else "en"].get(ex["exercise"], ex["exercise"])
        if "pain" in ex["stops"]:
            flags.append(f"{name} : séance arrêtée pour douleur." if fr else f"{name}: session stopped because of pain.")
        last = _last_best(facts, ex["exercise"])
        if last is not None and ex["best_peak_deg"] is not None and last - ex["best_peak_deg"] >= ROM_DROP_FLAG_DEG:
            flags.append(f"{name} : amplitude en baisse de {last - ex['best_peak_deg']:.0f}° par rapport à la visite précédente "
                         f"({last:.0f}° → {ex['best_peak_deg']:.0f}°)." if fr else
                         f"{name}: range down {last - ex['best_peak_deg']:.0f}° from the previous visit "
                         f"({last:.0f}° → {ex['best_peak_deg']:.0f}°).")
    return flags


def attention_points(facts: dict, language: str = "fr") -> list[str]:
    """Less urgent: repeated compensations, movements that did not count, very fast phases."""
    lang = "fr" if language == "fr" else "en"
    points = []
    for ex in facts["exercises"]:
        name = EXERCISE_WORDS[lang].get(ex["exercise"], ex["exercise"])
        counts = {}
        for m in ex["movements"]:
            for issue in m["issues"]:
                counts[issue] = counts.get(issue, 0) + 1
        for issue, n in counts.items():
            if n >= COMPENSATION_REPEAT:
                word = ISSUE_WORDS[lang].get(str(issue).lower(), issue)
                points.append(f"{name} : {word} sur {n} mouvements." if lang == "fr" else f"{name}: {word} on {n} movements.")
        if ex["stopped_early"] and "pain" not in ex["stops"]:
            points.append(f"{name} : exercice non terminé." if lang == "fr" else f"{name}: exercise not finished.")
    return points


def builtin_reports(facts: dict, language: str = "fr") -> dict:
    """The reports written by the app itself (no AI): plain, factual, always available."""
    fr = language == "fr"
    lang = "fr" if fr else "en"
    before, after = facts["pain_before"], facts["pain_after"]
    pain_up = before is not None and after is not None and after - before >= PAIN_RISE_FLAG
    patient, progress, ups, dips = [], [], [], []
    for ex in facts["exercises"]:
        best, last = ex["best_peak_deg"], _last_best(facts, ex["exercise"])
        name = EXERCISE_WORDS[lang].get(ex["exercise"], ex["exercise"]).split(" (")[0]
        if best is None:
            continue
        if last is None:
            progress.append(f"{name} : {best:.0f}° (première mesure)." if fr else f"{name}: {best:.0f}° (first measure).")
        else:
            progress.append(f"{name} : {best:.0f}° (visite précédente {last:.0f}°, {best - last:+.0f}°)." if fr
                            else f"{name}: {best:.0f}° (previous visit {last:.0f}°, {best - last:+.0f}°).")
            if best - last >= 3:
                ups.append((best - last, name.lower()))
            elif last - best >= DIP_DEG:
                dips.append((last - best, name.lower()))
    if pain_up:
        patient.append("Votre épaule est plus douloureuse qu'au début : reposez-la aujourd'hui."
                       if fr else "Your shoulder is more sore than at the start: give it a rest today.")
        patient.append("Si la douleur ne passe pas, parlez-en à votre kinésithérapeute."
                       if fr else "If the pain doesn't settle, tell your physiotherapist.")
    else:
        if ups:
            gain, name = max(ups)
            patient.append(f"Votre bras est monté {gain:.0f}° plus haut qu'à la dernière séance en {name}. Bravo !"
                           if fr else f"Your arm went {gain:.0f}° higher than last time in {name}. Well done!")
        if dips:
            # Honest, without alarm: a lower day happens, and the physio sees it in their report.
            drop, name = max(dips)
            patient.append(f"En {name}, le bras est monté un peu moins haut que la dernière fois ({drop:.0f}° de moins). "
                           "Ça arrive ; votre kinésithérapeute le verra dans son compte rendu."
                           if fr else f"In {name}, your arm went a little less high than last time ({drop:.0f}° lower). "
                           "That happens; your physiotherapist will see it in their report.")
        tip = technique_tip(facts, language)
        if tip:
            patient.append(tip)
        if not patient:
            patient.append("Belle séance, tout en douceur. La régularité, c'est ce qui compte."
                           if fr else "Nice, gentle session. Doing it regularly is what counts.")
        if len(patient) < 2:
            patient.append("À la prochaine séance, au même rythme tranquille." if fr else "See you next session, at the same easy pace.")
    reps = sum(len(ex["movements"]) for ex in facts["exercises"])
    summary = (f"{reps} mouvements enregistrés, douleur {before if before is not None else '-'}/10 → "
               f"{after if after is not None else '-'}/10." if fr else
               f"{reps} movements recorded, pain {before if before is not None else '-'}/10 → "
               f"{after if after is not None else '-'}/10.")
    return {"source": "builtin", "patient": patient[:3],
            "physio": {"summary": summary, "progress": " ".join(progress), "red_flags": red_flags(facts, language),
                       "attention": attention_points(facts, language), "suggestions": []}}


# ------------------------------------------------------------------ the AI (agy)
SCHEMA = {
    "type": "object",
    "properties": {
        "patient": {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 3},
        "physio": {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "progress": {"type": "string"},
                "attention": {"type": "array", "items": {"type": "string"}},
                "suggestions": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["summary", "progress", "attention", "suggestions"],
        },
    },
    "required": ["patient", "physio"],
}


def _prompt(facts: dict, flags: list[str], language: str) -> str:
    lang = "French (use 'vous', and no words that change with the patient's gender)" if language == "fr" else "English"
    return f"""You write two short end-of-session reports for a home shoulder-rehabilitation app.
The app measured the movements below with a webcam. Write in {lang}. Use only these facts; never invent numbers.
Heights are progressive: any pain-free height is a good movement, beating the old best is a bonus.

1. "patient": 1 to 3 short, warm sentences for the patient (at most 25 words each), personal to this
   session, not generic.
   - Be honest about the trend versus earlier visits: praise a higher arm; if the arm went lower than last
     time, say so gently and without alarm (it happens, the physiotherapist will see it).
   - Add at most one how-to tip on HOW they did the movement, taken from the issues seen in their movements
     (e.g. pause at the top, lift or lower more slowly, keep the shoulder low, back straight, elbow straight).
   - If pain went up, tell them to rest the shoulder today and to tell their physiotherapist if it does not
     settle; then no tip.
   Never give medical advice: no diagnosis, no cause for a lower result, no medicine, no injury names, no new
   exercise, no numbers of repetitions to do. Do not mention red flags or technical terms.

2. "physio": for the physiotherapist, concise and clinical.
   "summary": 1-2 sentences on the session. "progress": the trend versus earlier visits (degrees, days ago).
   "attention": observations from the data worth checking (compensations, timing, hold, resting angle,
   consistency), each one line. "suggestions": at most 3 points the physio may consider for the plan,
   phrased as suggestions to a professional, not orders.
   These red flags were already found by the app and are shown to the physio separately; you may refer to
   them but do not repeat them as attention points: {json.dumps(flags, ensure_ascii=False)}

Answer with the JSON object only.

Facts (anonymous):
{json.dumps(facts, ensure_ascii=False)}"""


def agy_path() -> str | None:
    return shutil.which("agy")


def _parse(stdout: str) -> dict | None:
    try:
        outer = json.loads(stdout)
    except ValueError:
        return None
    if not isinstance(outer, dict) or outer.get("status") not in (None, "SUCCESS"):
        return None
    if isinstance(outer.get("structured_output"), dict):
        return outer["structured_output"]  # already checked against the schema by agy
    text = outer.get("response", outer) if isinstance(outer.get("response", outer), str) else None
    if text is None:
        return None
    text = re.sub(r"^```(?:json)?\s*|\s*```\s*$", "", text.strip())
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _clean(data: dict) -> dict | None:
    """Keep a well-formed answer only; the patient's part must stay free of medical advice."""
    patient = data.get("patient")
    physio = data.get("physio")
    if not isinstance(patient, list) or not isinstance(physio, dict):
        return None
    patient = [str(p).strip() for p in patient if str(p).strip()][:3]
    if not patient or any(PATIENT_FORBIDDEN.search(p) or len(p) > 220 for p in patient):
        patient = None  # replaced by the built-in lines

    def lines(key, most):
        value = physio.get(key)
        return [str(v).strip()[:300] for v in value if str(v).strip()][:most] if isinstance(value, list) else []

    return {"patient": patient,
            "physio": {"summary": str(physio.get("summary") or "").strip()[:600],
                       "progress": str(physio.get("progress") or "").strip()[:600],
                       "attention": lines("attention", 6), "suggestions": lines("suggestions", 3)}}


def ask_agy(facts: dict, flags: list[str], language: str, *, runner=subprocess.run,
            timeout: float = AGY_TIMEOUT_SEC) -> dict | None:
    """The AI's answer, or None. agy runs in an empty folder and in its sandbox: it only reads the
    prompt, never the app or the patient files."""
    exe = agy_path() if runner is subprocess.run else "agy"
    if exe is None:
        return None
    with tempfile.TemporaryDirectory(prefix="mouvement-report-") as empty:
        schema_path = os.path.join(empty, "schema.json")
        with open(schema_path, "w", encoding="utf-8") as file:
            json.dump(SCHEMA, file)
        try:
            done = runner([exe, "-p", _prompt(facts, flags, language), "--output-format", "json",
                           "--json-schema", schema_path, "--sandbox", "--disable-slash-commands", "--effort", "low",
                           "--print-timeout", f"{int(timeout)}s"],
                          cwd=empty, capture_output=True, text=True, encoding="utf-8", timeout=timeout + 15,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            return None
    if getattr(done, "returncode", 1) != 0:
        return None
    data = _parse(done.stdout or "")
    return _clean(data) if data else None


def ai_backend(env=None) -> str:
    """Which AI writes the reports (MOUVEMENT_AI); unknown values mean off."""
    value = (os.environ if env is None else env).get("MOUVEMENT_AI", "agy").strip().lower()
    value = {"on": "agy", "": "agy", "anthropic": "claude", "chatgpt": "openai", "google": "gemini"}.get(value, value)
    return value if value in BACKENDS else "off"


def _answer(text: str | None) -> dict | None:
    if not text:
        return None
    data = _parse(json.dumps({"response": text}))
    return _clean(data) if data else None


def ask_cli(facts: dict, flags: list[str], language: str, command: str, *, runner=subprocess.run,
            timeout: float = AI_TIMEOUT_SEC) -> dict | None:
    """Any AI command line: the prompt goes in on stdin, the JSON answer comes back on stdout.
    It runs in an empty folder, so it cannot read the app or the patient files."""
    try:
        argv = shlex.split(command, posix=os.name != "nt")
    except ValueError:
        return None
    if not argv or (runner is subprocess.run and shutil.which(argv[0]) is None):
        return None
    with tempfile.TemporaryDirectory(prefix="mouvement-report-") as empty:
        try:
            done = runner(argv, input=_prompt(facts, flags, language), cwd=empty, capture_output=True,
                          text=True, encoding="utf-8", timeout=timeout,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            return None
    if getattr(done, "returncode", 1) != 0:
        return None
    out = (done.stdout or "").strip()
    data = _parse(out)   # some command lines wrap the answer in a JSON envelope
    if data is None:
        start, end = out.find("{"), out.rfind("}")
        return _answer(out[start:end + 1]) if start >= 0 < end else None
    return _clean(data)


SYSTEM = "You write short, factual reports for a shoulder-rehabilitation app. Answer with JSON only."


def ask_api(facts: dict, flags: list[str], language: str, backend: str, *, client=None,
            model: str | None = None, timeout: float = AI_TIMEOUT_SEC) -> dict | None:
    """The answer of an AI API (Claude, OpenAI or Gemini), or None. Each SDK is optional and reads
    its own key from the environment; nothing is installed or stored by RehabLens."""
    model = model or os.environ.get("MOUVEMENT_AI_MODEL") or (CLAUDE_MODEL if backend == "claude" else None)
    if model is None:
        return None   # OpenAI and Gemini: the model must be chosen (MOUVEMENT_AI_MODEL)
    prompt = _prompt(facts, flags, language)
    try:
        if backend == "claude":
            if client is None:
                import anthropic
                client = anthropic.Anthropic(timeout=timeout, max_retries=1)
            reply = client.beta.messages.create(
                model=model, max_tokens=16000, system=SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                output_config={"effort": "low"},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default")
            if reply.stop_reason != "end_turn":
                return None
            text = "".join(block.text for block in reply.content if block.type == "text")
        elif backend == "openai":
            if client is None:
                import openai
                client = openai.OpenAI(timeout=timeout, max_retries=1)
            reply = client.chat.completions.create(
                model=model, response_format={"type": "json_object"},
                messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}])
            text = reply.choices[0].message.content
        elif backend == "gemini":
            if client is None:
                from google import genai
                client = genai.Client()
            reply = client.models.generate_content(
                model=model, contents=prompt,
                config={"system_instruction": SYSTEM, "response_mime_type": "application/json"})
            text = reply.text
        else:
            return None
    except Exception:  # SDK missing, no key, offline, quota, refusal...: the built-in text is used
        return None
    return _answer(text)


def ask_ai(facts: dict, flags: list[str], language: str, *, runner=subprocess.run, client=None,
           env=None) -> dict | None:
    env = os.environ if env is None else env
    backend = ai_backend(env)
    if backend == "agy":
        return ask_agy(facts, flags, language, runner=runner)
    if backend == "cli":
        return ask_cli(facts, flags, language, env.get("MOUVEMENT_AI_CMD", ""), runner=runner)
    if backend in ("claude", "openai", "gemini"):
        return ask_api(facts, flags, language, backend, client=client, model=env.get("MOUVEMENT_AI_MODEL"))
    return None


def make_reports(facts: dict, language: str = "fr", *, use_ai: bool = True, runner=subprocess.run,
                 client=None, env=None) -> dict:
    """Both reports. The rule-based red flags always stay; the AI only writes the wording."""
    base = builtin_reports(facts, language)
    if not use_ai:
        return base
    flags = base["physio"]["red_flags"]
    ai = ask_ai(facts, flags, language, runner=runner, client=client, env=env)
    if ai is None:
        return base
    physio = dict(ai["physio"], red_flags=flags,
                  attention=ai["physio"]["attention"] or base["physio"]["attention"])
    return {"source": "ai", "patient": ai["patient"] or base["patient"], "physio": physio}
