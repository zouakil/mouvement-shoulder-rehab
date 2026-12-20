"""Willy guides the pages: a welcome on the sign-in page, the sign-up form and the new code."""
from src.app_backend import RehabController
from tests.test_new_pipeline import _quick_config


def test_willy_welcomes_each_page_once_per_visit(tmp_path):
    ctrl = RehabController(_quick_config(), use_hardware=False, base_dir=tmp_path)
    try:
        ctrl.willy_hello("auth")
        assert "Willy" in ctrl._willy_said[0]
        said = ctrl._willy_said
        ctrl.willy_hello("auth")                       # a re-render does not repeat him
        assert ctrl._willy_said is said
        ctrl.willy_hello("signup")
        assert "Nice to meet you" in ctrl._willy_said[0]
        ctrl.willy_hello("nonsense")
        ctrl.signup_patient({"name": "Ada Test", "age": 50, "sex": "female", "arm": "left", "seated": True})
        assert "personal code" in ctrl._willy_said[0]
        ctrl.willy_hello("auth")                       # not on the sign-in page any more: quiet
        assert "personal code" in ctrl._willy_said[0]
        ctrl.logout()
        ctrl.willy_hello("auth")                       # a new visit: a new welcome
        assert "Willy" in ctrl._willy_said[0]
    finally:
        ctrl.close()
