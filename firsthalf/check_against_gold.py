"""Compare extraction output with the hand-written gold answers (3 resumes).

Usage: python check_against_gold.py extract_v1
Counts errors for the factual fields automatically, using these rules:
  name     1 if wrong or missing
  years    1 if outside the accepted range (or null when dates exist)
  skills   1 per gold skill missed, 1 per skill that is NOT in the resume text
           (an extra skill whose words all appear in the resume is listed, not
           counted), 1 per item that glues several skills together, 1 if any
           skill is repeated
  education 1 per degree missed, 1 per wrong institution/year, 1 per entry that
           is not a degree in the resume
Strengths and gaps are judgement calls: they are printed for reading by hand,
and the hand count comes from manual_review_<prompt>.json (1 per claim the
resume does not support).
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from common import RESUMES  # noqa: E402
from resume_reader import read_resume  # noqa: E402

prompt_name = sys.argv[1] if len(sys.argv) > 1 else "extract_v1"
HERE = Path(__file__).parent
results = {r["file"]: r for r in json.loads((HERE / "results" / f"{prompt_name}.json")
                                            .read_text(encoding="utf-8"))}
gold_all = json.loads((ROOT / "data" / "gold.json").read_text(encoding="utf-8"))
manual_path = HERE / f"manual_review_{prompt_name}.json"
manual = json.loads(manual_path.read_text(encoding="utf-8")) if manual_path.exists() else {}


def norm(s):
    s = re.sub(r"\(.*?\)", "", str(s))          # "Python (scripting)" -> "Python"
    return re.sub(r"[^a-z0-9+#]", "", s.lower())


def check(file, gold, out, resume_text):
    if out is None:  # invalid JSON: nothing is usable, so every field is missed
        errors, _, _ = check(file, gold, {}, resume_text)
        return ["(output is not valid JSON - every field below is lost)"] + errors, [], [None, None]
    errors = []
    name = out.get("candidate_name")
    if not name or norm(name) != norm(gold["candidate_name"]):
        errors.append(f"name: got {name!r}, expected {gold['candidate_name']!r}")

    years = out.get("years_of_experience")
    lo, hi = gold["years_range"]
    if not isinstance(years, (int, float)) or not lo <= years <= hi:
        errors.append(f"years: got {years!r}, expected {lo}-{hi} ({gold['years_note']})")

    got = out.get("skills") or []
    got_norm = {norm(s): s for s in got if isinstance(s, str)}
    repeats = sorted({s for s in got if [norm(x) for x in got].count(norm(s)) > 1})
    if repeats:
        errors.append(f"skills repeated (schema says unique): {repeats}")
    matched, missed = set(), []
    for aliases in gold["skills"]:
        hit = [g for g in got_norm if g in {norm(a) for a in aliases}]
        if hit:
            matched.update(hit)
        else:
            missed.append(aliases)
    # an item that glues several gold skills together ("AWS-GLUE Redshift")
    # counts as 1 formatting error, not as several missed skills
    merged = {}
    for aliases in missed:
        holder = next((g for g in got_norm if g not in matched and any(
            re.search(rf"(?<![a-z]){re.escape(a.lower())}(?![a-z])", got_norm[g].lower())
            for a in aliases)), None)
        if holder:
            merged.setdefault(holder, []).append(aliases[0])
        else:
            errors.append(f"skill missed: {aliases[0]}")
    for g, parts in merged.items():
        matched.add(g)
        errors.append(f"skills merged into one item: {got_norm[g]!r} = {parts}")
    words_in_text = set(re.findall(r"[a-z0-9+#]+", resume_text.lower()))
    degrees = {norm(e["degree"]) for e in gold["education"]}
    extras_ok = []
    for g, original in got_norm.items():
        if g in matched:
            continue
        words = re.findall(r"[a-z0-9+#]+", re.sub(r"\(.*?\)", "", original.lower()))
        if re.fullmatch(r"\d{4}", original.strip()) or g in degrees:
            errors.append(f"not a skill (a year or a degree): {original!r}")
        elif words and all(w in words_in_text for w in words):
            extras_ok.append(original)       # e.g. "AWS S3" from "AWS (ECS, S3, Lambda)"
        else:
            errors.append(f"skill not in resume (invented): {original!r}")

    edu = [e for e in (out.get("education") or []) if isinstance(e, dict)]
    used = set()
    for ge in gold["education"]:
        inst = norm(ge["institution"])
        idx = next((i for i, e in enumerate(edu) if i not in used and (
            e.get("year") == ge["year"] or inst in norm(e.get("institution") or "")
            or inst in norm(e.get("degree") or ""))), None)
        if idx is None:
            errors.append(f"education missed: {ge['degree']}, {ge['institution']}, {ge['year']}")
            continue
        used.add(idx)
        e = edu[idx]
        if inst not in norm(e.get("institution") or ""):
            errors.append(f"education institution: got {e.get('institution')!r}, expected {ge['institution']!r}")
        if e.get("year") != ge["year"]:
            errors.append(f"education year: got {e.get('year')!r}, expected {ge['year']}")
    for i, e in enumerate(edu):
        if i not in used:
            errors.append(f"education entry that is not a degree in the resume: {e}")
    return errors, extras_ok, [out.get("strengths"), out.get("gaps")]


grand = 0
for file, gold in gold_all.items():
    if file.startswith("_"):
        continue
    out = results[file]["parsed"]
    errors, extras_ok, (strengths, gaps) = check(file, gold, out, read_resume(RESUMES / file))
    info =[e for e in errors if e.startswith("(")]
    errors = [e for e in errors if not e.startswith("(")]
    hand = manual.get(file, {})
    n_hand = hand.get("strengths_gaps_errors", 0)
    total = len(errors) + n_hand
    grand += total
    print(f"\n=== {file}: {len(errors)} automatic + {n_hand} by hand = {total} errors")
    for e in info + errors:
        print("  x", e)
    if extras_ok:
        print("  extra skills that are in the resume (not counted):", extras_ok)
    print("  strengths:", strengths)
    print("  gaps:     ", gaps)
    for note in hand.get("notes", []):
        print("  hand:", note)
print(f"\nTOTAL errors over 3 resumes ({prompt_name}): {grand}")
