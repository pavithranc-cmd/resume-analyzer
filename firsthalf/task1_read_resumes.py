"""Task 1: read every file in data/resumes, clean it, report characters and tokens.

Writes results/clean/<name>.txt for each readable resume (the text the LLM gets)
and results/task1_report.json.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pymupdf  # noqa: E402

from resume_reader import ResumeReadError, count_tokens, read_resume  # noqa: E402

RESUMES = ROOT / "data" / "resumes"
OUT = Path(__file__).parent / "results"
CLEAN = OUT / "clean"
CLEAN.mkdir(parents=True, exist_ok=True)


def raw_chars(path):
    """Characters before cleaning, to show what cleaning removed."""
    if path.suffix == ".pdf":
        with pymupdf.open(path) as doc:
            return sum(len(p.get_text()) for p in doc)
    return len(path.read_text(encoding="utf-8", errors="replace"))


report = []
for path in sorted(RESUMES.iterdir()):
    try:
        text = read_resume(path)
    except ResumeReadError as err:
        print(f"{path.name}: Error - {err}")
        report.append({"file": path.name, "ok": False, "error": str(err)})
        continue
    chars, tokens = len(text), count_tokens(text)
    print(f"{path.name}: {chars} characters, {tokens} tokens"
          f"   (raw {raw_chars(path)} chars before cleaning)")
    (CLEAN / f"{path.stem}.txt").write_text(text, encoding="utf-8")
    report.append({"file": path.name, "ok": True, "characters": chars,
                   "tokens": tokens, "raw_characters": raw_chars(path)})

ok = [r for r in report if r["ok"]]
print(f"\n{len(ok)} readable, {len(report) - len(ok)} rejected; "
      f"average {sum(r['tokens'] for r in ok) / len(ok):.0f} tokens per readable resume")
(OUT / "task1_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
