"""Bonus: every skill comes with an evidence quote from the resume.

The quote is then checked by code, not trusted:
  verbatim   the evidence appears in the resume text (spacing ignored)
  names it   the skill name appears inside the evidence
A skill whose quote is not verbatim is a fabricated quote; a skill whose quote
does not name it is unsupported.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common import RESUME_FILES, RESUMES, extraction_messages, parse_json  # noqa: E402
from resume_reader import read_resume  # noqa: E402
import llm  # noqa: E402

PROMPT = "extract_evidence_v1"
OUT = Path(__file__).parent / "results" / f"bonus_{PROMPT}.json"


def squash(s):
    return re.sub(r"\s+", " ", s).strip().lower()


def core(skill):
    return squash(re.sub(r"\(.*?\)", "", skill))


rows, tot = [], {"skills": 0, "verbatim": 0, "names_it": 0, "both": 0}
for name in RESUME_FILES:
    text = read_resume(RESUMES / name)
    flat = squash(text)
    res = llm.ask_json_mode(extraction_messages(PROMPT, text), max_new_tokens=900)
    obj, err = parse_json(res["answer"])
    checked = []
    for item in (obj or {}).get("skills", []) if isinstance(obj, dict) else []:
        if not isinstance(item, dict):
            continue
        skill, ev = str(item.get("skill", "")), str(item.get("evidence", ""))
        verbatim = bool(ev.strip()) and squash(ev) in flat
        names_it = bool(core(skill)) and core(skill) in squash(ev)
        checked.append({"skill": skill, "evidence": ev,
                        "verbatim": verbatim, "names_it": names_it})
    n = len(checked)
    v = sum(c["verbatim"] for c in checked)
    m = sum(c["names_it"] for c in checked)
    b = sum(c["verbatim"] and c["names_it"] for c in checked)
    for k, x in zip(tot, (n, v, m, b)):
        tot[k] += x
    print(f"{name}: {n} skills | quote verbatim {v}/{n} | quote names the skill {m}/{n} | "
          f"both {b}/{n} | out {res['tokens_out']} tokens, {res['seconds']}s"
          + (f" | {err}" if err else ""))
    for c in checked:
        if not (c["verbatim"] and c["names_it"]):
            flag = "not verbatim" if not c["verbatim"] else "quote does not name skill"
            print(f"    x {c['skill']!r}: {flag}: {c['evidence'][:90]!r}")
    rows.append({"file": name, **res, "parsed": obj, "checked": checked})
    OUT.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")

print(f"\nAll 8: {tot['skills']} skills; quote copied verbatim {tot['verbatim']}; "
      f"quote names the skill {tot['names_it']}; fully supported {tot['both']} "
      f"({100 * tot['both'] / max(tot['skills'], 1):.0f}%)")
