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

from common import RESUMES  # noqa: E402
from matching import match_messages, profile_of  # noqa: E402
from models import MatchResult, ResumeData  # noqa: E402
from resume_reader import read_resume  # noqa: E402
from retry import call_with_retry, get_logger  # noqa: E402

HERE = Path(__file__).parent
OUT = HERE / "results"
log = get_logger(OUT)
JOBS = {"python_developer": "Python Developer", "data_analyst": "Data Analyst"}
PROMPT = sys.argv[1] if len(sys.argv) > 1 else "match_v2"

validated = json.loads((OUT / "validated.json").read_text(encoding="utf-8"))
real = {n: r for n, r in validated.items() if n.startswith("resume_")}
candidates = {name: r["data"] for name, r in real.items() if r["ok"]}
# resumes whose extraction failed are not scored automatically: a person
# reviews them. A reviewer's correction (human_review.json) is applied to the
# last model output and checked by the same ResumeData validation.
not_scored, corrected = {}, {}
review_file = HERE / "human_review.json"
reviews = json.loads(review_file.read_text(encoding="utf-8")) if review_file.exists() else {}
for name, r in real.items():
    if r["ok"]:
        continue
    fix = reviews.get(name)
    if fix and r.get("last_output"):
        obj = {**json.loads(r["last_output"]), **fix["set"]}
        data = ResumeData.model_validate_json(
            json.dumps(obj), context={"resume_text": read_resume(RESUMES / name)})
        candidates[name] = data.model_dump(mode="json")
        corrected[name] = fix["reviewer_note"]
    else:
        not_scored[name] = r["reason"]


# pairs already scored (an earlier, interrupted or partial run) are kept
done_file = OUT / "matches.json"
rows = json.loads(done_file.read_text(encoding="utf-8")) if done_file.exists() else []
done = {(r["file"], r["job"]) for r in rows}
for job_id, job_title in JOBS.items():
    job_text = (ROOT / "data" / "jobs" / f"{job_id}.md").read_text(encoding="utf-8")
    for file, data in candidates.items():
        if (file, job_id) in done:
            continue
        profile = profile_of(data)
        runs = []
        for run in (1, 2):
            r = call_with_retry(match_messages(profile, job_text, PROMPT), MatchResult,
                                f"{file} x {job_id} run {run}", log,
                                max_new_tokens=400, task="match",
                                no_repeat_ngram=12)
            runs.append(r.model_dump(mode="json"))
        label = data["candidate_name"] or f"(no name) {file}"
        if file in corrected:
            label += " (human-corrected)"
        rows.append({"file": file, "candidate": label, "job": job_id, "runs": runs})
        (OUT / "matches.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False),
                                          encoding="utf-8")


# ------------------------------------------------------------- report
def score(run):
    return run["data"]["score"] if run["ok"] else None


lines = [f"# Ranking with prompt {PROMPT} (LLM score, run 1; run 2 shown for consistency)", ""]
for job_id, job_title in JOBS.items():
    job_rows = [r for r in rows if r["job"] == job_id]
    job_rows.sort(key=lambda r: -1 if score(r["runs"][0]) is None else score(r["runs"][0]),
                  reverse=True)
    lines += [f"## {job_title}", "",
              "| Rank | Candidate | File | Score run 1 | Score run 2 | Same output? | Matched skills | Missing skills |",
              "|---|---|---|---|---|---|---|---|"]
    rank = 0
    for r in job_rows:
        a, b = r["runs"]
        if not (a["ok"] or b["ok"]):
            lines.append(f"| – | {r['candidate']} | {r['file']} | failed | failed | – | "
                         f"matching failed 3 times in both runs: send to human review | |")
            continue
        rank += 1
        same = a["ok"] and b["ok"] and a["data"] == b["data"]
        d = a["data"] if a["ok"] else {"matched_skills": [], "missing_skills": []}
        lines.append(f"| {rank} | {r['candidate']} | {r['file']} | {score(a)} | {score(b)} | "
                     f"{'yes' if same else 'NO'} | {', '.join(d['matched_skills'])} | "
                     f"{', '.join(d['missing_skills'])} |")
    for file, reason in not_scored.items():
        lines.append(f"| – | (not scored: send to human review) | {file} | – | – | – | "
                     f"extraction failed: {reason} | |")
    lines.append("")

both_ok = [r for r in rows if r["runs"][0]["ok"] and r["runs"][1]["ok"]]
identical = sum(r["runs"][0]["data"] == r["runs"][1]["data"] for r in both_ok)
same_score = sum(score(r["runs"][0]) == score(r["runs"][1]) for r in both_ok)
lines += [f"Consistency (pairs where both runs gave a valid answer: {len(both_ok)} of "
          f"{len(rows)}): {same_score}/{len(both_ok)} got the same score twice; "
          f"{identical}/{len(both_ok)} identical outputs (score, skills and reasoning)."]
for r in both_ok:
    a, b = r["runs"][0]["data"], r["runs"][1]["data"]
    if a != b:
        diff = [k for k in a if a[k] != b[k]]
        lines.append(f"- not identical: {r['candidate']} x {r['job']}: {', '.join(diff)} differ")
report = "\n".join(lines)
print(report)
(OUT / "ranking.md").write_text(report + "\n", encoding="utf-8")
