"""Pydantic models: ResumeData (extraction), MatchResult (job matching),
and the success / failure objects returned by the retry loop."""
import re
from typing import Annotated, Any, Literal

from pydantic import (BaseModel, ConfigDict, Field, ValidationError, ValidationInfo,
                      field_validator)


def _grounded(value, resume_text):
    """Every word of value (ignoring text in brackets) occurs in the resume.
    Lenient on purpose: 'AWS S3' passes for 'AWS (ECS, S3, Lambda)'."""
    words = re.findall(r"[a-z0-9+#]+", re.sub(r"\(.*?\)", "", value.lower()))
    text = resume_text.lower()
    return bool(words) and all(w in text for w in words)

Years = Annotated[float, Field(ge=0, le=50, strict=True)]  # strict: "5" (a string) is rejected


class Education(BaseModel):
    degree: str = Field(min_length=1)
    institution: str | None = None
    year: int | None = Field(default=None, ge=1950, le=2030)


class ResumeData(BaseModel):
    """Same fields as schema/resume_schema.json. Extra keys are ignored.

    Pass context={"resume_text": text} to model_validate_json to also check
    grounding: the name and every skill must appear in the resume."""
    model_config = ConfigDict(extra="ignore")

    candidate_name: str | None
    skills: list[str] = Field(min_length=1)
    years_of_experience: Years | None
    education: list[Education]
    strengths: list[str] = Field(max_length=3)
    gaps: list[str] = Field(max_length=3)

    @field_validator("candidate_name")
    @classmethod
    def name_in_resume(cls, v, info: ValidationInfo):
        v = (v.strip() or None) if isinstance(v, str) else v
        text = (info.context or {}).get("resume_text")
        if v and text is not None and not _grounded(v, text):
            raise ValueError(f"candidate_name {v!r} does not appear in the resume")
        return v

    @field_validator("skills")
    @classmethod
    def clean_skills(cls, v, info: ValidationInfo):
        seen, out = set(), []
        for s in v:
            s = s.strip()
            if s and s.lower() not in seen:   # repeated skills are dropped
                seen.add(s.lower())
                out.append(s)
        if not out:
            raise ValueError("skills list must not be empty")
        text = (info.context or {}).get("resume_text")
        if text is not None:
            missing = [s for s in out if not _grounded(s, text)]
            if missing:
                raise ValueError(f"skills not found in the resume: {missing}")
        return out


class MatchResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    score: int = Field(ge=0, le=100, strict=True)
    matched_skills: list[str]
    missing_skills: list[str]
    reasoning: str = Field(min_length=20)


# ----------------------------------------------------------------- results
class Attempt(BaseModel):
    attempt: int
    ok: bool
    errors: list[str]
    tokens_in: int
    tokens_out: int
    seconds: float
    output: str                 # the JSON that was validated
    mode: str = "full"          # "full" answer or "repair" of failed fields only
    raw: str | None = None      # for a repair: the model's own reply before merging


class Success(BaseModel):
    ok: Literal[True] = True
    source: str
    data: Any
    attempts: list[Attempt]

    @property
    def tokens(self):
        return sum(a.tokens_in + a.tokens_out for a in self.attempts)


class Failure(BaseModel):
    """Returned instead of raising, so a batch run can carry on."""
    ok: Literal[False] = False
    source: str
    stage: Literal["input", "validation"]
    reason: str
    attempts: list[Attempt] = []
    last_output: str | None = None

    @property
    def tokens(self):
        return sum(a.tokens_in + a.tokens_out for a in self.attempts)


# ----------------------------------------------------------------- errors
def short_errors(exc: ValidationError, hints=False):
    """Pydantic errors as short lines such as
    'years_of_experience must be <= 50'. hints=True adds what to do about it."""
    lines = []
    for e in exc.errors():
        loc = ".".join(str(p) for p in e["loc"]) or "(root)"
        ctx, t = e.get("ctx", {}), e["type"]
        if t == "less_than_equal":
            msg = f"{loc} must be <= {ctx['le']:g} (got {e['input']!r})"
            if hints and loc == "years_of_experience" and isinstance(e["input"], (int, float)) \
                    and 1950 <= e["input"] <= 2030:
                msg += (f". {e['input']:g} is a calendar year, not a number of years: "
                        "give how many years the person has worked")
            lines.append(msg)
        elif t == "greater_than_equal":
            lines.append(f"{loc} must be >= {ctx['ge']:g} (got {e['input']!r})")
        elif t == "too_short" and loc in ("skills",):
            lines.append("skills list must not be empty")
        elif t == "too_long":
            msg = f"{loc} must have at most {ctx['max_length']} items"
            if hints:
                msg += (f" (got {ctx.get('actual_length', len(e['input']))}): keep only the "
                        f"{ctx['max_length']} most important ones and delete the others")
            lines.append(msg)
        elif t == "missing":
            lines.append(f"{loc} is missing")
        elif t == "json_invalid":
            lines.append(f"output is not valid JSON ({ctx.get('error', '')})")
        elif t == "value_error":
            msg = str(ctx.get("error", e["msg"]))
            msg = msg if msg.startswith(loc) else f"{loc}: {msg}"
            if hints and ("not found in the resume" in msg or "does not appear" in msg):
                msg += ": use only what is written in the resume"
            lines.append(msg)
        else:
            lines.append(f"{loc}: {e['msg']} (got {e['input']!r})")
    return lines
