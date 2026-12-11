"""Comprehensive Phase 1–5 backend & integration tests for StudyMate AI."""

from __future__ import annotations

import importlib
import io
import json
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from starlette.requests import Request


def run_coro(coro):
    """Drive an async coroutine to completion without spawning an OS socketpair."""
    result = None
    while True:
        try:
            coro.send(None)
        except StopIteration as stop:
            return stop.value


def make_request(
    method: str = "GET",
    path: str = "/",
    *,
    json_body: Any = None,
    query: str = "",
    cookies: dict[str, str] | None = None,
    path_params: dict[str, Any] | None = None,
    form_data: dict[str, Any] | None = None,
) -> Request:
    headers = []
    body_bytes = b""
    if json_body is not None:
        body_bytes = json.dumps(json_body).encode("utf-8")
        headers.append((b"content-type", b"application/json"))
    if cookies:
        cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items())
        headers.append((b"cookie", cookie_str.encode("latin-1")))

    scope = {
        "type": "http",
        "method": method,
        "path": path,
        "query_string": query.encode("latin-1"),
        "headers": headers,
        "path_params": path_params or {},
    }

    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body_bytes, "more_body": False}
        return {"type": "http.request", "body": b"", "more_body": False}

    req = Request(scope, receive)
    if form_data is not None:
        async def _fake_form():
            return form_data
        req.form = _fake_form  # type: ignore[method-assign]
    return req


class FakeUpload:
    def __init__(self, filename: str, data: bytes):
        self.filename = filename
        self._data = data

    async def read(self) -> bytes:
        return self._data


class FakeForm(dict):
    def getlist(self, key: str):
        v = self.get(key)
        if v is None:
            return []
        return v if isinstance(v, list) else [v]


def make_sample_pdf(text: str = "Bioreactor impeller and sparger enable oxygen transfer in fermentation.") -> bytes:
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1") + stream + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    header = b"%PDF-1.4\n"
    offsets = []
    body = bytearray(header)
    for obj in objs:
        offsets.append(len(body))
        body.extend(obj)
    xref_pos = len(body)
    body.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets:
        body.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    body.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1"))
    return bytes(body)


@pytest.fixture()
def env_mods(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_studymate.db"
    storage_dir = tmp_path / "storage"
    monkeypatch.setenv("STUDYMATE_DB_PATH", str(db_path))
    monkeypatch.setenv("STUDYMATE_STORAGE_DIR", str(storage_dir))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    import backend.config as cfg
    import backend.database as db
    import backend.security as sec
    import backend.ai_service as ai_s
    import backend.deps as deps
    import backend.routes.auth_routes as auth_r
    import backend.routes.library_routes as lib_r
    import backend.routes.studio_routes as studio_r
    import backend.routes.tutor_routes as tutor_r
    import backend.routes.practice_routes as prac_r
    import backend.routes.media_revision_routes as media_r
    import backend.routes.social_research_routes as soc_r

    for m in (cfg, db, sec, ai_s, deps, auth_r, lib_r, studio_r, tutor_r, prac_r, media_r, soc_r):
        importlib.reload(m)
    db.init_db()
    return {
        "auth": auth_r,
        "lib": lib_r,
        "studio": studio_r,
        "tutor": tutor_r,
        "prac": prac_r,
        "media": media_r,
        "soc": soc_r,
        "db": db,
    }


def _resp_json(resp) -> dict[str, Any]:
    return json.loads(resp.body.decode("utf-8"))


def test_phase1_to_5_end_to_end(env_mods):
    auth = env_mods["auth"]
    lib = env_mods["lib"]
    studio = env_mods["studio"]
    tutor = env_mods["tutor"]
    prac = env_mods["prac"]
    media = env_mods["media"]
    soc = env_mods["soc"]

    # ---- PHASE 1: Auth, Folders, PDF Upload, Extraction, Search, StudyVerse ----
    r = run_coro(auth.register(make_request("POST", "/api/auth/register", json_body={
        "email": "scholar@uni.edu",
        "password": "password123",
        "full_name": "Meera Nair",
        "university": "BioTech University",
        "major": "Biotechnology",
    })))
    assert r.status_code == 201
    reg_data = _resp_json(r)
    token = reg_data["token"]
    cookies = {"studymate_session": token}

    # Verify starter folders
    r = run_coro(lib.list_folders(make_request("GET", "/api/library/folders", cookies=cookies)))
    folders = _resp_json(r)["folders"]
    assert any(f["name"] == "Biotechnology" for f in folders)
    unit1 = next(f for f in folders if f["name"] == "Unit 1")

    # Reject non-PDF
    bad_form = FakeForm({"folder_id": str(unit1["id"]), "files": [FakeUpload("evil.exe", b"MZ123")]})
    r = run_coro(lib.upload_documents(make_request("POST", "/api/library/documents/upload", cookies=cookies, form_data=bad_form)))
    assert r.status_code == 400

    # Upload real PDF
    pdf_bytes = make_sample_pdf("Bioreactor impeller and sparger enable oxygen transfer in fermentation.")
    good_form = FakeForm({
        "folder_id": str(unit1["id"]),
        "tags": "bioprocess,unit1",
        "description": "Lecture 1",
        "files": [FakeUpload("Bioreactor_Lecture.pdf", pdf_bytes)],
    })
    r = run_coro(lib.upload_documents(make_request("POST", "/api/library/documents/upload", cookies=cookies, form_data=good_form)))
    assert r.status_code == 201
    doc = _resp_json(r)["documents"][0]
    assert doc["page_count"] == 1
    assert doc["extracted_text_status"] == "extracted"

    # Search & Sort
    r = run_coro(lib.list_documents(make_request("GET", "/api/library/documents", query="q=bioreactor&sort=name_asc", cookies=cookies)))
    assert len(_resp_json(r)["documents"]) == 1

    # Extracted text check
    r = run_coro(lib.get_document_extracted_text(make_request("GET", cookies=cookies, path_params={"doc_id": doc["id"]})))
    assert "sparger" in _resp_json(r)["chunks"][0]["content"]

    # StudyVerse preferences save
    r = run_coro(auth.update_preferences(make_request("PUT", cookies=cookies, json_body={
        "theme_id": "hogwarts-library", "font_family": "Playfair Display", "bg_blur": 6,
    })))
    assert _resp_json(r)["preferences"]["theme_id"] == "hogwarts-library"

    # ---- PHASE 2: Honest AI Status + Mocked Configured AI Flow ----
    r = run_coro(studio.generate_smart_notes(make_request("POST", cookies=cookies, json_body={"document_id": doc["id"], "mode": "smart_notes"})))
    assert r.status_code == 503
    assert _resp_json(r)["code"] == "AI_NOT_CONFIGURED"

    # Configure encrypted key & verify secret is NOT returned in public status
    r = run_coro(auth.update_integrations(make_request("PUT", cookies=cookies, json_body={
        "ai_provider": "gemini", "gemini_api_key": "fake-test-key-for-mocking",
    })))
    integ = _resp_json(r)["integrations"]
    assert integ["llm_configured"] is True
    assert "fake-test-key-for-mocking" not in json.dumps(integ)

    # Mock LLM output for Smart Notes & Tutor RAG
    with patch("backend.routes.studio_routes.generate_text", new=AsyncMock(return_value={
        "title": "Bioreactor Smart Notes",
        "content_markdown": "# Bioreactor\n## Impeller & Sparger\nEssential for **oxygen transfer**.",
        "definitions": [{"term": "Sparger", "definition": "Air injector"}],
        "examples": ["Penicillin fermentation"],
    })):
        r = run_coro(studio.generate_smart_notes(make_request("POST", cookies=cookies, json_body={"document_id": doc["id"], "mode": "smart_notes"})))
        assert r.status_code == 201
        note = _resp_json(r)["note"]
        assert note["folder_id"] == unit1["id"]

    with patch("backend.routes.tutor_routes.generate_text", new=AsyncMock(return_value={
        "answer_markdown": "**(From Your Uploaded PDFs)** The sparger injects air [Page 1].",
        "knowledge_source": "document_supported",
        "follow_up_suggestions": ["What is kLa?"],
    })):
        r = run_coro(tutor.send_tutor_message(make_request("POST", cookies=cookies, json_body={
            "message": "What does the sparger do?", "folder_id": unit1["id"],
        })))
        assert r.status_code == 200
        t_res = _resp_json(r)
        assert t_res["assistant_message"]["citations"][0]["page_number"] == 1

    # Teach Me This Chapter interactive flow
    with patch("backend.routes.tutor_routes.generate_text", new=AsyncMock(return_value={
        "topics": [{"index": 0, "title": "Spargers", "summary": "Air delivery"}, {"index": 1, "title": "Impellers", "summary": "Mixing"}],
        "lesson_markdown": "Topic 1: Spargers deliver sterile air. Check: Why are bubbles small?",
        "check_question": "Why are bubbles small?",
    })):
        r = run_coro(tutor.teach_chapter_start(make_request("POST", cookies=cookies, json_body={"document_id": doc["id"]})))
        assert r.status_code == 201
        teach_sid = _resp_json(r)["session_id"]

    with patch("backend.routes.tutor_routes.generate_text", new=AsyncMock(return_value={
        "understood": True,
        "reply_markdown": "Great answer! Moving to Topic 2: Impellers.",
    })):
        r = run_coro(tutor.teach_chapter_respond(make_request("POST", cookies=cookies, path_params={"session_id": teach_sid}, json_body={
            "message": "Smaller bubbles increase surface area for oxygen transfer.",
        })))
        assert r.status_code == 200
        assert _resp_json(r)["chapter_state"]["current_index"] == 1

    # ---- PHASE 3: Flashcards SM-2, Quizzes, Diagrams, Learning Path ----
    with patch("backend.routes.practice_routes.generate_text", new=AsyncMock(return_value={
        "title": "Bioreactor Quiz",
        "questions": [
            {"id": 1, "question": "Role of sparger?", "options": ["Cooling", "Aeration", "Heating", "pH"], "correct_index": 1, "explanation": "Spargers inject air.", "topic": "Aeration"},
            {"id": 2, "question": "Role of baffles?", "options": ["Prevent vortex", "Freeze broth", "Add glucose", "Filter DNA"], "correct_index": 0, "explanation": "Baffles break vortices.", "topic": "Mixing"},
        ],
    })):
        r = run_coro(prac.generate_quiz_from_pdf(make_request("POST", cookies=cookies, json_body={"document_id": doc["id"], "count": 3})))
        assert r.status_code == 201
        quiz_id = _resp_json(r)["quiz"]["id"]

    r = run_coro(prac.submit_quiz_attempt(make_request("POST", cookies=cookies, path_params={"quiz_id": quiz_id}, json_body={
        "answers": {"0": 1, "1": 2},
    })))
    q_res = _resp_json(r)
    assert q_res["score"] == 1
    assert "Mixing" in q_res["weak_topics"]

    with patch("backend.routes.practice_routes.generate_text", new=AsyncMock(return_value={
        "title": "Bioprocess Roadmap",
        "topics": [{"id": "t1", "order": 1, "chapter": "Ch1", "title": "Aeration", "subtopics": ["kLa"], "completed": False, "is_difficult": False}],
    })):
        r = run_coro(prac.generate_learning_path(make_request("POST", cookies=cookies, json_body={"document_id": doc["id"]})))
        assert r.status_code == 201
        lp_id = _resp_json(r)["learning_path"]["id"]
    r = run_coro(prac.update_learning_path_topic(make_request("PUT", cookies=cookies, path_params={"path_id": lp_id}, json_body={"topic_id": "t1", "completed": True})))
    assert _resp_json(r)["topics"][0]["completed"] is True
    r = run_coro(prac.create_manual_deck(make_request("POST", cookies=cookies, json_body={
        "folder_id": unit1["id"],
        "title": "Bioreactor Deck",
        "cards": [{"question": "What does a sparger do?", "answer": "Injects sterile air", "difficulty": "easy"}],
    })))
    assert r.status_code == 201
    deck_id = _resp_json(r)["deck"]["id"]
    cards = _resp_json(run_coro(prac.get_deck_cards(make_request("GET", cookies=cookies, path_params={"deck_id": deck_id}))))["cards"]
    card_id = cards[0]["id"]

    # Rate 1 (forgot) -> interval 0, mistake_count 1; then Rate 3 (good) -> interval 1
    r = run_coro(prac.review_flashcard(make_request("POST", cookies=cookies, path_params={"card_id": card_id}, json_body={"rating": 1})))
    assert _resp_json(r)["card"]["mistake_count"] == 1
    r = run_coro(prac.review_flashcard(make_request("POST", cookies=cookies, path_params={"card_id": card_id}, json_body={"rating": 3})))
    assert _resp_json(r)["card"]["interval_days"] == 1

    # Interactive Diagrams (all 8 verified diagrams)
    r = run_coro(prac.list_diagrams(make_request("GET", cookies=cookies, query="topic=bioreactor")))
    d_data = _resp_json(r)
    assert len(d_data["diagrams"]) == 8
    assert d_data["matched"]["id"] == "bioreactor"
    r = run_coro(prac.get_diagram(make_request("GET", cookies=cookies, path_params={"diagram_id": "lac_operon"})))
    assert "lacZ" in _resp_json(r)["diagram"]["svg"]

    # ---- PHASE 4: Video Script, Audio, Revision Centre, Exam Prep ----
    with patch("backend.routes.media_revision_routes.generate_text", new=AsyncMock(return_value={
        "title": "Bioreactors in 5 Minutes",
        "learning_objective": "Understand aeration and mixing",
        "scenes": [{"scene_number": 1, "heading": "Intro", "narration": "A bioreactor sustains cells.", "visual_prompt": "Vessel diagram", "key_bullets": ["Aseptic"], "diagram_hint": "flow"}],
    })):
        r = run_coro(media.generate_study_video(make_request("POST", cookies=cookies, json_body={"document_id": doc["id"], "duration_minutes": 5})))
        assert r.status_code == 201
        assert "WEBVTT" in _resp_json(r)["video"]["subtitles_vtt"]

    r = run_coro(media.create_audio_note(make_request("POST", cookies=cookies, json_body={"note_id": note["id"]})))
    assert r.status_code == 201

    r = run_coro(media.create_exam(make_request("POST", cookies=cookies, json_body={
        "folder_id": unit1["id"],
        "title": "Bioprocess Finals",
        "exam_date": "2027-01-15",
        "chapters": "Spargers, Impellers, Sterilization",
    })))
    assert r.status_code == 201
    exam = _resp_json(r)["exam"]
    assert len(exam["timetable"]) == 3

    r = run_coro(media.get_revision_summary(make_request("GET", cookies=cookies)))
    assert len(_resp_json(r)["forgotten_cards"]) >= 1

    # ---- PHASE 5: Study Together, Gamification, Dashboard, Backup ----
    r = run_coro(soc.create_shared_space(make_request("POST", cookies=cookies, json_body={
        "title": "Unit 1 Study Group", "folder_id": unit1["id"], "permission": "view",
    })))
    space = _resp_json(r)["space"]
    # View-only space must block message posting from guests
    r = run_coro(soc.post_space_message(make_request("POST", path_params={"share_token": space["share_token"]}, json_body={"message": "Hi"})))
    assert r.status_code == 403

    # Quiz Challenge creation & score submission
    r = run_coro(soc.create_quiz_challenge(make_request("POST", cookies=cookies, json_body={"quiz_id": quiz_id})))
    assert r.status_code == 201
    ch_code = _resp_json(r)["challenge"]["challenge_code"]
    r = run_coro(soc.get_or_submit_challenge(make_request("POST", path_params={"challenge_code": ch_code}, json_body={"player_name": "Riya", "answers": {"0": 1, "1": 0}})))
    assert _resp_json(r)["score"] == 2
    assert _resp_json(r)["leaderboard"][0]["player_name"] == "Riya"

    # Gamification & Dashboard
    r = run_coro(soc.log_study_room_session(make_request("POST", cookies=cookies, json_body={"minutes": 25, "room_theme": "hogwarts-library"})))
    assert _resp_json(r)["gamification"]["total_xp"] > 0

    r = run_coro(soc.get_dashboard_summary(make_request("GET", cookies=cookies)))
    dash = _resp_json(r)
    assert dash["stats"]["total_pdfs"] == 1
    assert dash["stats"]["total_notes"] == 1

    r = run_coro(auth.download_backup(make_request("GET", cookies=cookies)))
    backup = _resp_json(r)
    assert len(backup["data"]["documents"]) == 1

    # Password Recovery
    r = run_coro(auth.request_password_reset(make_request("POST", json_body={"email": "scholar@uni.edu"})))
    code = _resp_json(r)["local_recovery_code"]
    r = run_coro(auth.confirm_password_reset(make_request("POST", json_body={
        "email": "scholar@uni.edu", "code": code, "new_password": "newsecurepassword",
    })))
    assert r.status_code == 200
    r = run_coro(auth.login(make_request("POST", json_body={"email": "scholar@uni.edu", "password": "newsecurepassword"})))
    assert r.status_code == 200
