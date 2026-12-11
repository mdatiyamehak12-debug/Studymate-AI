"""Phase 1 & Core API integration tests for StudyMate AI (without socketpair dependency)."""

from __future__ import annotations

from tests.test_all_phases import env_mods, make_request, make_sample_pdf, run_coro, FakeForm, FakeUpload, _resp_json


def test_phase1_smoke(env_mods):
    auth = env_mods["auth"]
    lib = env_mods["lib"]

    r = run_coro(auth.register(make_request("POST", json_body={
        "email": "p1@uni.edu", "password": "password123", "full_name": "Phase One",
    })))
    assert r.status_code == 201
    cookies = {"studymate_session": _resp_json(r)["token"]}

    folders = _resp_json(run_coro(lib.list_folders(make_request("GET", cookies=cookies))))["folders"]
    unit1 = next(f for f in folders if f["name"] == "Unit 1")
    form = FakeForm({"folder_id": str(unit1["id"]), "files": [FakeUpload("intro.pdf", make_sample_pdf())]})
    up = run_coro(lib.upload_documents(make_request("POST", cookies=cookies, form_data=form)))
    assert up.status_code == 201
