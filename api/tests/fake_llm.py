"""A pretend OpenAI-compatible server, so LLM failures can be caused on demand
without a real key or real cost. Its answers are canned: it shows that the API
handles them, not how good a model is.

POST /mode {"mode": "ok" | "slow" | "rate_limit" | "rate_limit_once" |
            "bad_json" | "bad_json_once" | "bad_key" | "server_error"}
GET /stats -> calls since the last /mode, and the most calls open at once
"""
import asyncio
import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI()
S = {"mode": "ok", "calls": 0, "open": 0, "peak": 0}


@app.post("/mode")
async def set_mode(request: Request):
    S.update(mode=(await request.json())["mode"], calls=0, open=0, peak=0)
    return S


@app.get("/stats")
async def stats():
    return S


def _answer(body):
    system, user = body["messages"][0]["content"], body["messages"][-1]["content"]
    if "<job_description>" in system:
        return {"matched_skills": ["Python", "SQL databases"], "missing_skills": ["Git"],
                "reasoning": "Canned answer from the fake LLM used in tests.", "score": 78}
    name = next(ln for ln in user.splitlines()[1:] if ln.strip())
    return {"candidate_name": name, "skills": ["Python"], "years_of_experience": 5,
            "education": [], "strengths": [], "gaps": []}


@app.post("/v1/chat/completions")
async def chat(request: Request):
    body = await request.json()
    S["calls"] += 1
    S["open"] += 1
    S["peak"] = max(S["peak"], S["open"])
    try:
        mode, first = S["mode"], S["calls"] == 1
        if mode == "slow":
            await asyncio.sleep(5)
        if mode == "rate_limit" or mode == "rate_limit_once" and first:
            return JSONResponse({"error": {"message": "Rate limit"}}, 429, {"Retry-After": "1"})
        if mode == "bad_key":       # real providers echo part of the key like this
            return JSONResponse({"error": {"message": "Incorrect API key provided: "
                                 + request.headers["authorization"]}}, 401)
        if mode == "server_error":
            return JSONResponse({"error": {"message": "internal"}}, 500)
        await asyncio.sleep(0.2)
        text = json.dumps(_answer(body))
        if mode == "bad_json" or mode == "bad_json_once" and first:
            text = 'Sure! Here is the result: {"candidate_name": '
        return {"choices": [{"message": {"content": text}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 800, "completion_tokens": 100}}
    finally:
        S["open"] -= 1
