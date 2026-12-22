"""Shared pieces of job matching (used by secondhalf/task2_match.py and
secondhalf/task2_order_check.py)."""
import json

from common import load_prompt

# What the matcher sees. Name and gaps are left out on purpose: blind
# screening, and gaps can carry the reason for a career break.
PROFILE_FIELDS = ["skills", "years_of_experience", "education", "strengths"]


def profile_of(data):
    return {k: data[k] for k in PROFILE_FIELDS}


def match_messages(profile, job_text, prompt="match_v2"):
    # The job description sits in the system message: it is the same for all
    # candidates, so its KV cache is computed once per job (prompt caching).
    return [
        {"role": "system", "content": load_prompt(prompt) +
            f"\n\n<job_description>\n{job_text.strip()}\n</job_description>"},
        {"role": "user", "content":
            f"<candidate_profile>\n{json.dumps(profile, ensure_ascii=False)}\n"
            f"</candidate_profile>"},
    ]
