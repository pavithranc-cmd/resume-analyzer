"""Day 4's pipeline as async code: extract -> validate/repair -> blind match."""
import json
import logging
from datetime import date

from pydantic import ValidationError

import errors
from config import ROOT
from llm_client import ask_with_retry
from models import MatchResult, ResumeData, short_errors

log = logging.getLogger("analyzer.pipeline")
MAX_ATTEMPTS = 3        # answers per step before giving up on invalid output
# What the matcher sees: no name and no gaps (blind screening, see Day 4)
PROFILE_FIELDS = {"skills", "years_of_experience", "education", "strengths"}


def _prompt(name):
    return (ROOT / "prompts" / f"{name}.md").read_text(encoding="utf-8").strip()


MATCH, REPAIR = _prompt("match_v2"), _prompt("repair_v1")


class Usage:
    """Adds up every LLM call of one resume, retries included."""

    def __init__(self, settings):
        self.s, self.calls, self.tokens_in, self.tokens_out = settings, 0, 0, 0

    def add(self, reply):
        self.calls += 1
        self.tokens_in += reply.tokens_in
        self.tokens_out += reply.tokens_out

    def as_dict(self):
        cost = None
        if self.s.price_in is not None and self.s.price_out is not None:
            cost = round((self.tokens_in * self.s.price_in
                          + self.tokens_out * self.s.price_out) / 1e6, 6)
        return {"model": self.s.model, "llm_calls": self.calls,
                "input_tokens": self.tokens_in, "output_tokens": self.tokens_out,
                "total_tokens": self.tokens_in + self.tokens_out,
                "estimated_cost_usd": cost}


def _repair_messages(source, previous, fields, problems):
    """Ask only for the fields that failed ('repair', Day 4's best design)."""
    values = json.dumps({f: previous.get(f) for f in fields}, ensure_ascii=False)
    return [{"role": "system", "content": REPAIR},
            {"role": "user", "content":
                f"{source}\n\nRejected values:\n{values}\n\n"
                "Validator errors:\n" + "\n".join(f"- {p}" for p in problems)
                + f"\n\nReturn a JSON object with only these keys: {', '.join(fields)}."}]


async def _ask_validated(client, settings, usage, step, messages, source, model_cls,
                         max_tokens, context=None):
    """Ask, validate with Pydantic, send the errors back; 502 after MAX_ATTEMPTS.
    source: the text a repair call needs to see again."""
    original, previous, fields = messages, None, []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        reply = await ask_with_retry(client, messages, max_tokens, settings.max_retries)
        usage.add(reply)
        text = reply.text
        if previous is not None:                    # merge the repaired fields
            fix = _as_dict(text) or {}
            text = json.dumps({**previous, **{f: fix[f] for f in fields if f in fix}})
        try:
            data = model_cls.model_validate_json(text, context=context)
            log.info("%s: attempt %d ok", step, attempt)
            return data
        except ValidationError as exc:
            problems = short_errors(exc, hints=True)
            fields = sorted({str(e["loc"][0]) for e in exc.errors() if e["loc"]})
            # Field names only: the messages quote resume text (personal data)
            log.warning("%s: attempt %d invalid (%s)", step, attempt,
                        ", ".join(fields) or "not valid JSON")
        previous = _as_dict(text)
        if previous is not None and fields:
            messages = _repair_messages(source, previous, fields, problems)
        else:                                       # not JSON: ask again from the start
            previous = None
            messages = original[:-1] + [{
                "role": "user", "content": original[-1]["content"]
                + "\n\nIMPORTANT: an earlier answer was not a valid JSON object. "
                  "Return one complete JSON object and nothing else."}]
    raise errors.llm_invalid_output(MAX_ATTEMPTS)


def _as_dict(text):
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def extract_prompt(name, today=None):
    """The prompt with today's date filled in. v4's worked example uses {year-4}."""
    today = today or date.today()
    return (_prompt(name).replace("{today}", f"{today:%B %Y}")
            .replace("{year-4}", str(today.year - 4)).replace("{year}", str(today.year)))


async def extract(client, settings, usage, resume_text):
    source = f"<resume>\n{resume_text}\n</resume>"
    return await _ask_validated(
        client, settings, usage, "extract",
        [{"role": "system", "content": extract_prompt(settings.extract_prompt)},
         {"role": "user", "content": source}],
        source, ResumeData, 700, context={"resume_text": resume_text})


async def score(client, settings, usage, resume, job_description):
    """The matcher gets a blind profile: no name, no gaps."""
    profile = json.dumps(resume.model_dump(include=PROFILE_FIELDS), ensure_ascii=False)
    job = f"<job_description>\n{job_description}\n</job_description>"
    candidate = f"<candidate_profile>\n{profile}\n</candidate_profile>"
    return await _ask_validated(
        client, settings, usage, "match",
        [{"role": "system", "content": f"{MATCH}\n\n{job}"},
         {"role": "user", "content": candidate}],
        f"{job}\n\n{candidate}", MatchResult, 400)


async def analyze(client, settings, usage, resume_text, job_description):
    resume = await extract(client, settings, usage, resume_text)
    match = await score(client, settings, usage, resume, job_description)
    return {"candidate_name": resume.candidate_name, "score": match.score,
            "matched_skills": match.matched_skills, "missing_skills": match.missing_skills,
            "reasoning": match.reasoning}
