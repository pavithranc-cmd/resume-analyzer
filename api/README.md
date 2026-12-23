# Week 4 – Day 5: AI Resume Analyzer, Part 3: FastAPI endpoint

A web API around the Day 4 pipeline: read resume → extract (Pydantic check, repair) → blind match against the job → score. All resumes are dummy data.

| File | What it does |
|---|---|
| `app.py` | Endpoints, input checks, error responses, request id and logging |
| `static/index.html` | Web page at `/`: upload or paste, score, skills, comparison of several resumes |
| `pipeline.py` | Extract → validate/repair → match; adds up tokens and cost |
| `llm_client.py` | LLM call with timeout and retries: `openai` (any compatible API) or `local` (Qwen2.5-0.5B) |
| `prompts/extract_v3.md`, `extract_v4.md` | Extraction prompts; choose with `EXTRACT_PROMPT` in `.env` (default v3) |
| `errors.py` | Every LLM failure with its status code and friendly message |
| `config.py`, `.env.example` | Settings and API key from `.env` (git-ignored) |
| `models.py`, `resume_reader.py`, `local_llm.py`, `json_prefix.py`, `prompts/` | From Day 4. Changes: uploads are read in memory, the local model can be stopped, the prompt uses today's date |
| `tests/run_cases.py`, `tests/fake_llm.py` | Runs every case below against a fake LLM server: no key, no cost |

## Run

From this folder:

```powershell
..\..\venv\Scripts\python.exe -m uvicorn app:app --port 8001
```

Wait for `Uvicorn running on ...` (the local model can take a few minutes to load), then open http://localhost:8001 for the web page or http://localhost:8001/docs for the API docs. To use a hosted model, set `LLM_PROVIDER=openai` and `OPENAI_API_KEY` in `.env`.

```powershell
curl.exe http://localhost:8001/analyze -F "resume_file=@samples/resume_01.pdf" -F "job_description=<samples/python_developer.md"
```

## Endpoints

| Endpoint | Input | Output |
|---|---|---|
| `POST /analyze` | `job_description` + `resume_file` (.pdf, .txt, .md) **or** `resume_text` | name, score, matched/missing skills, reasoning, `usage` (tokens, estimated cost), `request_id` |
| `POST /analyze-batch` (bonus) | `job_description` + up to 10 `resume_files` | one result per file with its own `status_code`, and total usage. At most 3 resumes at once (1 for the local model) |
| `GET /health` | – | 200 when configured, 503 when the API key is missing. Does not call the LLM |

## Submission: Failure case | Status code | Message

Produced by `python tests/run_cases.py`. The LLM failures come from the fake server, with a 1-second timeout so the test is quick (the hosted default is 20 seconds).

| # | Failure case | Status code | Message | LLM calls |
|---|---|---|---|---|
| 1 | LLM does not answer in time | 503 | The AI model did not answer within 1 seconds. Please try again in a minute. | 3 |
| 2 | LLM rate limit (429) | 503 | The AI service is busy right now. Please try again in a minute. | 3 |
| 3 | LLM returns invalid JSON every time | 502 | The AI model gave an unusable answer 3 times. Please try again, or have a person review this resume. | 3 |
| 4 | LLM server error (500) | 502 | The AI service returned an error. Please try again later. | 3 |
| 5 | LLM rejects the API key (401) | 502 | The AI service rejected our request. This is a problem on our side; please contact the administrator. | 1 |
| 6 | API key missing in .env | 503 | The AI service is not set up yet. Please contact the administrator. | 0 |
| 7 | Resume over the token limit | 413 | The resume has 6300 tokens; the limit is 3000. Please shorten it. | 0 |
| 8 | File over 2 MB | 413 | 'big.pdf' is too large. The limit is 2 MB per file. | 0 |
| 9 | Request far over the limit | 413 | The upload is too large. The limit is 2 MB per file. | 0 |
| 10 | Wrong file type (.png) | 415 | 'photo.png' is not supported. Please upload a .pdf, .txt or .md file. | 0 |
| 11 | Image renamed to .pdf | 415 | The content of 'photo.pdf' does not match its file type. | 0 |
| 12 | Scanned PDF without text | 422 | The resume could not be read: no text found (scanned file). | 0 |
| 13 | Empty file | 422 | The resume could not be read: file is empty (0 bytes). | 0 |
| 14 | Corrupt PDF | 422 | The resume could not be read: cannot open PDF (FileDataError). | 0 |
| 15 | No resume sent | 422 | Please send either resume_file or resume_text. | 0 |
| 16 | Job description missing | 422 | Please check your request: job_description: Field required. | 0 |

Errors look like `{"error": {"code": "...", "message": "..."}, "request_id": "..."}`.

## Design choices

- **502 or 503:** 503 = try again later (timeout, rate limit, not reachable; sends `Retry-After`). 502 = the LLM answered, but with an error or unusable output.
- **Retries:** timeouts, 429 and 5xx are retried twice with growing pauses. Invalid JSON gets up to 3 answers. A rejected key (401) is not retried. The local model's timeout is not retried either: it would time out again.
- **Checks before the LLM:** a bad file, a resume over 3,000 tokens or a missing key costs 0 LLM calls.
- **Secrets:** the key is a `SecretStr`, sent only in the request header. The provider's error text is never passed on, because it can contain part of the key. The test checks responses and logs for the key.
- **Logs:** request id, sizes, timing, error codes, tokens. No resume text and no model output.
- **Cost:** tokens × the prices in `.env`; retries and repairs are included. Without prices the cost is `null`.

## Limits

- The score is only as good as the model. Day 4 showed that the 0.5B model's scores are not reliable, so a person must decide.
- There is no login or rate limit on this API: do not put it on the internet as it is.
