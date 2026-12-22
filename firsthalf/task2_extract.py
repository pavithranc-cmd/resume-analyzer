"""Task 2: run an extraction prompt on all 8 resumes (JSON mode, temperature 0).

Usage: python task2_extract.py extract_v1
Writes results/<prompt>.json with the raw answer, parsed object, schema check
and token usage for each resume.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common import (RESUME_FILES, RESUMES, extraction_messages, parse_json,  # noqa: E402
                    schema_errors)
from resume_reader import read_resume  # noqa: E402
import llm  # noqa: E402

prompt_name = sys.argv[1] if len(sys.argv) > 1 else "extract_v1"
OUT = Path(__file__).parent / "results" / f"{prompt_name}.json"

rows = []
for name in RESUME_FILES:
    text = read_resume(RESUMES / name)
    res = llm.ask_json_mode(extraction_messages(prompt_name, text), max_new_tokens=700)
    obj, err = parse_json(res["answer"])
    problems = [err] if err else schema_errors(obj)
    rows.append({"file": name, **res, "parsed": obj, "schema_errors": problems})
    status = "schema OK" if not problems else f"{len(problems)} schema error(s)"
    print(f"{name}: {status} | in {res['tokens_in']} out {res['tokens_out']} "
          f"tokens | {res['seconds']}s")
    for p in problems:
        print("    -", p)
    OUT.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")

ok = sum(not r["schema_errors"] for r in rows)
print(f"\n{prompt_name}: {ok}/{len(rows)} outputs match the schema; "
      f"tokens in {sum(r['tokens_in'] for r in rows)}, out {sum(r['tokens_out'] for r in rows)}; "
      f"{sum(r['seconds'] for r in rows):.0f}s total")
