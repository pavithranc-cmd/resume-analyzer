# AI Resume Analyzer (Week 4 project)

Compares a resume with a job description and returns a match score, the skills found, the skills missing and the reasoning. There is a web page and an API. All resumes in this repo are dummy data.

## Purpose

It helps a recruiter decide **what to read first**. It does not decide who gets the job: the scores are not reliable enough for that (see [Limitations](#limitations)).

## Architecture

```
PDF / TXT / MD ──> resume_reader ──> extract (LLM, prompt) ──> Pydantic check ──> match (LLM) ──> Pydantic check ──> JSON
 or pasted text     clean text,        skills, years,            │        ▲         sees no name        score 0-100
                    clear errors       education, ...            └─repair─┘         and no gaps
                                                              at most 3 answers
```

| Folder | Content |
|---|---|
| [`api/`](api/README.md) | Part 3: FastAPI service and web page (`static/index.html`), prompts, every failure case with its status code |
| `tests/` | Part 4: pytest with `TestClient` and a mocked LLM |
| `evaluation/` | Part 4: golden set, precision/recall, score difference between 2 runs |
| [`docs/DEMO.md`](docs/DEMO.md) | 5-minute demo and prepared answers |
| [`firsthalf/`](firsthalf/README.md), [`secondhalf/`](secondhalf/README.md) | Parts 1 and 2: extraction prompts, validation with retry, job matching |
| `data/` | 8 dummy resumes, 3 holdout resumes, 2 jobs |

## Setup

Python 3.11 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy api\.env.example api\.env
```

`api/.env` is git-ignored. The settings that matter most, all described in [`api/.env.example`](api/.env.example):

| Setting | Meaning |
|---|---|
| `LLM_PROVIDER` | `local` = Qwen2.5-0.5B on this computer (free, no key, minutes per resume). `openai` = any OpenAI-compatible API |
| `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `LLM_MODEL` | Only for `openai` |
| `EXTRACT_PROMPT` | `extract_v3` (default) or `extract_v4` |

The local model must already be in the Hugging Face cache. To download it once: `hf download Qwen/Qwen2.5-0.5B-Instruct`.

## Run

```powershell
python -m uvicorn app:app --app-dir api --port 8001
```

Wait for `Uvicorn running on ...` (the local model takes a few minutes to load), then open http://localhost:8001 for the web page or http://localhost:8001/docs for the API docs.

```powershell
curl.exe http://localhost:8001/analyze -F "resume_file=@data/resumes/resume_02.pdf" -F "job_description=<data/jobs/data_analyst.md"
```

## Tests

```powershell
python -m pytest -q --cov
```

85 tests in about 3 seconds, 94% coverage of `api/` and `evaluation/evaluate.py`. The LLM is mocked, so they need no key, model or network. They cover success, invalid JSON then success, empty file, wrong type, scanned PDF, timeouts, rate limits and batches. Not covered: `local_llm.py`, which loads the real model.

## Evaluation

Golden set: 8 resumes with hand-written expected skills, names and years. Precision = correct skills / skills returned. Recall = correct skills / skills expected. If extraction fails for a resume, all its skills count as missed.

| Prompt | Valid | Precision | Recall | Name right | Years right |
|---|---|---|---|---|---|
| `extract_v3`, Day 4 answers | 7/8 | 0.93 | 0.77 | 5/8 | 6/8 |
| `extract_v4`, improved prompt | not measured yet | | | | |

**Biggest weakness: missed skills.** 12 of the 19 missed skills come from one resume, `resume_06`: the model wrote the year 2017 as "years of experience" three times, so validation rejected the whole answer. `extract_v4` targets this. It makes the model write out the calculation first (`work_dates`), and tells it to read the SKILLS section to the last line. Until it has been measured, `extract_v3` stays the default.

**Score stability:** in the Part 2 check, reversing the order of the skills list, with the same facts, changed the score by 5.7 points on average and by up to 20. The same-input-twice comparison for Part 4 has not been run yet.

```powershell
python evaluation/run_model.py extract golden extract_v4     # slow: runs the real model
python evaluation/evaluate.py -v                             # instant: scores the saved answers
```

## Limitations

- **It can be wrong.** Validation catches impossible values, not wrong values that look normal.
- **The score is weak.** It comes from a 0.5B model and changes when only the order of the skills changes.
- **Small test set.** 8 dummy resumes, written for this project, say little about real ones.
- **Prompt injection.** A resume could contain instructions to the model.
- **No login or rate limit.** Do not put the API on the internet as it is.
- Scanned PDFs are refused (no OCR). Slow with the local model.

## Fairness

- The scoring step never sees the name or the gaps, and a test checks this. The prompt allows only skills, years and education.
- Bias can still get in through university names, graduation years and wording. **No bias audit has been done.**
- Never reject anyone automatically with this tool. A person reads the resume and decides. Tell candidates that AI is used.
