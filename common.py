"""Shared helpers: paths, prompt loading, message building, JSON schema check."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RESUMES = ROOT / "data" / "resumes"
PROMPTS = ROOT / "prompts"
SCHEMA = json.loads((ROOT / "schema" / "resume_schema.json").read_text(encoding="utf-8"))

# The 8 real resumes (the other files in data/resumes are bad-input tests)
RESUME_FILES = ["resume_01.pdf", "resume_02.pdf", "resume_03.txt", "resume_04.pdf",
                "resume_05.txt", "resume_06.pdf", "resume_07.txt", "resume_08.pdf"]


def load_prompt(name):
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8").strip()


def extraction_messages(prompt_name, resume_text):
    return [
        {"role": "system", "content": load_prompt(prompt_name)},
        {"role": "user", "content": f"<resume>\n{resume_text}\n</resume>"},
    ]


def schema_errors(obj, schema=SCHEMA):
    """List of JSON-schema problems (empty list = valid)."""
    from jsonschema import Draft202012Validator
    v = Draft202012Validator(schema)
    return [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}"
            for e in sorted(v.iter_errors(obj), key=lambda e: list(e.absolute_path))]


def parse_json(text):
    try:
        return json.loads(text), None
    except json.JSONDecodeError as exc:
        return None, f"invalid JSON: {exc.msg}"
