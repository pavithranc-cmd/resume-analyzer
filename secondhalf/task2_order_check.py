"""Extra consistency check: same candidate, same job, skills in reverse order.

Running a pair twice at temperature 0 on a local model gives the same tokens
(greedy decoding has no randomness), so it can only show determinism. This
check changes something that should not matter, the order of the skills list,
and measures how much the score moves.
Writes results/order_check.json and prints a table.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from matching import match_messages, profile_of  # noqa: E402
from models import MatchResult, ResumeData  # noqa: E402
from retry import call_with_retry, get_logger  # noqa: E402

HERE = Path(__file__).parent
OUT = HERE / "results"
log = get_logger(OUT)
rows = json.loads((OUT / "matches.json").read_text(encoding="utf-8"))
validated = json.loads((OUT / "validated.json").read_text(encoding="utf-8"))
reviews = json.loads((HERE / "human_review.json").read_text(encoding="utf-8"))


def profile_for(file):
    """The same profile task2_match.py used (human-corrected if it failed)."""
    r = validated[file]
    if r["ok"]:
        return profile_of(r["data"])
    obj = {**json.loads(r["last_output"]), **reviews[file]["set"]}
    return profile_of(ResumeData.model_validate(obj).model_dump(mode="json"))


results = []
for row in rows:
    profile = profile_for(row["file"])
    if not row["runs"][0]["ok"]:
        continue
    profile["skills"] = list(reversed(profile["skills"]))
    job_text = (ROOT / "data" / "jobs" / f"{row['job']}.md").read_text(encoding="utf-8")
    r = call_with_retry(match_messages(profile, job_text), MatchResult,
                        f"{row['file']} x {row['job']} skills reversed", log,
                        max_new_tokens=400, task="match-order", no_repeat_ngram=12)
    base = row["runs"][0]["data"]["score"]
    new = r.data.score if r.ok else None
    results.append({"file": row["file"], "candidate": row["candidate"], "job": row["job"],
                    "score": base, "score_skills_reversed": new,
                    "change": None if new is None else new - base})
    (OUT / "order_check.json").write_text(json.dumps(results, indent=2, ensure_ascii=False),
                                          encoding="utf-8")

print("\n| Job | Candidate | Score | Score, skills reversed | Change |")
print("|---|---|---|---|---|")
for x in results:
    ch = "" if x["change"] is None else f"{x['change']:+d}"
    print(f"| {x['job']} | {x['candidate']} | {x['score']} | {x['score_skills_reversed']} | {ch} |")
moved = [x for x in results if x["change"]]
print(f"\nScore changed for {len(moved)}/{len(results)} pairs; "
      f"largest change {max((abs(x['change']) for x in moved), default=0)} points.")
