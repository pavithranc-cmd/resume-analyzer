"""Part 2, Task 2: match every validated resume against both jobs, twice.

- the matcher sees only skills, years, education and strengths: name and gaps
  are removed (blind screening; gaps can carry career-break reasons)
- each (resume, job) pair runs twice at temperature 0 to check consistency
- output is validated as MatchResult with the same retry loop as Task 1
Writes results/matches.json and results/ranking.md.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common import load_prompt  # noqa: E402
from models import MatchResult  # noqa: E402
from retry import call_with_retry, get_logger  # noqa: E402

HERE = Path(__file__).parent
OUT = HERE / "results"
log = get_logger(OUT)
JOBS = {"python_developer": "Python Developer", "data_analyst": "Data Analyst"}
PROFILE_FIELDS = ["skills", "years_of_experience", "education", "strengths"]

validated = json.loads((OUT / "validated.json").read_text(encoding="utf-8"))
candidates = {name: r["data"] for name, r in validated.items()
              if r["ok"] and not name.endswith("(forced)")}


def match_messages(profile, job_text):
    # The job description sits in the system message: it is the same for all
    # candidates, so its KV cache is computed once per job (prompt caching).
    return [
        {"role": "system", "content": load_prompt("match_v1") +
            f"\n\n<job_description>\n{job_text.strip()}\n</job_description>"},
        {"role": "user", "content":
            f"<candidate_profile>\n{json.dumps(profile, ensure_ascii=False)}\n"
            f"</candidate_profile>"},
    ]


rows = []
for job_id, job_title in JOBS.items():
    job_text = (ROOT / "data" / "jobs" / f"{job_id}.md").read_text(encoding="utf-8")
    for file, data in candidates.items():
        profile = {k: data[k] for k in PROFILE_FIELDS}
        runs = []
        for run in (1, 2):
            r = call_with_retry(match_messages(profile, job_text), MatchResult,
                                f"{file} x {job_id} run {run}", log,
                                max_new_tokens=400, task="match")
            runs.append(r.model_dump(mode="json"))
        rows.append({"file": file, "candidate": data["candidate_name"] or f"(no name) {file}",
                     "job": job_id, "runs": runs})
        (OUT / "matches.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False),
                                          encoding="utf-8")


# ------------------------------------------------------------- report
def score(run):
    return run["data"]["score"] if run["ok"] else None


lines = ["# Ranking (LLM score, run 1; run 2 shown for consistency)", ""]
for job_id, job_title in JOBS.items():
    job_rows = [r for r in rows if r["job"] == job_id]
    job_rows.sort(key=lambda r: -1 if score(r["runs"][0]) is None else score(r["runs"][0]),
                  reverse=True)
    lines += [f"## {job_title}", "",
              "| Rank | Candidate | File | Score run 1 | Score run 2 | Same output? | Matched skills | Missing skills |",
              "|---|---|---|---|---|---|---|---|"]
    for rank, r in enumerate(job_rows, 1):
        a, b = r["runs"]
        same = a["ok"] and b["ok"] and a["data"] == b["data"]
        d = a["data"] if a["ok"] else {"matched_skills": [], "missing_skills": []}
        lines.append(f"| {rank} | {r['candidate']} | {r['file']} | {score(a)} | {score(b)} | "
                     f"{'yes' if same else 'NO'} | {', '.join(d['matched_skills'])} | "
                     f"{', '.join(d['missing_skills'])} |")
    lines.append("")

pairs = [r for r in rows]
identical = sum(r["runs"][0]["ok"] and r["runs"][1]["ok"]
                and r["runs"][0]["data"] == r["runs"][1]["data"] for r in pairs)
same_score = sum(score(r["runs"][0]) == score(r["runs"][1]) for r in pairs)
lines += [f"Consistency: {same_score}/{len(pairs)} pairs got the same score twice; "
          f"{identical}/{len(pairs)} identical outputs (score, skills and reasoning)."]
report = "\n".join(lines)
print(report)
(OUT / "ranking.md").write_text(report + "\n", encoding="utf-8")
