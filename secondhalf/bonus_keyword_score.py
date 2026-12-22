"""Bonus: deterministic keyword-match score vs the LLM score.

keyword score = 100 * (2 * required found + nice found) / (2 * required + nice)
searched with regexes in the cleaned resume text (no LLM involved), so the
same resume always gets the same score and every point can be traced to a word.
Compared with the LLM scores of match_v2 (results/matches.json) and, where
available, match_v1 (results/matches_v1.json).
"""
import json
import re
import sys
from pathlib import Path

from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from common import RESUMES  # noqa: E402
from resume_reader import read_resume  # noqa: E402

HERE = Path(__file__).parent
KEYWORDS = json.loads((ROOT / "data" / "jobs" / "keywords.json").read_text(encoding="utf-8"))
matches = json.loads((HERE / "results" / "matches.json").read_text(encoding="utf-8"))
v1_file = HERE / "results" / "matches_v1.json"
v1 = {(m["file"], m["job"]): m["runs"][0]["data"]["score"]
      for m in json.loads(v1_file.read_text(encoding="utf-8")) if m["runs"][0]["ok"]} \
    if v1_file.exists() else {}


def found(text, patterns):
    return any(re.search(rf"(?<![\w/]){p}(?![\w/])", text, re.IGNORECASE) for p in patterns)


def keyword_score(text, job):
    spec = KEYWORDS[job]
    req = {k: found(text, v) for k, v in spec["required"].items()}
    nice = {k: found(text, v) for k, v in spec["nice"].items()}
    total = 2 * len(req) + len(nice)
    got = 2 * sum(req.values()) + sum(nice.values())
    return round(100 * got / total), [k for k, v in req.items() if not v]


lines = ["# Bonus: keyword score vs LLM score", "",
         "| Job | Candidate | Keyword score | LLM v2 | v2 − keyword | LLM v1 | Required items missing (keywords) |",
         "|---|---|---|---|---|---|---|"]
per_job = {}
for m in sorted(matches, key=lambda m: (m["job"], m["file"])):
    text = read_resume(RESUMES / m["file"])
    kw, missing = keyword_score(text, m["job"])
    run = m["runs"][0]
    llm = run["data"]["score"] if run["ok"] else None
    old = v1.get((m["file"], m["job"]))
    per_job.setdefault(m["job"], []).append((m["candidate"], kw, llm, old))
    diff = "" if llm is None else f"{llm - kw:+d}"
    lines.append(f"| {m['job']} | {m['candidate']} | {kw} | {llm} | {diff} | "
                 f"{'' if old is None else old} | {', '.join(missing) or '-'} |")

lines.append("")


def rho(a, b):
    if len(set(a)) < 2 or len(set(b)) < 2:
        return float("nan")  # undefined when one side gives everyone the same score
    return spearmanr(a, b).statistic


for job, vals in per_job.items():
    pairs = [(k, l) for _, k, l, _ in vals if l is not None]
    kw_s, llm_s = [k for k, _ in pairs], [l for _, l in pairs]
    mad = sum(abs(k - l) for k, l in pairs) / len(pairs)
    old_pairs = [(k, o) for _, k, _, o in vals if o is not None]
    kw_rank = [f"{c} ({k})" for c, k, _, _ in sorted(vals, key=lambda v: -v[1])]
    llm_rank = [f"{c} ({l})" for c, _, l, _ in sorted(vals, key=lambda v: -(v[2] or -1))]
    lines += [f"**{job}**: Spearman rank correlation keyword vs LLM v2 = "
              f"{rho(kw_s, llm_s):.2f}; vs LLM v1 = "
              f"{rho([k for k, _ in old_pairs], [o for _, o in old_pairs]):.2f} "
              f"(nan = one side gives everyone the same score). "
              f"Mean absolute difference keyword vs v2: {mad:.1f} points; "
              f"LLM v2 score spread {min(llm_s)}-{max(llm_s)}, keyword spread "
              f"{min(kw_s)}-{max(kw_s)}.",
              f"- keyword top 3: {', '.join(kw_rank[:3])}",
              f"- LLM v2 top 3: {', '.join(llm_rank[:3])}", ""]
report = "\n".join(lines)
print(report)
(HERE / "results" / "bonus_keyword_vs_llm.md").write_text(report + "\n", encoding="utf-8")
