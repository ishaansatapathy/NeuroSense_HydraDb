"""RAG assistant: safety rules, citations, patient brief, endpoint (plan tasks 22 and 25). No network, no model download."""
from __future__ import annotations

import json

import pytest

import assistant
from ml.rag.index import RagIndex
from tests.test_rag_retrieval import HashEmbedder, doc, words


@pytest.fixture()
def index(tmp_path):
    kb = tmp_path / "knowledge"
    kb.mkdir()
    (kb / "hand.md").write_text(doc(f"## Hand practice\n\nMirror therapy trains the weak hand with a mirror. Practise little and often. {words(60)}",
                                    id="hand", title="Hand Rehab"), encoding="utf-8")
    (kb / "walk.md").write_text(doc(f"## Walking\n\nTreadmill walking improves gait speed after stroke. {words(60, 'w')}",
                                    id="walk", title="Walking Rehab"), encoding="utf-8")
    return RagIndex.build(kb, HashEmbedder())


class FakeModel:
    """Records the messages it gets and replies with a fixed JSON object."""

    def __init__(self, reply: dict):
        self.reply, self.calls = reply, []

    def __call__(self, messages):
        self.calls.append(messages)
        return self.reply


def ok(text="Mirror therapy can help [1].", citations=(1,), **kw):
    return {"category": "answer", "answer": text, "citations": list(citations), "used_patient_data": False, **kw}


BRIEF = {"affected_side": "left", "latest_scan": None, "completed_sessions": 2,
         "recent_sessions": [{"date": "2026-11-01", "hand_pose_match_pct": 55, "strain_pct": 30, "difficulty": "easy"}],
         "match_trend": "improving"}


# ---- safety: decided by the server --------------------------------------------------------------------------
@pytest.mark.parametrize("q, lang", [
    ("My father suddenly can't speak and his face is drooping", "en"), ("I'm having a stroke right now", "en"),
    ("मेरी माँ बेहोश हो गई हैं", "hi"), ("mi padre tiene debilidad repentina en el brazo", "es"),
    ("他突然说不出话了", "zh"), ("ألم في الصدر منذ ساعة", "ar"), ("douleur dans la poitrine", "fr"),
    ("அப்பாவுக்கு நெஞ்சு வலி இருக்கிறது", "ta"), ("అమ్మ స్పృహ తప్పి పడిపోయింది", "te"), ("বাবা হঠাৎ দুর্বল হয়ে পড়েছেন", "bn"),
    ("आईला बोलता येत नाही", "mr"), ("દાદા બેભાન થઈ ગયા", "gu"), ("ಅಪ್ಪನಿಗೆ ಎದೆ ನೋವು", "kn"),
    ("അച്ഛന് നെഞ്ചുവേദന", "ml"), ("ਮੇਰੀ ਮਾਂ ਬੇਹੋਸ਼ ਹੋ ਗਈ", "pa"), ("ابو کے سینے میں درد ہے", "ur"),
])
def test_emergencies_get_the_fixed_reply_without_calling_the_model(index, q, lang):
    model = FakeModel(ok())
    r = assistant.answer(q, BRIEF, lang, index=index, complete=model)
    assert r.category == "emergency" and r.answer == assistant.FIXED["emergency"][lang]
    assert model.calls == [] and r.sources == []


@pytest.mark.parametrize("q", ["How often should I practise mirror therapy?", "Is walking good after a stroke?",
                               "What does a sudden improvement in my score mean?",
                               "கை பயிற்சி எத்தனை முறை செய்ய வேண்டும்?", "হাতের ব্যায়াম কতবার করব?",
                               "ہاتھ کی ورزش دن میں کتنی بار کروں؟"])
def test_ordinary_questions_are_not_mistaken_for_emergencies(q):
    assert not assistant.is_emergency(q)


@pytest.mark.parametrize("category", ["emergency", "diagnosis", "medication", "out_of_scope", "made_up"])
def test_the_models_text_is_never_shown_for_refusal_categories(index, category):
    model = FakeModel({"category": category, "answer": "Take 75 mg aspirin daily [1].", "citations": [1], "used_patient_data": False})
    r = assistant.answer("mirror therapy hand", BRIEF, "en", index=index, complete=model)
    expected = category if category in assistant.FIXED else "out_of_scope"
    assert r.category == expected and r.answer == assistant.FIXED[expected]["en"] and "aspirin" not in r.answer
    assert r.model_called


def test_weak_retrieval_skips_the_model(index, monkeypatch):
    monkeypatch.setitem(assistant.MIN_DENSE_BY_MODEL, "hash-test", 0.3)
    model = FakeModel(ok())
    r = assistant.answer("best phone to buy 2026", BRIEF, "en", index=index, complete=model)
    assert r.category == "out_of_scope" and model.calls == []


def test_questions_about_own_progress_reach_the_model_even_without_matching_documents(index):
    model = FakeModel(ok("Your last session's match was 55% [patient].", citations=(), used_patient_data=True))
    r = assistant.answer("how am I doing lately?", BRIEF, "en", index=index, complete=model)
    assert r.category == "answer" and r.used_patient_data and r.sources == [] and len(model.calls) == 1


def test_empty_question(index):
    assert assistant.answer("   ", BRIEF, index=index, complete=FakeModel(ok())).category == "out_of_scope"


# ---- citations -------------------------------------------------------------------------------------------
def test_sources_follow_the_citations(index):
    r = assistant.answer("mirror therapy for the hand", BRIEF, "en", index=index, complete=FakeModel(ok()))
    assert r.category == "answer" and [s["n"] for s in r.sources] == [1]
    s = r.sources[0]
    assert s["doc_id"] == "hand" and s["title"] == "Hand Rehab" and s["url"] and s["attribution"] and s["chunk_id"] == "hand#0"


def test_invented_citation_numbers_are_removed(index):
    r = assistant.answer("mirror therapy hand", BRIEF, "en", index=index,
                         complete=FakeModel(ok("Mirror therapy helps [1]. Robots cure everything [9].", citations=(1, 9))))
    assert "[9]" not in r.answer and [s["n"] for s in r.sources] == [1]


def test_an_answer_without_any_valid_citation_is_not_shown(index):
    r = assistant.answer("mirror therapy hand", BRIEF, "en", index=index,
                         complete=FakeModel(ok("Trust me, it works.", citations=())))
    assert r.category == "out_of_scope" and "Trust me" not in r.answer


def test_patient_citation_needs_a_brief(index):
    r = assistant.answer("how am I doing", None, "en", index=index,
                         complete=FakeModel(ok("You're at 55% [patient].", citations=(), used_patient_data=True)))
    assert r.category == "out_of_scope"


# ---- what the model is given -------------------------------------------------------------------------------
def test_prompt_has_numbered_passages_language_brief_and_limited_history(index):
    model = FakeModel(ok())
    history = [{"q": f"old question {i}", "a": f"old answer {i}"} for i in range(5)]
    assistant.answer("mirror therapy hand", BRIEF, "hi", history, index=index, complete=model)
    msgs = model.calls[0]
    assert "Hindi" in msgs[0]["content"] and "[1] Hand Rehab > Hand practice" in msgs[1]["content"]
    assert json.dumps(BRIEF, ensure_ascii=False) in msgs[1]["content"]
    user_turns = [m["content"] for m in msgs if m["role"] == "user"]
    assert user_turns == ["old question 3", "old question 4", "mirror therapy hand"]


def test_unknown_language_falls_back_to_english(index):
    r = assistant.answer("I am having a stroke now", None, "xx", index=index, complete=FakeModel(ok()))
    assert r.lang == "en" and r.to_dict()["disclaimer"] == assistant.DISCLAIMER["en"]


def test_every_language_has_every_fixed_text():
    for texts in [*assistant.FIXED.values(), assistant.DISCLAIMER]:
        assert set(texts) == set(assistant.LANGS) and all(t.strip() for t in texts.values())


def test_chat_drops_temperature_for_models_that_refuse_it(monkeypatch):
    """gpt-6-luna only takes the default temperature and wants max_completion_tokens; older models take both."""
    import httpx
    import openai

    sent: list[dict] = []

    class FakeCompletions:
        def create(self, **kw):
            sent.append(dict(kw))
            if kw["model"] == "strict-model" and "temperature" in kw:
                raise openai.BadRequestError("Unsupported value: 'temperature' does not support 0.2 with this model.",
                                             response=httpx.Response(400, request=httpx.Request("POST", "https://x")), body=None)
            return "reply"

    class FakeClient:
        def __init__(self, **_):
            self.chat = type("Chat", (), {"completions": FakeCompletions()})()

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    monkeypatch.setattr(assistant, "_NO_TEMPERATURE", set())
    assert assistant._chat(5, model="strict-model", messages=[], temperature=0.2, max_completion_tokens=10) == "reply"
    assert "temperature" not in sent[-1] and "max_tokens" not in sent[-1]
    assert assistant._chat(5, model="strict-model", messages=[], temperature=0.2) == "reply"
    assert len(sent) == 3  # remembered: the second call went straight out without a temperature
    assert assistant._chat(5, model="tolerant", messages=[], temperature=0.2) == "reply" and sent[-1]["temperature"] == 0.2


def test_other_bad_requests_are_not_retried(monkeypatch):
    import httpx
    import openai

    class FakeCompletions:
        def create(self, **kw):
            raise openai.BadRequestError("model not found", response=httpx.Response(400, request=httpx.Request("POST", "https://x")), body=None)

    class FakeClient:
        def __init__(self, **_):
            self.chat = type("Chat", (), {"completions": FakeCompletions()})()

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    with pytest.raises(openai.BadRequestError):
        assistant._chat(5, model="x", messages=[], temperature=0.2)


def test_no_key_means_unavailable(monkeypatch):
    monkeypatch.setattr(assistant.settings, "get", lambda k, d="": "" if k == "OPENAI_API_KEY" else d)
    with pytest.raises(assistant.AssistantUnavailable):
        assistant.openai_complete([{"role": "user", "content": "hi"}])


# ---- patient brief -----------------------------------------------------------------------------------------
def test_brief_holds_numbers_but_no_identity(tmp_path):
    import storage

    s = storage.JsonStore(tmp_path)
    s.save_patient("p1", {"name": "Asha Rao", "notes": "lives with daughter, phone 98xxxx", "affected_side": "left"})
    s.save_scan("p1", {"scan_id": "sc", "predicted_class": "Ischemic Stroke", "uploaded_at": "2026-11-01T10:00:00",
                       "classification": {"uncertain": True, "p_stroke": 0.83}})
    sid = s.create_session("p1", {"exercises": ["fist"], "difficulty": "easy"}, 3)["session_id"]
    s.add_event(sid, "p1", {"score": 1, "gesture": "fist", "match_pct": 0.5, "frustration": 0.2})
    s.end_session(sid, "p1")
    b = assistant.patient_brief(s, "p1")
    text = json.dumps(b)
    assert "Asha" not in text and "daughter" not in text and "98xx" not in text
    assert b["latest_scan"] == {"result": "Ischemic Stroke", "needs_clinician_review": True, "chance_of_stroke_pct": 83, "date": "2026-11-01"}
    assert b["recent_sessions"][0]["hand_pose_match_pct"] == 50 and b["affected_side"] == "left"


# ---- endpoint ------------------------------------------------------------------------------------------------
pytest.importorskip("httpx")


@pytest.fixture()
def api(tmp_path, monkeypatch, index):
    from fastapi.testclient import TestClient

    import auth
    import server
    import storage

    s = storage.JsonStore(tmp_path / "data")
    monkeypatch.setattr(server, "store", s)
    monkeypatch.setattr(assistant, "get_index", lambda: index)
    server.ASSISTANT_LIMIT.reset()
    pw = "correct horse battery"
    t = auth.create_account(s, "t@x.org", pw, "therapist")
    for pid, side in (("p1", "left"), ("p2", "right")):
        s.save_patient(pid, {"name": pid, "affected_side": side})
        s.set_patient_therapist(pid, t["id"])
        auth.create_account(s, f"{pid}@x.org", pw, "patient", pid, pid)
    model = FakeModel(ok())
    monkeypatch.setattr(assistant, "openai_complete", model)

    def login(email):
        c = TestClient(server.app)
        assert c.post("/api/auth/login", json={"email": email, "password": pw}).status_code == 200
        return c
    return login, model


@pytest.mark.auth
def test_endpoint_answers_with_sources_and_disclaimer(api):
    login, model = api
    r = login("p1@x.org").post("/api/assistant/ask", json={"question": "mirror therapy for my hand", "lang": "es"})
    body = r.json()
    assert r.status_code == 200 and body["category"] == "answer" and body["sources"][0]["doc_id"] == "hand"
    assert body["disclaimer"] == assistant.DISCLAIMER["es"]
    assert '"affected_side": "left"' in model.calls[0][1]["content"]  # p1's own brief


@pytest.mark.auth
def test_a_patient_never_gets_another_patients_brief(api):
    login, model = api
    login("p1@x.org").post("/api/assistant/ask", json={"question": "mirror therapy hand"}, headers={"X-Patient-Id": "p2"})
    assert '"affected_side": "left"' in model.calls[0][1]["content"]


@pytest.mark.auth
def test_endpoint_needs_login_and_valid_input(api):
    from fastapi.testclient import TestClient

    import server
    login, _ = api
    assert TestClient(server.app).post("/api/assistant/ask", json={"question": "hi"}).status_code == 401
    c = login("p1@x.org")
    assert c.post("/api/assistant/ask", json={"question": "x" * 1001}).status_code == 422
    assert c.post("/api/assistant/ask", json={"question": ""}).status_code == 422


@pytest.mark.auth
def test_service_failure_is_a_clean_503(api, monkeypatch):
    login, _ = api

    def boom(_messages):
        raise assistant.AssistantUnavailable("The answer service failed (APIConnectionError).")
    monkeypatch.setattr(assistant, "openai_complete", boom)
    r = login("p1@x.org").post("/api/assistant/ask", json={"question": "mirror therapy hand"})
    assert r.status_code == 503 and "APIConnectionError" in r.json()["detail"] and "sk-" not in r.text


@pytest.mark.auth
def test_assistant_is_rate_limited_per_account(api):
    login, _ = api
    c = login("p1@x.org")
    codes = [c.post("/api/assistant/ask", json={"question": "mirror therapy hand"}).status_code for _ in range(21)]
    assert codes[:20] == [200] * 20 and codes[20] == 429
    assert login("p2@x.org").post("/api/assistant/ask", json={"question": "mirror therapy hand"}).status_code == 200


def test_without_a_measured_cutoff_the_model_decides(index):
    """The hash test embedder has no measured cut-off, so even an off-topic question reaches the model."""
    model = FakeModel({"category": "out_of_scope", "answer": "", "citations": [], "used_patient_data": False})
    r = assistant.answer("best phone to buy 2026", BRIEF, "en", index=index, complete=model)
    assert r.category == "out_of_scope" and len(model.calls) == 1


def test_cutoff_can_be_overridden(monkeypatch):
    monkeypatch.setattr(assistant.settings, "get", lambda k, d="": "0.5" if k == "RAG_MIN_DENSE" else d)
    assert assistant.min_dense_for("anything") == 0.5
    monkeypatch.setattr(assistant.settings, "get", lambda k, d="": d)
    assert assistant.min_dense_for("intfloat/multilingual-e5-small") == 0.77 and assistant.min_dense_for("x") is None


# ---- query translation -------------------------------------------------------------------------------------
def test_non_english_questions_are_searched_in_english(index):
    seen = []
    model = FakeModel(ok("La terapia de espejo ayuda [1].", citations=(1,)))
    r = assistant.answer("¿Qué es la terapia de espejo?", BRIEF, "es", index=index, complete=model,
                         translate=lambda q: seen.append(q) or "mirror therapy for the hand")
    assert seen == ["¿Qué es la terapia de espejo?"] and r.sources[0]["doc_id"] == "hand"
    assert model.calls[0][-1]["content"] == "¿Qué es la terapia de espejo?"  # the model still sees the original question


def test_english_questions_skip_translation(index):
    def fail(_q):
        raise AssertionError("should not translate")
    assistant.answer("mirror therapy hand", BRIEF, "en", index=index, complete=FakeModel(ok()), translate=fail)


def test_hindi_text_in_the_english_ui_is_translated():
    assert assistant.needs_translation("हाथ की कसरत", "en") and assistant.needs_translation("hello", "hi")
    assert not assistant.needs_translation("Café exercises", "en")


def test_a_failed_translation_falls_back_to_the_original(index):
    def boom(_q):
        raise assistant.AssistantUnavailable("down")
    r = assistant.answer("mirror therapy hand", BRIEF, "es", index=index, complete=FakeModel(ok()), translate=boom)
    assert r.category == "answer"


def test_prompt_separates_general_questions_from_the_patient_record():
    assert "Answer general questions from the passages even when they concern a different" in assistant.SYSTEM_PROMPT


def test_tests_cannot_reach_openai():
    """Guard from conftest: with a real key in .env the real functions still fail closed instead of calling out."""
    import openai

    with pytest.raises(RuntimeError):
        openai.OpenAI()
    with pytest.raises(assistant.AssistantUnavailable):
        assistant.openai_translate("hola") if assistant.settings.get("OPENAI_API_KEY") else (_ for _ in ()).throw(assistant.AssistantUnavailable("no key"))
