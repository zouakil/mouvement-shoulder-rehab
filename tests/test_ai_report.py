"""End-of-session reports (src.ai_report), per-camera mirror, and chart visits."""
import datetime as dt
import json
import subprocess

from src import ai_report, patient_store, studio_devices
from src.history_export import write_pdf

NOW = dt.datetime(2026, 12, 20, 12, 0)


def _rec(exercise, start, best, pain=(2, 2), issues=(), stops=(), partial=False):
    reps = [{"n": i + 1, "peak_deg": best - i, "hold_s": 1.2, "rise_s": 2., "lower_s": 2.5,
             "quality": "correct", "issues": list(issues)} for i in range(2)]
    return {"exercise": exercise, "started_at": start, "pain_before": pain[0], "pain_after": pain[1],
            "totals": {"reps": 2, "best_peak_deg": best, "mean_peak_deg": best - .5}, "reps": reps,
            "resting_angle": 12., "stops": [{"reason": s} for s in stops], "partial": partial, "gentle": False}


EARLIER = [_rec("abduction", "2026-12-17T10:00:00", 80.), _rec("flexion", "2026-12-17T10:06:00", 70.)]


def test_the_facts_hold_no_identity_and_no_dates():
    facts = ai_report.session_facts([_rec("abduction", "2026-12-20T11:00:00", 85.)], EARLIER, arm="right", now=NOW)
    text = json.dumps(facts)
    assert "2026" not in text and "started_at" not in text and "name" not in text and "code" not in text
    assert facts["earlier_visits"][0]["days_ago"] == 3


def test_red_flags_come_from_rules():
    today = [_rec("abduction", "2026-12-20T11:00:00", 60., pain=(2, 6), stops=("pain",))]
    flags = ai_report.red_flags(ai_report.session_facts(today, EARLIER, now=NOW), "en")
    assert any("Pain rose" in f for f in flags)
    assert any("stopped because of pain" in f for f in flags)
    assert any("range down 20" in f for f in flags)


def test_builtin_patient_text_encourages_or_says_rest_and_never_flags():
    better = ai_report.builtin_reports(ai_report.session_facts([_rec("abduction", "2026-12-20T11:00:00", 88.)],
                                                               EARLIER, now=NOW), "en")
    assert "higher" in " ".join(better["patient"]) and better["physio"]["red_flags"] == []
    sore = ai_report.builtin_reports(ai_report.session_facts([_rec("abduction", "2026-12-20T11:00:00", 80., pain=(2, 5))],
                                                             EARLIER, now=NOW), "fr")
    assert "reposez" in " ".join(sore["patient"])
    assert not any("signal" in p.lower() or "alerte" in p.lower() for p in sore["patient"])


def _runner(answer, returncode=0):
    calls = []

    def run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, returncode, json.dumps({"status": "SUCCESS", "response": json.dumps(answer)}), "")
    run.calls = calls
    return run


AI_ANSWER = {"patient": ["Great work today, your arm moved smoothly."],
             "physio": {"summary": "Two clean movements.", "progress": "+5° over 3 days.",
                        "attention": ["Long hold, good control."], "suggestions": ["Consider keeping the plan."]}}


def test_the_ai_writes_the_words_but_the_rule_flags_stay():
    today = [_rec("abduction", "2026-12-20T11:00:00", 60., pain=(2, 5))]
    run = _runner(AI_ANSWER)
    reports = ai_report.make_reports(ai_report.session_facts(today, EARLIER, now=NOW), "en", runner=run)
    assert reports["source"] == "ai" and reports["patient"] == AI_ANSWER["patient"]
    assert reports["physio"]["summary"] == "Two clean movements."
    assert any("Pain rose" in f for f in reports["physio"]["red_flags"])
    cmd, kwargs = run.calls[0]
    assert "--sandbox" in cmd and "--json-schema" in cmd
    assert "mouvement-report-" in kwargs["cwd"]           # an empty folder, never the app's
    assert "Facts (anonymous)" in cmd[cmd.index("-p") + 1]


def test_medical_words_in_the_patients_text_fall_back_to_the_builtin_lines():
    bad = dict(AI_ANSWER, patient=["Take some ibuprofen and rest, it may be tendinitis."])
    today = [_rec("abduction", "2026-12-20T11:00:00", 88.)]
    reports = ai_report.make_reports(ai_report.session_facts(today, EARLIER, now=NOW), "en", runner=_runner(bad))
    assert "ibuprofen" not in " ".join(reports["patient"]) and reports["patient"]


def test_a_failed_or_garbled_agy_gives_the_builtin_report():
    facts = ai_report.session_facts([_rec("abduction", "2026-12-20T11:00:00", 88.)], EARLIER, now=NOW)
    assert ai_report.make_reports(facts, "en", runner=_runner(AI_ANSWER, returncode=1))["source"] == "builtin"

    def garbled(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, "not json", "")
    assert ai_report.make_reports(facts, "en", runner=garbled)["source"] == "builtin"

    def slow(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, 1)
    assert ai_report.make_reports(facts, "en", runner=slow)["source"] == "builtin"


def test_the_physio_pdf_carries_the_clinical_notes(tmp_path):
    today = _rec("abduction", "2026-12-20T11:00:00", 60., pain=(2, 6))
    reports = ai_report.builtin_reports(ai_report.session_facts([today], EARLIER, now=NOW), "en")
    today["report"] = {"source": "builtin", "physio": reports["physio"], "patient": reports["patient"]}
    path = tmp_path / "r.pdf"
    write_pdf(EARLIER + [today], path, language="en")
    assert path.stat().st_size > 1000


def test_the_controller_writes_and_keeps_both_reports(tmp_path):
    from tests.test_live_calm import _controller
    ctrl = _controller(tmp_path)
    try:
        ctrl._stop_active_exercise()
        ctrl.completed_records = {"abduction": _rec("abduction", "2026-12-20T11:00:00", 70.)}
        sdir = patient_store.patient_sessions_dir(ctrl.patient.code, tmp_path)
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "2026-12-20_110000.json").write_text(json.dumps(ctrl.completed_records["abduction"]), encoding="utf-8")
        state = ctrl.submit_pain_after(2)
        assert state["patient_report"]["status"] == "ready" and state["patient_report"]["lines"]
        assert "physio" not in json.dumps(state["patient_report"])
        saved = json.loads((sdir / "2026-12-20_110000.json").read_text(encoding="utf-8"))
        assert saved["report"]["source"] == "builtin" and "red_flags" in saved["report"]["physio"]
    finally:
        ctrl.close()


def test_each_camera_keeps_its_own_mirror(tmp_path):
    from src.app_backend import RehabController
    from tests.test_live_calm import _quick_config
    ctrl = RehabController(_quick_config(), use_hardware=False, base_dir=tmp_path)
    try:
        assert ctrl.mirror is True
        ctrl.switch_camera(1)
        ctrl.toggle_mirror()                     # the phone: unmirrored
        ctrl.switch_camera(0)
        assert ctrl.mirror is True               # the laptop camera kept its own setting
        ctrl.switch_camera(1)
        assert ctrl.mirror is False
    finally:
        ctrl.close()
    again = RehabController(_quick_config(), use_hardware=False, base_dir=tmp_path)
    try:
        assert again.camera_index == 1 and again.mirror is False   # next launch: the phone, unmirrored
        assert studio_devices.load(tmp_path)["mirror"]["1"] is False
    finally:
        again.close()


def test_the_chart_puts_one_visit_per_column(tmp_path):
    sdir = patient_store.patient_sessions_dir("999999", tmp_path)
    sdir.mkdir(parents=True)
    starts = [("abduction", "2026-12-19T15:39:33"), ("flexion", "2026-12-19T15:40:12"),
              ("abduction", "2026-12-19T21:45:54"), ("abduction", "2026-12-20T11:42:16"),
              ("flexion", "2026-12-20T11:43:03")]
    for i, (ex, start) in enumerate(starts):
        (sdir / f"s{i}.json").write_text(json.dumps(_rec(ex, start, 70.)), encoding="utf-8")
    visits = [(s["exercise"], s["visit"]) for s in patient_store.patient_history("999999", tmp_path)["sessions"]]
    assert visits == [("abduction", 1), ("flexion", 1), ("abduction", 2), ("abduction", 3), ("flexion", 3)]


# ---------------------------------------------------------------- choosing the AI: CLI or API
from types import SimpleNamespace  # noqa: E402

TEXT = json.dumps(AI_ANSWER)
FACTS = ai_report.session_facts([_rec("abduction", "2026-12-20T11:00:00", 85.)], EARLIER, now=NOW)


def test_the_backend_comes_from_the_environment():
    assert ai_report.ai_backend({}) == "agy"
    assert ai_report.ai_backend({"MOUVEMENT_AI": "on"}) == "agy"
    assert ai_report.ai_backend({"MOUVEMENT_AI": "ChatGPT"}) == "openai"
    assert ai_report.ai_backend({"MOUVEMENT_AI": "anthropic"}) == "claude"
    assert ai_report.ai_backend({"MOUVEMENT_AI": "gemini"}) == "gemini"
    assert ai_report.ai_backend({"MOUVEMENT_AI": "something else"}) == "off"


def test_any_command_line_gets_the_prompt_on_stdin_and_nothing_else():
    seen = {}

    def run(argv, **kw):
        seen.update(argv=argv, stdin=kw["input"], cwd=kw["cwd"])
        return subprocess.CompletedProcess(argv, 0, stdout="Here it is:\n```json\n" + TEXT + "\n```", stderr="")
    env = {"MOUVEMENT_AI": "cli", "MOUVEMENT_AI_CMD": "gemini --quiet"}
    reports = ai_report.make_reports(FACTS, "en", runner=run, env=env)
    assert reports["source"] == "ai" and seen["argv"] == ["gemini", "--quiet"]
    assert "Facts (anonymous)" in seen["stdin"] and "mouvement-report-" in seen["cwd"]
    assert ai_report.make_reports(FACTS, "en", runner=run, env={"MOUVEMENT_AI": "cli"})["source"] == "builtin"


def _claude(text, stop="end_turn"):
    calls = []

    def create(**kw):
        calls.append(kw)
        return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=text)])
    return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create))), calls


def test_the_claude_api_writes_the_words_and_a_refusal_falls_back():
    client, calls = _claude(TEXT)
    reports = ai_report.make_reports(FACTS, "en", client=client, env={"MOUVEMENT_AI": "claude"})
    assert reports["source"] == "ai" and calls[0]["model"] == ai_report.CLAUDE_MODEL
    refused, _ = _claude("", stop="refusal")
    assert ai_report.make_reports(FACTS, "en", client=refused, env={"MOUVEMENT_AI": "claude"})["source"] == "builtin"


def test_openai_and_gemini_need_a_model_name_and_answer_in_json():
    openai_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **kw: SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=TEXT))]))))
    gemini_client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kw: SimpleNamespace(text=TEXT)))
    for name, client in (("openai", openai_client), ("gemini", gemini_client)):
        assert ai_report.make_reports(FACTS, "en", client=client, env={"MOUVEMENT_AI": name})["source"] == "builtin"
        env = {"MOUVEMENT_AI": name, "MOUVEMENT_AI_MODEL": "some-model"}
        assert ai_report.make_reports(FACTS, "en", client=client, env=env)["source"] == "ai"


def test_an_api_error_or_a_missing_sdk_falls_back_to_the_builtin_text():
    def boom(**kw):
        raise RuntimeError("no key")
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=boom)))
    assert ai_report.make_reports(FACTS, "en", client=client, env={"MOUVEMENT_AI": "claude"})["source"] == "builtin"
    env = {"MOUVEMENT_AI": "openai", "MOUVEMENT_AI_MODEL": "m"}   # openai SDK not installed here
    assert ai_report.make_reports(FACTS, "en", env=env)["source"] == "builtin"


def test_the_patient_hears_about_a_lower_day_gently_and_gets_a_tip_of_their_own():
    today = [_rec("abduction", "2026-12-20T11:00:00", 72., issues=("maintien trop court",))]
    report = ai_report.builtin_reports(ai_report.session_facts(today, EARLIER, now=NOW), "en")
    text = " ".join(report["patient"])
    assert "less high than last time (8° lower)" in text and "physiotherapist will see it" in text
    assert "count to two" in text                       # their own issue: the hold was too short
    assert not ai_report.PATIENT_FORBIDDEN.search(text)
    fr = " ".join(ai_report.builtin_reports(ai_report.session_facts(today, EARLIER, now=NOW), "fr")["patient"])
    assert "moins haut" in fr and "comptez jusqu'à deux" in fr


def test_no_tip_from_a_single_movement_and_none_when_pain_went_up():
    one = [_rec("abduction", "2026-12-20T11:00:00", 85.)]
    one[0]["reps"][0]["issues"] = ["coude plie"]           # only once: not a pattern
    assert ai_report.technique_tip(ai_report.session_facts(one, EARLIER, now=NOW), "en") is None
    sore = [_rec("abduction", "2026-12-20T11:00:00", 85., pain=(2, 5), issues=("coude plie",))]
    text = " ".join(ai_report.builtin_reports(ai_report.session_facts(sore, EARLIER, now=NOW), "en")["patient"])
    assert "rest" in text and "elbow" not in text
