"""Pydantic models: ResumeData (extraction), MatchResult (job matching),
and the success / failure objects returned by the retry loop."""
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

Years = Annotated[float, Field(ge=0, le=50, strict=True)]  # strict: "5" (a string) is rejected


class Education(BaseModel):
    degree: str = Field(min_length=1)
    institution: str | None = None
    year: int | None = Field(default=None, ge=1950, le=2030)


class ResumeData(BaseModel):
    """Same fields as schema/resume_schema.json. Extra keys are ignored."""
    model_config = ConfigDict(extra="ignore")

    candidate_name: str | None
    skills: list[str] = Field(min_length=1)
    years_of_experience: Years | None
    education: list[Education]
    strengths: list[str] = Field(max_length=3)
    gaps: list[str] = Field(max_length=3)

    @field_validator("candidate_name")
    @classmethod
    def blank_name_is_null(cls, v):
        return v.strip() or None if isinstance(v, str) else v

    @field_validator("skills")
    @classmethod
    def clean_skills(cls, v):
        seen, out = set(), []
        for s in v:
            s = s.strip()
            if s and s.lower() not in seen:
                seen.add(s.lower())
                out.append(s)
        if not out:
            raise ValueError("skills list must not be empty")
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
    output: str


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
def short_errors(exc: ValidationError):
    """Pydantic errors as short lines such as
    'years_of_experience must be <= 50'."""
    lines = []
    for e in exc.errors():
        loc = ".".join(str(p) for p in e["loc"]) or "(root)"
        ctx, t = e.get("ctx", {}), e["type"]
        if t == "less_than_equal":
            lines.append(f"{loc} must be <= {ctx['le']:g} (got {e['input']!r})")
        elif t == "greater_than_equal":
            lines.append(f"{loc} must be >= {ctx['ge']:g} (got {e['input']!r})")
        elif t == "too_short" and loc in ("skills",):
            lines.append("skills list must not be empty")
        elif t == "too_long":
            lines.append(f"{loc} must have at most {ctx['max_length']} items")
        elif t == "missing":
            lines.append(f"{loc} is missing")
        elif t == "json_invalid":
            lines.append(f"output is not valid JSON ({ctx.get('error', '')})")
        elif t == "value_error":
            msg = str(ctx.get("error", e["msg"]))
            lines.append(msg if msg.startswith(loc) else f"{loc}: {msg}")
        else:
            lines.append(f"{loc}: {e['msg']} (got {e['input']!r})")
    return lines
