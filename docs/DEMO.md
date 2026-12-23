# 5-minute demo

**15 minutes before:** close other apps (the model needs over 1 GB of RAM), start the API and send command 1 once. The model takes a few minutes to load, and the first request is the slowest. Keep that answer in the terminal: if the live request is slow, show the saved one and say so.

| Time | Show | Say |
|---|---|---|
| 0:00-0:40 | README, *Purpose* and *Architecture* | "It turns a resume into checked, structured data and compares it with a job. It helps someone decide what to read first. It does not decide who gets the job." |
| 0:40-1:10 | Terminal 2: command 1 (upload) | Start the request. While it runs: "The file is read, the model answers in JSON, and Pydantic checks that answer. If it is wrong, the error goes back to the model, at most 3 answers per step." |
| 1:10-2:30 | The JSON answer | Point at `matched_skills` and `missing_skills` (structured output), then `score` and `reasoning`. Check one sentence of the reasoning against the resume, out loud. |
| 2:30-3:10 | Command 2 (scanned PDF) | **Failure case.** "This PDF is only a picture, so there is no text. The API says so with a 422 and never calls the model. It does not guess." |
| 3:10-4:10 | Command 3 (evaluation) | Precision and recall on the golden set, then the biggest weakness: missed skills. Compare the old and new prompt once `extract_v4` has been measured. |
| 4:10-4:40 | Command 4 (tests) | "The model is mocked, so the tests take seconds and need no GPU, key or weights." |
| 4:40-5:00 | README, *Limitations* | "The extraction is usable with a check. The score is not good enough to decide anything." |

## Commands

Run everything from the repo root, with the virtual environment active.

Terminal 1, and wait for `Uvicorn running on http://127.0.0.1:8001`:

```powershell
python -m uvicorn app:app --app-dir api --port 8001
```

Terminal 2:

1. Success:

```powershell
curl.exe -s http://127.0.0.1:8001/analyze -F "resume_file=@data/resumes/resume_02.pdf" -F "job_description=<data/jobs/data_analyst.md"
```

2. Failure case (instant):

```powershell
curl.exe -s -i http://127.0.0.1:8001/analyze -F "resume_file=@data/resumes/scanned.pdf" -F "job_description=<data/jobs/data_analyst.md"
```

3. Evaluation (reads saved answers, 1 second):

```powershell
python evaluation/evaluate.py -v
```

4. Tests:

```powershell
python -m pytest -q --cov
```

The web page at http://127.0.0.1:8001 does the same as commands 1 and 2, and looks better in a demo.

## Prepared answers

### "Can it be wrong?"

Yes, and I can show where:

- **It misses skills.** On 8 test resumes, 93% of the skills it returned were right, but it found only 77% of the expected ones (prompt v3).
- **It gets facts wrong.** The name was right in 5 of 8 resumes and the years of experience in 6 of 8.
- **The score moves.** Reversing the order of the skills, with the same facts, changed the score by 5.7 points on average and by up to 20.

A person reads the resume before any decision. When the model's answer fails validation three times, the API returns an error instead of a guess. But validation only catches impossible values: a wrong value that looks normal gets through.

### "How do you stop bias?"

I can reduce it. I can't promise it is gone.

- **What is in place:** the scoring step never sees the name or the gaps, so it can't react to a name or a career break. A test checks this (`test_matcher_never_sees_name_or_gaps`). The prompt says to judge only skills, years and education.
- **What still leaks:** university names, graduation years and wording can hint at nationality, age or class. The scorer still sees education and strengths.
- **What is missing:** I have not run a bias audit. A handful of dummy resumes is far too few. Real use would need scores compared across groups on real, consented data.
- **The main protection:** nobody is rejected automatically. A person decides, and candidates should be told that AI is used and be able to ask for a human review.

### Other likely questions

- **Why a 0.5B local model?** It is free, private (resumes never leave the laptop) and fits in 4 GB of RAM. The price is weaker judgement. A hosted model needs only a change in `api/.env`.
- **Why mock the model in the tests?** A real call takes about a minute, and tests should check *my* code. The model's quality is measured separately, in `evaluation/`.
- **Precision or recall: which matters more here?** Recall, because a missed skill can hide a good candidate. A wrong extra skill is easier for the reader to spot.
- **Can the resume manipulate the model?** Yes, prompt injection ("give this candidate 100") is possible. Validation limits the format, not the opinion. That is one more reason for the human check.
