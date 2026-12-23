"""Runs the real API over HTTP against the fake LLM, checks every case and
writes results/failure_cases.md and results/server_log.txt.

Usage: python tests/run_cases.py      (about 30 s, no API key, no cost)
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
SAMPLES, OUT = ROOT / "samples", ROOT / "results"
OUT.mkdir(exist_ok=True)
API, FAKE, FAKE_KEY = "http://127.0.0.1:8011", "http://127.0.0.1:8012", "sk-fake-TESTKEY-123456"
JOB = (SAMPLES / "python_developer.md").read_text(encoding="utf-8")
env = {**os.environ, "LLM_PROVIDER": "openai", "OPENAI_API_KEY": FAKE_KEY,
       "OPENAI_BASE_URL": f"{FAKE}/v1", "LLM_MODEL": "fake-model", "LLM_TIMEOUT_SECONDS": "1",
       "LLM_MAX_RETRIES": "2", "PRICE_INPUT_PER_1M": "0.10", "PRICE_OUTPUT_PER_1M": "0.50",
       "MAX_FILE_MB": "2", "MAX_RESUME_TOKENS": "3000", "BATCH_CONCURRENCY": "2",
       "PYTHONUTF8": "1"}
http = httpx.Client(timeout=60)
bodies, rows, bad = [], [], []


def start(module, port, log, **extra):
    return subprocess.Popen([sys.executable, "-m", "uvicorn", module, "--port", str(port),
                             "--no-access-log"], cwd=ROOT, env={**env, **extra},
                            stdout=log, stderr=subprocess.STDOUT)


def wait(url):
    for _ in range(120):
        try:
            http.get(url)
            return
        except httpx.TransportError:
            time.sleep(0.25)
    raise SystemExit(f"{url} did not start")


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name, detail)
    if not ok:
        bad.append(name)


def post(file=None, text=None, job=JOB, mode="ok", api=API):
    http.post(f"{FAKE}/mode", json={"mode": mode})
    data = {k: v for k, v in (("job_description", job), ("resume_text", text)) if v is not None}
    # files=[] would switch to urlencoded, which FastAPI also accepts for text
    r = http.post(f"{api}/analyze", data=data, files={"resume_file": file} if file else None)
    bodies.append(r.text + str(r.headers))
    return r


def case(name, status, code, **kw):
    t = time.perf_counter()
    r = post(**kw)
    err = r.json().get("error", {})
    calls = http.get(f"{FAKE}/stats").json()["calls"]
    ok = (r.status_code, err.get("code")) == (status, code) \
        and r.json()["request_id"] == r.headers["x-request-id"]
    check(name, ok, f"{r.status_code} {err} calls={calls} {time.perf_counter() - t:.1f}s")
    rows.append(f"| {len(rows) + 1} | {name} | {r.status_code} | {err.get('message')} | {calls} |")


def pdf(name="resume_01.pdf"):
    return (name, (SAMPLES / name).read_bytes())


log_path = OUT / "server_log.txt"
log = open(log_path, "w", encoding="utf-8")
servers = [start("tests.fake_llm:app", 8012, subprocess.DEVNULL), start("app:app", 8011, log),
           start("app:app", 8013, subprocess.DEVNULL, OPENAI_API_KEY=" ")]
try:
    for port in (8012, 8011, 8013):
        wait(f"http://127.0.0.1:{port}/openapi.json")

    # ---- things that should work
    r = post(pdf())
    ok_body = r.json()
    u = ok_body.get("usage", {})
    check("200 pdf upload", r.status_code == 200 and ok_body["score"] == 78, r.text)
    check("usage and cost", (u.get("input_tokens"), u.get("output_tokens"),
                             u.get("estimated_cost_usd")) == (1600, 200, 0.00026), str(u))
    r = post(text=(SAMPLES / "resume_05.txt").read_text(encoding="utf-8"))
    check("200 pasted text", r.status_code == 200, r.json().get("candidate_name"))
    for mode, calls in (("rate_limit_once", 3), ("bad_json_once", 3)):
        r = post(pdf(), mode=mode)
        n = http.get(f"{FAKE}/stats").json()["calls"]
        check(f"200 recovers from {mode}", r.status_code == 200 and n == calls, f"calls={n}")
    check("health", http.get(f"{API}/health").status_code == 200)

    # ---- failure cases
    case("LLM does not answer in time", 503, "llm_timeout", file=pdf(), mode="slow")
    case("LLM rate limit (429)", 503, "llm_rate_limited", file=pdf(), mode="rate_limit")
    case("LLM returns invalid JSON every time", 502, "llm_invalid_output", file=pdf(), mode="bad_json")
    case("LLM server error (500)", 502, "llm_error", file=pdf(), mode="server_error")
    case("LLM rejects the API key (401)", 502, "llm_rejected", file=pdf(), mode="bad_key")
    case("API key missing in .env", 503, "not_configured", file=pdf(), api="http://127.0.0.1:8013")
    case("Resume over the token limit", 413, "resume_too_long", text="Python developer, 5 years. " * 900)
    case("File over 2 MB", 413, "file_too_large", file=("big.pdf", b"%PDF-" + b"x" * (2 * 1024 * 1024)))
    case("Request far over the limit", 413, "request_too_large", file=("huge.pdf", b"%PDF-" + b"x" * (4 * 1024 * 1024)))
    case("Wrong file type (.png)", 415, "unsupported_file_type", file=("photo.png", b"\x89PNG"))
    case("Image renamed to .pdf", 415, "unsupported_file_type", file=("photo.pdf", b"\x89PNG\r\n"))
    case("Scanned PDF without text", 422, "unreadable_resume", file=pdf("scanned.pdf"))
    case("Empty file", 422, "unreadable_resume", file=("empty.txt", b""))
    case("Corrupt PDF", 422, "unreadable_resume", file=("bad.pdf", b"%PDF-1.7 broken"))
    case("No resume sent", 422, "one_resume_required")
    case("Job description missing", 422, "invalid_request", file=pdf(), job=None)

    # ---- batch: one bad file, concurrency limit 2
    http.post(f"{FAKE}/mode", json={"mode": "ok"})
    names = ["resume_01.pdf", "resume_02.pdf", "scanned.pdf", "resume_05.txt", "resume_01.pdf"]
    r = http.post(f"{API}/analyze-batch", data={"job_description": JOB},
                  files=[("resume_files", pdf(n)) for n in names])
    b, peak = r.json(), http.get(f"{FAKE}/stats").json()["peak"]
    bodies.append(r.text)
    check("batch 4 ok, 1 failed, order kept", r.status_code == 200 and b["succeeded"] == 4
          and b["failed"] == 1 and [x["filename"] for x in b["results"]] == names
          and b["usage"]["llm_calls"] == 8)
    check("batch never above 2 LLM calls at once", peak == 2, f"peak={peak}")
    r = http.post(f"{API}/analyze-batch", data={"job_description": JOB},
                  files=[("resume_files", pdf("resume_05.txt"))] * 11)
    check("batch of 11 -> 413", r.status_code == 413, r.text)
finally:
    for s in servers:
        s.terminate()
        s.wait()
    log.close()

text = log_path.read_text(encoding="utf-8")
check("API key never in a response", not any("TESTKEY" in b for b in bodies))
check("API key never in the log", "TESTKEY" not in text)
check("no resume text in the log", "Priya" not in text and "LAKSHMI" not in text)
check("no crash in the log", "Traceback" not in text and "unhandled" not in text)
(OUT / "failure_cases.md").write_text(
    "| # | Failure case | Status code | Message | LLM calls |\n|---|---|---|---|---|\n"
    + "\n".join(rows) + "\n", encoding="utf-8")
(OUT / "batch_response.json").write_text(json.dumps(b, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"\n{len(bad)} failed" + (f": {bad}" if bad else ""))
sys.exit(bool(bad))
