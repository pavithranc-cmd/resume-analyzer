"""Part 2, Task 1: extraction with Pydantic validation and retry-with-feedback.

Usage: python task1_validate_retry.py extract_v2
- runs the 8 resumes (resume_06.pdf is the messy one) and the empty resume
  through analyze_resume(): read -> LLM (JSON mode, temperature 0) ->
  ResumeData.model_validate_json -> on error retry (max 3) with the errors
- the empty resume is stopped at the input check (no tokens spent); it is
  then also forced through the LLM once to show the 3-failure path
- every attempt is logged with token usage in results/attempts.log/.jsonl
- feedback style "chat" (bad answer + errors as a new turn) or "restate"
  (errors with fix hints added to the original prompt), see retry.py
Writes results/validated.json (used by Task 2).
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common import RESUME_FILES, RESUMES, extraction_messages  # noqa: E402
from models import Failure, ResumeData  # noqa: E402
from resume_reader import ResumeReadError, read_resume  # noqa: E402
from retry import call_with_retry, get_logger  # noqa: E402

PROMPT = sys.argv[1] if len(sys.argv) > 1 else "extract_v3"
FEEDBACK = sys.argv[2] if len(sys.argv) > 2 else "repair"   # or "restate", "chat"
# grounding check (name and skills must appear in the resume); the first
# "chat" run was made before this check existed
GROUNDING = (sys.argv[3] if len(sys.argv) > 3 else "grounding") == "grounding"
# repetition guard in JSON mode (0 = off, as in Part 1)
NO_REPEAT = int(sys.argv[4]) if len(sys.argv) > 4 else 12
OUT = Path(__file__).parent / "results"
log = get_logger(OUT)
for f in ("attempts.jsonl",):  # fresh log for this run
    (OUT / f).unlink(missing_ok=True)


def analyze_resume(path, prompt=PROMPT):
    """Success(data=ResumeData) or Failure; never raises."""
    path = Path(path)
    try:
        text = read_resume(path)
    except ResumeReadError as err:
        log.info(f"[extract] {path.name} rejected before the LLM: {err} | 0 tokens")
        return Failure(source=path.name, stage="input", reason=str(err))
    return call_with_retry(extraction_messages(prompt, text), ResumeData, path.name, log,
                           feedback=FEEDBACK, context={"resume_text": text} if GROUNDING else None,
                           no_repeat_ngram=NO_REPEAT)


log.info(f"===== prompt {PROMPT}, feedback style '{FEEDBACK}', grounding {GROUNDING}, no_repeat_ngram {NO_REPEAT} =====")
results = {}
for name in RESUME_FILES + ["empty.txt"]:
    tag = " (messy resume)" if name == "resume_06.pdf" else (
        " (empty resume)" if name == "empty.txt" else "")
    log.info(f"--- {name}{tag}")
    results[name] = analyze_resume(RESUMES / name)

# The empty resume never reaches the model in the real pipeline. To test the
# retry loop's failure path, send its (empty) text to the model anyway.
log.info("--- empty.txt forced through the LLM (input check skipped)")
forced = call_with_retry(extraction_messages(PROMPT, ""), ResumeData,
                         "empty.txt (forced)", log, feedback=FEEDBACK,
                         context={"resume_text": ""} if GROUNDING else None,
                         no_repeat_ngram=NO_REPEAT)
results["empty.txt (forced)"] = forced

print("\nSummary")
print(f"{'file':22} {'result':9} {'attempts':>8} {'tokens':>7}")
for name, r in results.items():
    print(f"{name:22} {'success' if r.ok else 'FAILURE':9} {len(r.attempts):>8} {r.tokens:>7}")
print("\nFailure objects:")
for name, r in results.items():
    if not r.ok:
        print(json.dumps(r.model_dump(exclude={"attempts"}), indent=2, ensure_ascii=False))

(OUT / "validated.json").write_text(json.dumps(
    {name: r.model_dump(mode="json") for name, r in results.items()},
    indent=2, ensure_ascii=False), encoding="utf-8")
