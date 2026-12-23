import pytest

import errors
from conftest import ROOT

RESUME = b"""Asha Verma
Backend Developer

SKILLS
Python, FastAPI, PostgreSQL, Git

EXPERIENCE
Backend Developer, Example Ltd (2022 - now)
- Built the orders API used by 40 shops.
Career break in 2021 to care for a parent.
"""
JOB = "Python Developer. Required: Python, FastAPI, PostgreSQL, Git."
DATA = {"candidate_name": "Asha Verma", "skills": ["Python", "FastAPI", "PostgreSQL", "Git"],
        "work_dates": "2022 to 2026 = 4 years", "years_of_experience": 4, "education": [],
        "strengths": ["Built the orders API"], "gaps": ["Career break in 2021"]}
MATCH = {"matched_skills": ["Python", "Git"], "missing_skills": [],
         "reasoning": "All required items are met: Python, FastAPI, PostgreSQL and Git.", "score": 88}


def upload(client, content=RESUME, name="asha.txt", job=JOB):
    return client.post("/analyze", files={"resume_file": (name, content)}, data={"job_description": job})


def error(r):
    return r.status_code, r.json()["error"]["code"]


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "provider": "openai", "model": "fake-model"}


def test_web_page(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert 'id="form"' in r.text


# ---------------------------------------------------------------- success
def test_success(client, llm):
    llm.queue(DATA, MATCH)
    r = upload(client)
    assert r.status_code == 200
    body = r.json()
    assert body["candidate_name"] == "Asha Verma"
    assert body["score"] == 88
    assert body["reasoning"] == MATCH["reasoning"]
    assert body["usage"]["llm_calls"] == 2
    assert body["usage"]["total_tokens"] == 240
    assert body["usage"]["estimated_cost_usd"] == pytest.approx((200 * 1 + 40 * 2) / 1e6)
    assert body["request_id"] == r.headers["X-Request-ID"]


def test_pasted_text(client, llm):
    llm.queue(DATA, MATCH)
    r = client.post("/analyze", data={"resume_text": RESUME.decode(), "job_description": JOB})
    assert r.status_code == 200


def test_pdf(client, llm):
    llm.queue({**DATA, "candidate_name": "Priya Raman", "skills": ["Python"]}, MATCH)
    r = upload(client, (ROOT / "data/resumes/resume_01.pdf").read_bytes(), "resume_01.pdf")
    assert r.json()["candidate_name"] == "Priya Raman"
    assert "FastAPI microservices" in str(llm.calls[0])     # the PDF text reached the prompt


def test_matcher_never_sees_name_or_gaps(client, llm):
    llm.queue(DATA, MATCH)
    upload(client)
    sent = str(llm.calls[1])
    assert "PostgreSQL" in sent
    assert "Asha" not in sent and "Career break" not in sent


# ------------------------------------------------- bad answers from the LLM
def test_invalid_json_then_success(client, llm):
    llm.queue('{"candidate_name": "Asha', DATA, MATCH)
    r = upload(client)
    assert r.status_code == 200
    assert r.json()["usage"]["llm_calls"] == 3
    assert "not a valid JSON object" in str(llm.calls[1])   # the model was told what was wrong


def test_only_the_rejected_field_is_repaired(client, llm):
    llm.queue({**DATA, "years_of_experience": 2022}, {"years_of_experience": 4}, MATCH)
    assert upload(client).status_code == 200
    assert "calendar year" in str(llm.calls[1])
    assert '"years_of_experience": 4' in llm.calls[2][-1]["content"]


def test_invented_skill_is_rejected(client, llm):
    llm.queue({**DATA, "skills": ["Python", "Kubernetes"]}, {"skills": ["Python"]}, MATCH)
    assert upload(client).status_code == 200
    assert "Kubernetes" not in str(llm.calls[2])


def test_three_bad_answers_give_502(client, llm):
    llm.queue("not json", "not json", "not json")
    assert error(upload(client)) == (502, "llm_invalid_output")


def test_impossible_score_gives_502_not_a_wrong_number(client, llm):
    llm.queue(DATA, {**MATCH, "score": 150}, {"score": 150}, {"score": 150})
    assert error(upload(client)) == (502, "llm_invalid_output")


def test_rate_limit_is_retried(client, llm):
    llm.queue(errors.llm_rate_limited(1), DATA, MATCH)
    assert upload(client).status_code == 200


def test_timeout_every_time_gives_503(client, llm):
    llm.queue(*[errors.llm_timeout(20)] * 3)
    r = upload(client)
    assert error(r) == (503, "llm_timeout")
    assert r.headers["Retry-After"] == "60"


# ------------------------------------- bad input: the LLM must not be called
@pytest.mark.parametrize("content", [b"", b"   \n\t "])
def test_empty_file(client, llm, content):
    r = upload(client, content)
    assert error(r) == (422, "unreadable_resume")
    assert "empty" in r.json()["error"]["message"]
    assert llm.calls == []


@pytest.mark.parametrize("name, content", [
    ("resume.docx", RESUME), ("photo.png", b"\x89PNG"), ("resume", RESUME),
    ("fake.pdf", RESUME), ("binary.txt", b"a\0b" * 50)])
def test_wrong_type(client, llm, name, content):
    assert error(upload(client, content, name)) == (415, "unsupported_file_type")
    assert llm.calls == []


@pytest.mark.parametrize("file, reason", [("scanned.pdf", "scanned file"), ("blank.pdf", "blank PDF")])
def test_pdf_without_text(client, llm, file, reason):
    r = upload(client, (ROOT / "data/resumes" / file).read_bytes(), file)
    assert error(r) == (422, "unreadable_resume")
    assert reason in r.json()["error"]["message"]
    assert llm.calls == []


def test_too_large(client, llm):
    assert error(upload(client, b"x" * (2 * 1024 * 1024 + 1))) == (413, "file_too_large")
    assert error(upload(client, b"x" * (4 * 1024 * 1024))) == (413, "request_too_large")
    assert error(upload(client, b"Python developer. " * 1000)) == (413, "resume_too_long")


def test_missing_fields(client, llm):
    assert error(client.post("/analyze", data={"job_description": JOB})) == (422, "one_resume_required")
    assert error(client.post("/analyze", files={"resume_file": ("a.txt", RESUME)})) == (422, "invalid_request")
    assert error(upload(client, job="short")) == (422, "job_description_too_short")


def test_batch_keeps_going_after_a_bad_file(client, llm):
    llm.queue(DATA, MATCH, DATA, MATCH)
    files = [("resume_files", (n, c)) for n, c in
             [("a.txt", RESUME), ("empty.txt", b""), ("b.txt", RESUME)]]
    body = client.post("/analyze-batch", files=files, data={"job_description": JOB}).json()
    assert [x["status_code"] for x in body["results"]] == [200, 422, 200]
    assert (body["succeeded"], body["failed"]) == (2, 1)


def test_unexpected_crash_gives_a_clean_500(client, llm):
    llm.queue(RuntimeError("secret detail"))
    r = upload(client)
    assert error(r) == (500, "internal_error")
    assert "secret" not in r.text
