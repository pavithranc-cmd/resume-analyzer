"""AI Resume Analyzer API (Week 4, Part 3).

Run:  python -m uvicorn app:app --port 8001     then open http://localhost:8001
"""
import asyncio
import contextvars
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

import pipeline
from config import ROOT, load_settings
from errors import ApiError
from llm_client import make_client
from resume_reader import ResumeReadError, clean_resume_text, read_resume_bytes

# ----------------------------------------------------------------- logging
# Logs hold request ids, sizes, timings and error codes. Never the API key,
# resume text, job text or model output.
request_id = contextvars.ContextVar("request_id", default="-")
log = logging.getLogger("analyzer.api")


class _RequestIdFilter(logging.Filter):
    def filter(self, record):
        record.request_id = request_id.get()
        return True


def _setup_logging():
    root = logging.getLogger("analyzer")
    if root.handlers:
        return
    handler = logging.StreamHandler()
    handler.addFilter(_RequestIdFilter())
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"))
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    root.propagate = False


_setup_logging()
settings = load_settings()


@asynccontextmanager
async def lifespan(app):
    # loading the local model blocks startup, so /health answers only when ready
    app.state.client = make_client(settings)
    log.info("started: provider=%s model=%s key_configured=%s", settings.provider,
             settings.model, bool(settings.api_key.get_secret_value()))
    yield
    await app.state.client.close()


app = FastAPI(title="AI Resume Analyzer", version="1.0", lifespan=lifespan,
              description="Compares a resume with a job description. The score only helps "
                          "sort the reading pile: a person makes the decision.")


# ----------------------------------------------------------------- responses
class UsageOut(BaseModel):
    model: str
    llm_calls: int
    input_tokens: int
    output_tokens: int
    total_tokens: int
    estimated_cost_usd: float | None


class AnalyzeResponse(BaseModel):
    candidate_name: str | None
    score: int
    matched_skills: list[str]
    missing_skills: list[str]
    reasoning: str
    usage: UsageOut
    request_id: str


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
    request_id: str


class BatchItem(BaseModel):
    filename: str
    status_code: int
    result: AnalyzeResponse | None = None
    error: ErrorDetail | None = None


class BatchResponse(BaseModel):
    succeeded: int
    failed: int
    results: list[BatchItem]
    usage: UsageOut
    request_id: str


class HealthResponse(BaseModel):
    status: str
    provider: str
    model: str


EXAMPLE_JOB = ("Python Developer (Backend). Required: 3+ years of software development, "
               "Python, FastAPI or Django, REST API design, PostgreSQL, Git. "
               "Nice to have: Docker, AWS, pytest.")
EXAMPLE_RESUME = ("Jordan Lee\nBackend Developer with 4 years of experience.\n"
                  "Backend Developer, AppWorks (Jan 2022 - Present): built REST APIs in "
                  "Python and FastAPI on PostgreSQL.\nSkills: Python, FastAPI, PostgreSQL, "
                  "Git, Docker\nBSc Computer Science, Example University, 2021")
EXAMPLE_RESULT = {
    "candidate_name": "Jordan Lee", "score": 78,
    "matched_skills": ["Python", "FastAPI", "PostgreSQL", "Git", "Docker"],
    "missing_skills": ["AWS"],
    "reasoning": "The profile shows all Required items and one Nice-to-have item (Docker).",
    "usage": {"model": "gpt-6-luna", "llm_calls": 2, "input_tokens": 1650,
              "output_tokens": 260, "total_tokens": 1910, "estimated_cost_usd": 0.000295},
    "request_id": "3f9c1a7be204"}


def _error_doc(description, code, message):
    return {"model": ErrorResponse, "description": description,
            "content": {"application/json": {"example": {
                "error": {"code": code, "message": message}, "request_id": "3f9c1a7be204"}}}}


ERROR_DOCS = {
    413: _error_doc("File or text too large", "resume_too_long",
                    "The resume has 4120 tokens; the limit is 3000. Please shorten it."),
    415: _error_doc("Not a PDF or text file", "unsupported_file_type",
                    "'photo.png' is not supported. Please upload a .pdf, .txt or .md file."),
    422: _error_doc("Missing field or unreadable resume", "unreadable_resume",
                    "The resume could not be read: no text found (scanned file)."),
    502: _error_doc("The LLM returned an error or unusable output", "llm_invalid_output",
                    "The AI model gave an unusable answer 3 times. Please try again, or "
                    "have a person review this resume."),
    503: _error_doc("The LLM timed out, is busy or is not reachable", "llm_timeout",
                    "The AI model did not answer within 20 seconds. Please try again in a minute."),
}


# ----------------------------------------------------------------- errors
def _error_response(status, code, message, retry_after=None):
    headers = {"Retry-After": str(retry_after)} if retry_after else None
    return JSONResponse({"error": {"code": code, "message": message},
                         "request_id": request_id.get()}, status, headers)


@app.middleware("http")
async def request_context(request: Request, call_next):
    """Request id, one log line per request, early size check, last-resort 500."""
    token = request_id.set(uuid.uuid4().hex[:12])
    start = time.perf_counter()
    try:
        # Refuse a huge body before it is parsed. The exact per-file check
        # comes later; 1 MB extra leaves room for the text fields.
        files = settings.batch_max_files if request.url.path == "/analyze-batch" else 1
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > files * settings.max_file_bytes + 1024 * 1024:
            response = _error_response(413, "request_too_large",
                                       "The upload is too large. " + _file_limit())
        else:
            response = await call_next(request)
    except Exception as exc:
        # The type and place are enough to find a bug; exception texts can
        # quote the resume, so they stay out of the log.
        tb = exc.__traceback__
        while tb.tb_next:
            tb = tb.tb_next
        log.error("unhandled %s at %s:%d", type(exc).__name__,
                  Path(tb.tb_frame.f_code.co_filename).name, tb.tb_lineno)
        response = _error_response(500, "internal_error",
                                   "Something went wrong on our side. Please try again later.")
    response.headers["X-Request-ID"] = request_id.get()
    log.info("%s %s -> %d (%.2fs)", request.method, request.url.path,
             response.status_code, time.perf_counter() - start)
    request_id.reset(token)
    return response


@app.exception_handler(ApiError)
async def on_api_error(_, err: ApiError):
    log.warning("%d %s", err.status, err.code)
    return _error_response(err.status, err.code, err.message, err.retry_after)


@app.exception_handler(RequestValidationError)
async def on_validation_error(_, exc):
    # FastAPI's default answer echoes the input back; name the field only
    problems = "; ".join(f"{e['loc'][-1]}: {e['msg']}" for e in exc.errors())
    log.warning("422 invalid_request")
    return _error_response(422, "invalid_request", f"Please check your request: {problems}.")


@app.exception_handler(HTTPException)
async def on_http_error(_, exc):
    return _error_response(exc.status_code, "http_error", str(exc.detail))


# ----------------------------------------------------------------- input checks
def _file_limit():
    return f"The limit is {settings.max_file_bytes / 1024 / 1024:g} MB per file."


async def _read_upload(file: UploadFile):
    name = Path(file.filename or "resume").name[:100]
    if Path(name).suffix.lower() not in {".pdf", ".txt", ".md"}:
        raise ApiError(415, "unsupported_file_type",
                       f"'{name}' is not supported. Please upload a .pdf, .txt or .md file.")
    data = await file.read(settings.max_file_bytes + 1)
    if len(data) > settings.max_file_bytes:
        raise ApiError(413, "file_too_large", f"'{name}' is too large. {_file_limit()}")
    # The name can lie, so look at the content too
    is_pdf = name.lower().endswith(".pdf")
    if data and (is_pdf and b"%PDF-" not in data[:1024] or not is_pdf and b"\0" in data):
        raise ApiError(415, "unsupported_file_type",
                       f"The content of '{name}' does not match its file type.")
    try:
        return await asyncio.to_thread(read_resume_bytes, name, data)
    except ResumeReadError as err:
        raise ApiError(422, "unreadable_resume",
                       f"The resume could not be read: {err}.") from None


async def _check_tokens(client, text, limit, what):
    n = await asyncio.to_thread(client.count_tokens, text)
    if n > limit:
        raise ApiError(413, f"{what.replace(' ', '_')}_too_long",
                       f"The {what} has {n} tokens; the limit is {limit}. Please shorten it.")
    return n


async def _check_job(client, job_description):
    job = job_description.strip()
    if len(job) < 20:
        raise ApiError(422, "job_description_too_short",
                       "Please give a job description of at least 20 characters.")
    await _check_tokens(client, job, settings.max_job_tokens, "job description")
    return job


def _check_ready():
    if not settings.ready:
        log.error("OPENAI_API_KEY is not set in .env")
        raise ApiError(503, "not_configured", "The AI service is not set up yet. "
                       "Please contact the administrator.")


async def _analyze_text(client, text, job, usage):
    n = await _check_tokens(client, text, settings.max_resume_tokens, "resume")
    log.info("resume accepted: %d tokens", n)
    try:
        result = await pipeline.analyze(client, settings, usage, text, job)
    finally:        # failed calls cost money too
        u = usage.as_dict()
        log.info("usage: calls=%d in=%d out=%d cost_usd=%s", u["llm_calls"],
                 u["input_tokens"], u["output_tokens"], u["estimated_cost_usd"])
    return {**result, "usage": u, "request_id": request_id.get()}


# ----------------------------------------------------------------- endpoints
@app.get("/", include_in_schema=False)
async def home():
    """The web page. It uses the same endpoints as /docs."""
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/health", response_model=HealthResponse)
async def health():
    """Is the service up and configured? Does not call the LLM."""
    body = {"status": "ok" if settings.ready else "not_configured",
            "provider": settings.provider, "model": settings.model}
    return JSONResponse(body, 200 if settings.ready else 503)


@app.post("/analyze", response_model=AnalyzeResponse, responses={
    200: {"content": {"application/json": {"example": EXAMPLE_RESULT}}}, **ERROR_DOCS})
async def analyze(
    request: Request,
    job_description: str = Form(description="The job description as text",
                                examples=[EXAMPLE_JOB]),
    resume_file: UploadFile = File(None, description="Resume as .pdf, .txt or .md"),
    resume_text: str = Form("", description="Or paste the resume here instead of a file",
                            examples=[EXAMPLE_RESUME]),
):
    """Send **either** `resume_file` **or** `resume_text`, plus `job_description`."""
    has_file = resume_file is not None and bool(resume_file.filename)
    if has_file == bool(resume_text.strip()):
        raise ApiError(422, "one_resume_required",
                       "Please send either resume_file or resume_text"
                       + (", not both." if has_file else "."))
    client = request.app.state.client
    job = await _check_job(client, job_description)
    if has_file:
        text = await _read_upload(resume_file)
    else:
        try:
            text = clean_resume_text(resume_text)
        except ResumeReadError as err:
            raise ApiError(422, "unreadable_resume",
                           f"The resume could not be read: {err}.") from None
    _check_ready()
    return await _analyze_text(client, text, job, pipeline.Usage(settings))


@app.post("/analyze-batch", response_model=BatchResponse, response_model_exclude_unset=True,
          responses={k: ERROR_DOCS[k] for k in (413, 422, 503)})
async def analyze_batch(
    request: Request,
    job_description: str = Form(examples=[EXAMPLE_JOB]),
    resume_files: list[UploadFile] = File(description="Several resumes"),
):
    """Several resumes against one job. One bad file does not stop the others:
    each result has its own `status_code`. Results keep the upload order."""
    if len(resume_files) > settings.batch_max_files:
        raise ApiError(413, "too_many_files", f"Please send at most "
                       f"{settings.batch_max_files} resumes at a time.")
    client = request.app.state.client
    job = await _check_job(client, job_description)
    _check_ready()
    slots = asyncio.Semaphore(settings.batch_concurrency)
    usages = []

    async def one(file):
        name = Path(file.filename or "resume").name[:100]
        usage = pipeline.Usage(settings)
        usages.append(usage)
        async with slots:
            try:
                text = await _read_upload(file)
                return {"filename": name, "status_code": 200,
                        "result": await _analyze_text(client, text, job, usage)}
            except ApiError as err:
                log.warning("batch item: %d %s", err.status, err.code)
                status, code, message = err.status, err.code, err.message
            except Exception as exc:
                log.error("batch item: unhandled %s", type(exc).__name__)
                status, code, message = 500, "internal_error", "Something went wrong on our side."
        return {"filename": name, "status_code": status,
                "error": {"code": code, "message": message}}

    results = await asyncio.gather(*(one(f) for f in resume_files))
    total = pipeline.Usage(settings)
    for u in usages:
        total.calls += u.calls
        total.tokens_in += u.tokens_in
        total.tokens_out += u.tokens_out
    ok = sum(r["status_code"] == 200 for r in results)
    return {"succeeded": ok, "failed": len(results) - ok, "results": results,
            "usage": total.as_dict(), "request_id": request_id.get()}
