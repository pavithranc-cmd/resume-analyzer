"""Run the API's own pipeline on the golden set and save the answers (slow:
about 1 minute per model call). evaluate.py scores the saved answers instantly.

    python evaluation/run_model.py extract golden  extract_v4
    python evaluation/run_model.py extract holdout extract_v3
    python evaluation/run_model.py score   extract_v4 data_analyst

Every resume is saved at once and finished ones are skipped, so an interrupted
run can be restarted. Uses the provider in api/.env (default: local model)."""
import asyncio
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
import pipeline  # noqa: E402
from config import load_settings  # noqa: E402
from errors import ApiError  # noqa: E402
from llm_client import make_client  # noqa: E402
from models import ResumeData  # noqa: E402
from resume_reader import read_resume_bytes  # noqa: E402

HERE = Path(__file__).parent
FOLDERS = {"golden": ROOT / "data" / "resumes", "holdout": ROOT / "data" / "holdout"}
GOLD = json.loads((HERE / "golden_skills.json").read_text(encoding="utf-8"))
_client = None


def _path(name):
    return HERE / "results" / f"{name}.json"


def _load(name):
    return json.loads(_path(name).read_text(encoding="utf-8")) if _path(name).exists() else {}


async def _call(label, step, settings, *args):
    """-> {"ok", "data" or "error", "calls", "seconds"}"""
    global _client
    _client = _client or make_client(settings)
    usage, t = pipeline.Usage(settings), time.perf_counter()
    try:
        out = {"ok": True, "data": (await step(_client, settings, usage, *args)).model_dump(mode="json")}
    except ApiError as err:
        out = {"ok": False, "data": None, "error": err.code}
    out.update(calls=usage.calls, seconds=round(time.perf_counter() - t, 1))
    print(label, json.dumps(out, ensure_ascii=False), flush=True)
    return out


async def run_extract(which, prompt):
    settings = load_settings().model_copy(update={"extract_prompt": prompt})
    out = f"{which}_{prompt}"
    done = _load(out)
    for name in GOLD[which]:
        if name not in done:
            text = read_resume_bytes(name, (FOLDERS[which] / name).read_bytes())
            done[name] = await _call(f"{out} {name}", pipeline.extract, settings, text)
            _path(out).write_text(json.dumps(done, indent=2, ensure_ascii=False), encoding="utf-8")


async def run_score(prompt, job):
    """Score every golden resume twice with exactly the same input."""
    settings, out = load_settings(), f"scores_{prompt}_{job}"
    job_text = (ROOT / "data" / "jobs" / f"{job}.md").read_text(encoding="utf-8").strip()
    done = _load(out)
    for name, r in _load(f"golden_{prompt}").items():
        if r["ok"] and name not in done:
            resume = ResumeData.model_validate(r["data"])
            done[name] = [await _call(f"{out} {name} run {i}", pipeline.score, settings, resume, job_text)
                          for i in (1, 2)]
            _path(out).write_text(json.dumps(done, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run({"extract": run_extract, "score": run_score}[sys.argv[1]](*sys.argv[2:]))
