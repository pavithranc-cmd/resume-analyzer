# Week 4 – Day 4: AI Resume Analyzer (weekly project)

Git branch `feature/resume-analyzer`. Local model `Qwen/Qwen2.5-0.5B-Instruct` (CPU, bfloat16). All resumes are dummy data.

- **[Part 1 – parsing, extraction schema, prompting](firsthalf/README.md)**: `read_resume()` for PDF/text with cleaning and clear errors; JSON schema; prompt v1 → v2 → v3 with error counts on 3 hand-checked resumes; bonus evidence quotes.
- **[Part 2 – validation, job matching, scoring](secondhalf/README.md)**: Pydantic `ResumeData` with retry and feedback (three designs compared); matching against 2 jobs, ranking, consistency check, fairness note; bonus keyword score vs LLM score.

```
day 4/
  make_samples.py   resume_reader.py   llm.py   json_prefix.py   models.py   retry.py   common.py
  data/resumes/     8 resumes + scanned.pdf, blank.pdf, empty.txt
  data/jobs/        python_developer.md, data_analyst.md, keywords.json
  data/gold.json    hand-written answers for 3 resumes
  schema/           resume_schema.json
  prompts/          extract_v1..v3, extract_evidence_v1, repair_v1, match_v1
  firsthalf/        Part 1 scripts, outputs, README
  secondhalf/       Part 2 scripts, outputs, README
```
