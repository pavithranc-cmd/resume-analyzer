"""Bonus: deterministic keyword-match score vs the LLM score.

keyword score = 100 * (2 * required found + nice found) / (2 * required + nice)
searched with regexes in the cleaned resume text (no LLM involved), so the
same resume always gets the same score and every point can be traced to a word.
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
         "| Job | Candidate | Keyword score | LLM score | Difference | Required skills missing (keywords) |",
         "|---|---|---|---|---|---|"]
per_job = {}
for m in matches:
    text = read_resume(RESUMES / m["file"])
    kw, missing = keyword_score(text, m["job"])
    run = m["runs"][0]
    llm = run["data"]["score"] if run["ok"] else None
    per_job.setdefault(m["job"], []).append((m["candidate"], kw, llm))
    diff = "" if llm is None else f"{llm - kw:+d}"
    lines.append(f"| {m['job']} | {m['candidate']} | {kw} | {llm} | {diff} | {', '.join(missing) or '-'} |")

lines.append("")
for job, vals in per_job.items():
    pairs = [(k, l) for _, k, l in vals if l is not None]
    rho = spearmanr([k for k, _ in pairs], [l for _, l in pairs]).statistic
    mad = sum(abs(k - l) for k, l in pairs) / len(pairs)
    kw_rank = [c for c, _, _ in sorted(vals, key=lambda v: -v[1])]
    llm_rank = [c for c, _, _ in sorted(vals, key=lambda v: -(v[2] or -1))]
    lines += [f"**{job}**: Spearman rank correlation {rho:.2f}, mean absolute difference "
              f"{mad:.1f} points.",
              f"- keyword top 3: {', '.join(kw_rank[:3])}",
              f"- LLM top 3: {', '.join(llm_rank[:3])}", ""]
report = "\n".join(lines)
print(report)
(HERE / "results" / "bonus_keyword_vs_llm.md").write_text(report + "\n", encoding="utf-8")
