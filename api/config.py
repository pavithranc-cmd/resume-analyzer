"""Settings, read once from .env (real environment variables win over .env)."""
import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field, SecretStr

ROOT = Path(__file__).resolve().parent


class Settings(BaseModel):
    provider: str = Field(pattern="^(local|openai)$")
    # SecretStr prints as '**********', so the key cannot slip into a log line
    # or an error message by accident.
    api_key: SecretStr
    extract_prompt: str = Field(pattern=r"^extract_v\d+$")
    base_url: str
    model: str
    reasoning_effort: str | None
    price_in: float | None = Field(ge=0)
    price_out: float | None = Field(ge=0)
    timeout_seconds: float = Field(gt=0)
    max_retries: int = Field(ge=0, le=5)
    max_file_bytes: int = Field(gt=0)
    max_resume_tokens: int = Field(gt=0)
    max_job_tokens: int = Field(gt=0)
    batch_max_files: int = Field(ge=1)
    batch_concurrency: int = Field(ge=1)

    @property
    def ready(self):
        return self.provider == "local" or bool(self.api_key.get_secret_value())


def load_settings():
    load_dotenv(ROOT / ".env")

    def env(name, default=None):
        return os.environ.get(name, "").strip() or default

    provider = env("LLM_PROVIDER", "local").lower()
    local = provider == "local"
    return Settings(
        provider=provider,
        api_key=env("OPENAI_API_KEY", ""),
        extract_prompt=env("EXTRACT_PROMPT", "extract_v3"),
        base_url=env("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        model="Qwen/Qwen2.5-0.5B-Instruct" if local else env("LLM_MODEL", "gpt-6-luna"),
        reasoning_effort=env("LLM_REASONING_EFFORT"),
        price_in=0 if local else env("PRICE_INPUT_PER_1M"),
        price_out=0 if local else env("PRICE_OUTPUT_PER_1M"),
        timeout_seconds=env("LLM_TIMEOUT_SECONDS", 600 if local else 20),
        max_retries=env("LLM_MAX_RETRIES", 2),
        max_file_bytes=int(float(env("MAX_FILE_MB", 2)) * 1024 * 1024),
        max_resume_tokens=env("MAX_RESUME_TOKENS", 3000),
        max_job_tokens=env("MAX_JOB_TOKENS", 2000),
        batch_max_files=env("BATCH_MAX_FILES", 10),
        # the local model handles one call at a time (4 GB RAM, 2 cores)
        batch_concurrency=1 if local else env("BATCH_CONCURRENCY", 3),
    )
