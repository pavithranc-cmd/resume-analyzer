"""Local chat LLM (Qwen2.5-0.5B-Instruct on CPU), same model as Days 1-3.

ask_json_mode(messages) is a local stand-in for an API's
response_format={"type": "json_object"}: at every step only tokens that keep
the text a valid JSON prefix are allowed, picked greedily (= temperature 0),
and generation stops when the object is complete. It guarantees JSON syntax,
not the schema; Pydantic checks the schema.
Every call returns token usage so it can be logged.
"""
import os
import time

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # model is already in the HF cache

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from json_prefix import json_prefix_state

MODEL_ID = "Qwen/Qwen2.5-0.5B-Instruct"

# Precision. On this 4 GB laptop float32 (2 GB) did not fit in free RAM, the
# weights were swapped to disk and a token took about 1.6 s. Measured with a
# 640-token prompt: float32 13.5 s prompt + 422 ms/token (1.9 GB),
# bfloat16 70 s + 300 ms/token (1.0 GB, slow bf16 maths on this CPU),
# int8 dynamic quantisation 14.6 s + 236 ms/token (0.7 GB) -> default.
# Set LLM_DTYPE=float32 or bfloat16 to use the others.
DTYPE = os.environ.get("LLM_DTYPE", "int8")

torch.set_num_threads(os.cpu_count() or 4)
tok = AutoTokenizer.from_pretrained(MODEL_ID)
model = AutoModelForCausalLM.from_pretrained(
    MODEL_ID, dtype=torch.bfloat16 if DTYPE == "bfloat16" else torch.float32)
model.eval()
if DTYPE == "int8":  # weights of every Linear layer stored as int8
    model = torch.ao.quantization.quantize_dynamic(model, {torch.nn.Linear},
                                                    dtype=torch.qint8)
SPECIAL_IDS = set(tok.all_special_ids)
_piece_cache = {}


def _encode(messages):
    return tok.apply_chat_template(
        messages, add_generation_prompt=True, return_tensors="pt", return_dict=True
    )


def _piece(tid):
    if tid not in _piece_cache:
        _piece_cache[tid] = tok.decode([tid])
    return _piece_cache[tid]


def ask_json_mode(messages, max_new_tokens=600, candidates=3000):
    """Greedy (temperature 0) generation restricted to valid JSON."""
    ids = _encode(messages)
    input_ids, past, text, n_out = ids["input_ids"], None, "", 0
    start = time.perf_counter()
    finished = False
    with torch.no_grad():
        for _ in range(max_new_tokens):
            out = model(input_ids=input_ids, past_key_values=past, use_cache=True)
            past = out.past_key_values
            order = torch.argsort(out.logits[0, -1], descending=True)[:candidates].tolist()
            chosen = None
            for tid in order:
                if tid in SPECIAL_IDS:
                    continue  # may not stop before the object is complete
                piece = _piece(tid)
                if not piece or "\ufffd" in piece:
                    continue
                if json_prefix_state(text + piece) != "invalid":
                    chosen = tid
                    break
            if chosen is None:
                break
            text += _piece(chosen)
            n_out += 1
            if json_prefix_state(text) == "complete":
                finished = True
                break
            input_ids = torch.tensor([[chosen]])
    return {
        "answer": text.strip(),
        "complete": finished,          # False = hit max_new_tokens mid-object
        "tokens_in": int(ids["input_ids"].shape[1]),
        "tokens_out": n_out,
        "seconds": round(time.perf_counter() - start, 2),
    }
