"""Call the LLM, validate with Pydantic, retry with the error message.

call_with_retry() works for any Pydantic model (ResumeData, MatchResult).
Every attempt is logged (console + a JSON-lines file) with its token usage.
"""
import json
import logging
from pathlib import Path

from pydantic import ValidationError

import llm
from models import Attempt, Failure, Success, short_errors

MAX_ATTEMPTS = 3

FEEDBACK = """Your JSON did not pass validation:
{errors}
Return the whole JSON object again with these problems fixed. Keep every
other value the same. Do not invent facts to make it pass: if the resume
really does not contain something, say so with null or an empty list."""


def get_logger(log_dir, name="resume_analyzer"):
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S")
        for h in (logging.StreamHandler(), logging.FileHandler(log_dir / "attempts.log",
                                                               encoding="utf-8")):
            h.setFormatter(fmt)
            logger.addHandler(h)
    logger.jsonl = log_dir / "attempts.jsonl"
    return logger


def call_with_retry(messages, model_cls, source, logger, max_new_tokens=700,
                    max_attempts=MAX_ATTEMPTS, task="extract"):
    messages = list(messages)
    attempts = []
    for n in range(1, max_attempts + 1):
        res = llm.ask_json_mode(messages, max_new_tokens=max_new_tokens)
        try:
            data = model_cls.model_validate_json(res["answer"])
            errors = []
        except ValidationError as exc:
            data, errors = None, short_errors(exc)
            if not res["complete"]:
                errors.insert(0, f"output stopped at the {max_new_tokens}-token limit")
        att = Attempt(attempt=n, ok=not errors, errors=errors, tokens_in=res["tokens_in"],
                      tokens_out=res["tokens_out"], seconds=res["seconds"],
                      output=res["answer"])
        attempts.append(att)
        status = "success" if att.ok else f"validation error ({'; '.join(errors)})"
        logger.info(f"[{task}] {source} Attempt {n}: {status} | tokens in "
                    f"{att.tokens_in} out {att.tokens_out} | {att.seconds}s")
        with open(logger.jsonl, "a", encoding="utf-8") as f:
            f.write(json.dumps({"task": task, "source": source,
                                **att.model_dump()}, ensure_ascii=False) + "\n")
        if att.ok:
            return Success(source=source, data=data, attempts=attempts)
        # retry with feedback: show the model its own answer and what was wrong
        messages += [
            {"role": "assistant", "content": res["answer"]},
            {"role": "user", "content": FEEDBACK.format(
                errors="\n".join(f"- {e}" for e in errors))},
        ]
    logger.info(f"[{task}] {source} FAILED after {max_attempts} attempts")
    return Failure(source=source, stage="validation",
                   reason=f"output failed validation {max_attempts} times: "
                          f"{'; '.join(attempts[-1].errors)}",
                   attempts=attempts, last_output=attempts[-1].output)
