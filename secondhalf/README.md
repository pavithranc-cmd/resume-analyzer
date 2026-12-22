# Week 4 – Day 4 (second half): AI Resume Analyzer, Part 2: validation, job matching, scoring

**Branch:** `feature/resume-analyzer` · **Model:** `Qwen/Qwen2.5-0.5B-Instruct`, local CPU, bfloat16, JSON mode, temperature 0 (greedy). See the [first-half README](../firsthalf/README.md) for the setup and why bfloat16.
**Input:** the 8 dummy resumes from Part 1, extracted with the final prompt [`extract_v3`](../prompts/extract_v3.md).

| File | What it does |
|---|---|
| `../models.py` | Pydantic models: `ResumeData`, `MatchResult`, plus the `Success` / `Failure` / `Attempt` objects; `short_errors()` turns Pydantic errors into lines like `years_of_experience must be <= 50` |
| `../retry.py` | `call_with_retry()`: call → `model_validate_json` → on error, retry (max 3) with the error sent back; logs every attempt with token usage |
| `../llm.py` | JSON mode with an optional repetition guard (`no_repeat_ngram`) |
| `../prompts/repair_v1.md`, `match_v1.md` | Repair prompt (Task 1), matching prompt (Task 2) |
| `../data/jobs/*.md`, `keywords.json` | The 2 job descriptions; keyword lists for the bonus |
| `task1_validate_retry.py` | Task 1: the 8 resumes + the empty resume through validation and retry |
| `human_review.json` | A reviewer's correction for the one resume that failed 3 times |
| `../matching.py` | Builds the matcher's input (blind profile) and messages |
| `task2_match.py` | Task 2: 8 resumes × 2 jobs × 2 runs, ranking, consistency → `results/ranking.md` (`ranking_v1.md` = first prompt) |
| `task2_order_check.py` | Extra consistency check: the same pairs with the skills list reversed → `results/order_check.json` |
| `bonus_keyword_score.py` | Bonus: deterministic keyword score vs LLM score → `results/bonus_keyword_vs_llm.md` |
| `results/attempts*.log`, `attempts*.jsonl` | Every attempt: errors, tokens in/out, seconds, the output |
| `results/validated*.json` | Success or failure object for each file (`_chat`, `_restate` = the two earlier retry designs) |

Run from this folder:

```
$env:PYTHONIOENCODING="utf-8"
..\..\..\venv\Scripts\python.exe task1_validate_retry.py extract_v3 repair grounding 12
..\..\..\venv\Scripts\python.exe task2_match.py match_v2
..\..\..\venv\Scripts\python.exe task2_order_check.py
..\..\..\venv\Scripts\python.exe bonus_keyword_score.py
```

---

## Task 1 – Validation and Retry

### The Pydantic model

```python
Years = Annotated[float, Field(ge=0, le=50, strict=True)]   # "5" (a string) is rejected

class Education(BaseModel):
    degree: str = Field(min_length=1)
    institution: str | None = None
    year: int | None = Field(default=None, ge=1950, le=2030)

class ResumeData(BaseModel):
    candidate_name: str | None                 # required key, may be null
    skills: list[str] = Field(min_length=1)    # not empty; repeats are dropped
    years_of_experience: Years | None          # 0 <= years <= 50
    education: list[Education]
    strengths: list[str] = Field(max_length=3)
    gaps: list[str] = Field(max_length=3)
    # + validators: blank skills removed; "skills list must not be empty";
    #   grounding (when context={"resume_text": ...} is given): the name and
    #   every skill must appear in the resume text
```

The **grounding check** is lenient: every word of the skill must occur in the resume, so "AWS S3" passes for "AWS (ECS, S3, Lambda)". I added it after the first run, where a blank resume passed validation with an invented person (see below).

### How the retry loop works
1. The model answers in JSON mode.
2. `ResumeData.model_validate_json(answer, context=...)` validates it.
3. On a `ValidationError`, the errors become short lines (`years_of_experience must be <= 50 (got 2017)`) and go back to the model.
4. At most 3 attempts. After the 3rd failure the loop returns a **`Failure` object**, never an exception, so a batch run carries on:
```json
{"ok": false, "source": "resume_06.pdf", "stage": "validation",
 "reason": "output failed validation 3 times: years_of_experience must be <= 50 (got 2017)",
 "attempts": [...], "last_output": "{\"candidate_name\": \"VIKRAM SETHI\", ...}"}
```
5. An unreadable file fails **before** the model with `stage: "input"` and 0 tokens spent:
```json
{"ok": false, "source": "empty.txt", "stage": "input", "reason": "file is empty (no text)"}
```

**Every attempt is logged** (`results/attempts.log` for reading, `attempts.jsonl` for code) with its errors, tokens in/out, seconds and the output.

### Three ways of sending the error back: what worked
The first two designs failed, so I tried three. All were run on the same 8 resumes and the empty one:

| | 1. "chat" | 2. "restate" | 3. "repair" (final) |
|---|---|---|---|
| How the error goes back | bad answer as an assistant turn + user turn with the errors | original prompt again, errors + a fix hint added to the user message | keep the fields that passed; send only the failed fields, their errors and the resume; merge the reply and validate everything again |
| Grounding check | no (added after this run) | yes | yes |
| Repetition guard | no | no | yes (12-token) |
| resume_01 (5 strengths) | failed ×3: **the same 188 tokens every time** | failed ×3: changed, but looped to the token limit | **success at attempt 2** |
| resume_04 (4 strengths) | failed ×3 (same answer) | failed ×3 (same answer) | **success at attempt 2** |
| resume_06, messy (years = 2017, 5 strengths) | failed ×3 | failed ×3 | strengths fixed, **years still 2017 ×3 → failure** |
| empty resume, forced through the model | **"success" at attempt 2 with an invented person** | failed ×3 → failure object | failed ×3 → failure object |
| Resumes validated (of 8) | 5 | 5 | **7** |
| Tokens, all attempts | 17,889 | 17,877 | **10,880** |

### Output of the final run (`task1_output.txt`, timestamps and seconds removed)

```
resume_01.pdf Attempt 1: validation error (strengths must have at most 3 items) | tokens in 951 out 188
resume_01.pdf Attempt 2 [repair of strengths]: success | tokens in 539 out 48
resume_02.pdf Attempt 1: success | tokens in 856 out 126
resume_03.txt Attempt 1: success | tokens in 827 out 134
resume_04.pdf Attempt 1: validation error (strengths must have at most 3 items) | tokens in 858 out 161
resume_04.pdf Attempt 2 [repair of strengths]: success | tokens in 444 out 46
resume_05.txt Attempt 1: success | tokens in 899 out 155
resume_06.pdf Attempt 1: validation error (years_of_experience must be <= 50 (got 2017); strengths must have at most 3 items) | tokens in 817 out 148
resume_06.pdf Attempt 2 [repair of strengths, years_of_experience]: validation error (years_of_experience must be <= 50 (got 2017)) | tokens in 443 out 31
resume_06.pdf Attempt 3 [repair of years_of_experience]: validation error (years_of_experience must be <= 50 (got 2017)) | tokens in 373 out 14
resume_06.pdf FAILED after 3 attempts
resume_07.txt Attempt 1: success | tokens in 803 out 119
resume_08.pdf Attempt 1: success | tokens in 810 out 103
empty.txt rejected before the LLM: file is empty (no text) | 0 tokens
empty.txt (forced) Attempt 1: validation error (skills list must not be empty) | tokens in 637 out 36
empty.txt (forced) Attempt 2 [repair of skills]: validation error (skills list must not be empty) | tokens in 150 out 7
empty.txt (forced) Attempt 3 [repair of skills]: validation error (skills list must not be empty) | tokens in 150 out 7
empty.txt (forced) FAILED after 3 attempts
```

The expected pattern ("Attempt 1: validation error, Attempt 2: success") appears for resume_01 and resume_04. For the years error the model never got there: given "Total Exp - 2017 to date", it returned 2017 again even when asked for that one field alone with the hint "2017 is a calendar year, not a number of years". That resume ends as a failure object, and a reviewer fixes the one field (`human_review.json`: 9 years). The fix is validated again before the resume is matched.

### The messy and the empty resume
- **Messy (resume_06)**: messy text alone did not break the reader or the JSON. What broke was a *misleading phrase*: "Total Exp - 2017 to date". The validator caught the wrong value every time (2017 > 50). The model could not fix it. **Validation can tell that a value is wrong, not what the right value is.**
- **Empty (empty.txt)**: the real pipeline stops it at the input check. Forced through the model, attempt 1 was honest (`"skills": []`). Under the first design, when told "skills list must not be empty", the model **copied the worked example from the prompt**: `{"candidate_name": "Jordan Lee", "skills": ["Kotlin", "Jetpack Compose", ...]}`. That passed every type check. A retry loop that only says "fix this" pushes the model to make things up. The grounding check now rejects it: "candidate_name 'Jordan Lee' does not appear in the resume". The feedback message also says "do not invent facts to make it pass". With both, the empty resume fails 3 times, as it should.

### What validation still lets through
These passed validation, and they are still wrong:
- `"gaps": ["No degree listed"]` for Priya, who has a B.Tech.
- `"gaps": ["HealthBridge", "HealthBridge", "HealthBridge"]` for Sarah.
- `"candidate_name": "C-4471"`: an ID, though grounding passes because it is in the text.
- "Lakshmi Krishna" for "LAKSHMI KRISHNAN": the substring check passes.
- resume_06's repaired strengths are bare skills (`["Spark", "AWS Glue", "Redshift"]`).

**Pydantic checks shape and limits, not truth.**

---

## Task 2 – Job Description Matching

### The two jobs (`../data/jobs/`)

| | Python Developer (Backend) | Data Analyst |
|---|---|---|
| Required | 3+ yrs · Python · Django/FastAPI/Flask · REST APIs · SQL database · Git | 2+ yrs · SQL · Excel · Power BI/Tableau · Python (pandas) · statistics |
| Nice to have | Docker · cloud · Celery/Redis · CI/CD · pytest | A/B testing · cloud warehouse · Google Analytics · stakeholders · forecasting |

### The matching prompt
- **Blind input.** The matcher gets only `skills`, `years_of_experience`, `education` and `strengths`. The name and `gaps` are removed: gaps can carry the reason for a career break ("Full-time caregiver for a family member").
- **Cached job.** The job description sits in the system message, so its KV cache is computed once per job.
- **Validated output.** The answer is validated as `MatchResult` (`score` an int 0–100, `matched_skills`, `missing_skills`, `reasoning` of at least 20 characters), with the same retry loop as Task 1.
- **Every pair twice.** Each pair runs twice at temperature 0: 8 resumes × 2 jobs × 2 = 32 calls (resume_06 with the reviewer's correction).

| Version | Change | Result |
|---|---|---|
| [`match_v1`](../prompts/match_v1.md) | `score` first, then the lists; guide "85-100 meets every required item …" | **85 for 13 of 14 pairs** (Daniel Kim got 88 as a Python Developer). The graphic designer scored the same as the Python developer. The model writes the number before it compares anything, and copies the first number in the guide. |
| [`match_v2`](../prompts/match_v2.md) (final) | lists and reasoning **first**, `score` **last**; bands tied to the share of Required items met; job wording for matched items | some spread (75–95), but see below |

### Ranking table (match_v2)

Ties keep file order. For comparison, the keyword score is the bonus's deterministic score. The full table with matched and missing skills is in `results/ranking.md`.

**Python Developer**

| Rank | Candidate | LLM score run 1 / run 2 | Keyword score |
|---|---|---|---|
| 1 | Priya Raman (resume_01) | 85 / 85 | 100 |
| 2 | Sarah Okafor (resume_03) | 85 / 85 | 40 |
| 3 | Lakshmi Krishnan (resume_05)¹ | 85 / 85 | 27 |
| 4 | no name, C-4471 (resume_07) | 85 / 85 | 40 |
| 5 | Arjun Nair (resume_02) | 75 / 75 | 27 |
| 6 | Daniel Kim (resume_04) | 75 / 75 | 27 |
| 7 | Tomás Ferreira (resume_08) | 75 / 75 | 0 |
| – | Vikram Sethi (resume_06, human-corrected) | failed / failed: the model looped and filled the list with `null`, 3 attempts in each run → **human review** | 40 |

**Data Analyst**

| Rank | Candidate | LLM score run 1 / run 2 | Keyword score |
|---|---|---|---|
| 1 | Sarah Okafor (resume_03) | 95 / 95 | 40 |
| 2 | no name, C-4471 (resume_07) | 95 / 95 | 13 |
| 3 | Priya Raman (resume_01) | 85 / 85 | 27 |
| 4 | Arjun Nair (resume_02) | 85 / 85 | 80 |
| 5 | Daniel Kim (resume_04) | 85 / 85 | 13 |
| 6 | Tomás Ferreira (resume_08) | 85 / 85 | 0 |
| 7 | Vikram Sethi (resume_06, human-corrected) | 85 / 85 | 33 |
| 8 | Lakshmi Krishnan (resume_05)¹ | **75 / 75** | **87** |

¹ The pipeline's label is "Lakshmi Krishna": the extraction dropped the last letter of the name (Part 1).

### Consistency check
- **Run twice at temperature 0:** 15 of 15 pairs with a valid answer gave **the same score and the identical output** (same tokens). The 16th pair failed both runs in the same way. On a local model, greedy decoding has no randomness, so this only proves determinism. Hosted APIs do not promise identical outputs even at temperature 0 (batching, hardware), so there the check would mean more.
- **A harder check** (`task2_order_check.py`): the same pair with the skills list in **reverse order**, which changes nothing about the candidate:

| Change in score | Pairs |
|---|---|
| 0 | 7 |
| ±10 | 6 (e.g. Priya, Python Developer 85 → 95; Arjun, Data Analyst 85 → 75) |
| −20 | 1 (C-4471, Data Analyst 95 → 75) |
| failed (looped) | 1 (Priya, Data Analyst) |

  **7 of 15 scores moved, by up to 20 points**, because of order alone. Lakshmi moves from 75 to 85, which would change her rank. The score is repeatable but not stable.

### What is wrong with this ranking
- **The best-qualified analyst is last.** Lakshmi meets every Required item of the Data Analyst job (keyword score 87). The model gives her 75 and writes that she lacks "forecasting", which is in her profile.
- **Reasoning that is not true.**
  - C-4471, a JavaScript developer, gets 95 for Data Analyst. The reasoning says "a good understanding of SQL, Excel, and BI tools like Power BI and Tableau". None of these are in the profile, and the model's own `missing_skills` lists them.
  - The graphic designer's reasoning starts "a strong background in Python, including Django, FastAPI, and Flask".
- **`matched_skills` is mostly the candidate's own skill list**, not the job's items, even with v2's "write each item in the job's words". It includes "2020" and "2023", which came from the extraction mistakes.
- **Scores are squeezed into 75–95.** A designer with none of the Required items gets 75–85 (keyword score 0).
- **What the pipeline got right:** blind input, schema-valid output, a failure that went to human review instead of a made-up score, and a log of every attempt. The weak part is the model's judgement. A 0.5B model cannot compare two lists reliably.

### Fairness note
1. **Proxies leak in even when the name is hidden:**
   - a dated caregiving break, graduation years, university names and how polished a resume looks stand in for gender, age, nationality and class;
   - here the one resume the pipeline could not read was the messy one;
   - keyword lists reward people who use the "right" words.
2. **The scores look precise but are not:**
   - v1 gave 85 to almost every pair, a graphic designer included;
   - v2 ranked the strongest analyst last and wrote reasoning that contradicts its own lists;
   - scores moved up to 20 points when only the skill order changed;
   - yet every run was 100% repeatable, so "consistent" proves nothing about "correct".
3. **A human decides; the model only sorts the reading pile:**
   - a person reads every resume before anyone is rejected;
   - the reviewer checks matched and missing skills against the resume text, not the number;
   - every failure (here resume_06) and every case near a cut-off goes to a person;
   - nothing is rejected automatically.
4. **Audit and be open:**
   - log every score with its prompt version and input;
   - compare pass rates across groups regularly (a bias audit);
   - tell candidates that AI is used and let them ask for a human review;
   - hiring is a high-risk use under the EU AI Act, and NYC Local Law 144 requires bias audits for such tools.

### Submission summary
- **Ranking tables:** above (`results/ranking.md`). v1's ranking is in `results/ranking_v1.md`.
- **Fairness note:** above.

---

## Bonus – deterministic keyword score vs LLM score

`bonus_keyword_score.py` searches the **cleaned resume text** (no LLM) with the regex lists in `../data/jobs/keywords.json`:

score = 100 × (2 × Required found + Nice found) ÷ (2 × Required + Nice)

The same resume always gets the same score, and every point traces back to a word. Full table: `results/bonus_keyword_vs_llm.md`.

| | Python Developer | Data Analyst |
|---|---|---|
| Keyword top 3 | Priya 100 · Sarah 40 · Vikram 40 | **Lakshmi 87 · Arjun 80** · Sarah 40 |
| LLM v2 top 3 | Priya 85 · Sarah 85 · Lakshmi 85 | Sarah 95 · C-4471 95 · Priya 85 |
| Spearman rank correlation, keyword vs LLM v2 | 0.76 | **−0.34** |
| Spearman, keyword vs LLM v1 | −0.21 | undefined (v1 gave everyone 85) |
| Score range | keyword 0–100, LLM 75–85 | keyword 0–87, LLM 75–95 |
| Mean absolute difference | 47.7 points | 52.6 points |

- **The keyword score puts the people I would shortlist on top:** Priya for the Python job, Lakshmi and Arjun for the analyst job. For the analyst job the LLM's order runs nearly opposite to it (ρ = −0.34).
- **The LLM inflates weak matches:** +45 to +85 points above the keyword score for candidates who miss most Required items. Its top scores are no higher than a weak candidate's.
- **The keyword score has its own blind spots:**
  - It counts a word, not skill depth: Daniel's "Python scripts" counts the same as Priya's 6 years of Python.
  - It needs every synonym listed: I added `pyhton` for the messy resume, and "REST" had to be a pattern.
  - It misses skills that are described rather than named.
  - It can be gamed by stuffing keywords into the resume.
- **Use them together:** flag every pair where the two scores differ by more than 40 points for human review. Here that would flag **12 of 15 pairs**, which says this LLM's scores should not be used at all, at least at this model size.
