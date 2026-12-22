"""Call the LLM, validate with Pydantic, retry with the error message.

call_with_retry() works for any Pydantic model (ResumeData, MatchResult).
Every attempt is logged (console + a JSON-lines file) with its token usage.

Three ways to send the errors back (feedback=), tried in this order:
  "chat"    the usual pattern: append the model's bad answer as an assistant
            turn, then a user turn with the errors. With greedy decoding the
            0.5B model copied its own previous answer token for token.
  "restate" start again from the original prompt and add the errors, with a
            hint on how to fix each one, to the user message. The bad answer
            is not shown. The model still rewrote the same wrong values.
  "repair"  (default) keep the fields that passed and ask only for the
            fields that failed: the model gets the resume, the rejected values
            and the errors, returns those keys, the result is merged and the
            whole object is validated again. If the bad answer was not even
            JSON, the attempt falls back to "restate".
"""
import json
import logging
import sys
from pathlib import Path

from pydantic import ValidationError

import llm
from common import load_prompt
from models import Attempt, Failure, Success, short_errors

MAX_ATTEMPTS = 3

FEEDBACK_CHAT = """Your JSON did not pass validation:
{errors}
Return the whole JSON object again with these problems fixed. Keep every
other value the same. Do not invent facts to make it pass: if the resume
really does not contain something, say so with null or an empty list."""

FEEDBACK_RESTATE = """

IMPORTANT: an earlier answer to this was rejected by the validator because:
{errors}
Write a new answer that avoids these problems. Do not invent facts to make it
pass: if something is really not there, use null or an empty list."""

REPAIR_USER = """{source_text}

Rejected values:
{values}

Validator errors:
{errors}

Return a JSON object with only these keys: {keys}."""


def get_logger(log_dir, name="resume_analyzer"):
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(name)
    if not logger.handlers:
        logger.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S")
        for h in (logging.StreamHandler(sys.stdout),
                  logging.FileHandler(log_dir / "attempts.log", encoding="utf-8")):
            h.setFormatter(fmt)
            logger.addHandler(h)
    logger.jsonl = log_dir / "attempts.jsonl"
    return logger


def _bullets(lines):
    return "\n".join(f"- {e}" for e in lines)


def _chat_messages(previous, answer, errors):
    return previous + [
        {"role": "assistant", "content": answer},
        {"role": "user", "content": FEEDBACK_CHAT.format(errors=_bullets(errors))},
    ]


def _restate_messages(original, errors):
    msgs = [dict(m) for m in original]
    msgs[-1]["content"] += FEEDBACK_RESTATE.format(errors=_bullets(errors))
    return msgs


def _repair_messages(original, prev_obj, fields, errors):
    values = json.dumps({f: prev_obj.get(f) for f in fields}, ensure_ascii=False)
    return [
        {"role": "system", "content": load_prompt("repair_v1")},
        {"role": "user", "content": REPAIR_USER.format(
            source_text=original[-1]["content"], values=values,
            errors=_bullets(errors), keys=", ".join(fields))},
    ]


def _as_dict(text):
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def call_with_retry(messages, model_cls, source, logger, max_new_tokens=700,
                    max_attempts=MAX_ATTEMPTS, task="extract", feedback="repair",
                    context=None, no_repeat_ngram=0):
    """context is passed to model_validate_json (e.g. the resume text for the
    grounding check in ResumeData). no_repeat_ngram > 0 turns on the
    repetition guard in llm.ask_json_mode."""
    original = list(messages)
    attempts = []
    prev_obj, bad_fields, sent_back = None, [], []
    for n in range(1, max_attempts + 1):
        mode, fields = "full", []
        if n > 1 and feedback == "repair" and prev_obj is not None and bad_fields:
            mode, fields = "repair", list(bad_fields)
            messages = _repair_messages(original, prev_obj, fields, sent_back)
        res = llm.ask_json_mode(messages, max_new_tokens=max_new_tokens,
                                no_repeat_ngram=no_repeat_ngram)
        candidate = res["answer"]
        if mode == "repair":
            fix = _as_dict(candidate) or {}
            merged = dict(prev_obj)
            merged.update({k: fix[k] for k in fields if k in fix})
            candidate = json.dumps(merged, ensure_ascii=False)
        try:
            data = model_cls.model_validate_json(candidate, context=context)
            errors = []
        except ValidationError as exc:
            data = None
            errors = short_errors(exc)
            sent_back = short_errors(exc, hints=(feedback != "chat"))
            bad_fields = sorted({str(e["loc"][0]) for e in exc.errors() if e["loc"]})
            if not res["complete"]:
                note = f"output stopped at the {max_new_tokens}-token limit (it repeated itself)"
                errors.insert(0, note)
                sent_back.insert(0, note)
            prev_obj = _as_dict(candidate)   # None if it was not even JSON
        att = Attempt(attempt=n, ok=not errors, errors=errors, tokens_in=res["tokens_in"],
                      tokens_out=res["tokens_out"], seconds=res["seconds"],
                      output=candidate, mode=mode,
                      raw=res["answer"] if mode == "repair" else None)
        attempts.append(att)
        status = "success" if att.ok else f"validation error ({'; '.join(errors)})"
        how = f" [repair of {', '.join(fields)}]" if mode == "repair" else ""
        logger.info(f"[{task}] {source} Attempt {n}{how}: {status} | tokens in "
                    f"{att.tokens_in} out {att.tokens_out} | {att.seconds}s")
        with open(logger.jsonl, "a", encoding="utf-8") as f:
            f.write(json.dumps({"task": task, "source": source, "feedback": feedback,
                                **att.model_dump()}, ensure_ascii=False) + "\n")
        if att.ok:
            return Success(source=source, data=data, attempts=attempts)
        if feedback == "chat":
            messages = _chat_messages(messages, res["answer"], sent_back)
        elif feedback == "restate" or prev_obj is None:
            messages = _restate_messages(original, sent_back)
    logger.info(f"[{task}] {source} FAILED after {max_attempts} attempts")
    return Failure(source=source, stage="validation",
                   reason=f"output failed validation {max_attempts} times: "
                          f"{'; '.join(attempts[-1].errors)}",
                   attempts=attempts, last_output=attempts[-1].output)
