"""Local chat LLM (Qwen2.5-0.5B-Instruct on CPU), same model as Days 1-3.

ask_json_mode(messages) is a local stand-in for an API's
response_format={"type": "json_object"}: at every step only tokens that keep
the text a valid JSON prefix are allowed, picked greedily (= temperature 0),
and generation stops when the object is complete. It guarantees JSON syntax,
not the schema; Pydantic checks the schema.
Every call returns token usage so it can be logged.

Speed on this 4 GB / 2-core laptop (measured with a 640-token prompt):
  float32   13.5 s prompt + 422 ms/token, 1.9 GB  -> did not fit next to the
            other apps; weights were swapped to disk, ~1.6 s per token
  int8      14.6 s + 236 ms/token, 0.7 GB, but the model broke: it looped
            ("Backend", "Developer", ...) and invented skills, even with the
            output layer kept in float32
  bfloat16  53 s + 145-300 ms/token, 1.0 GB, the checkpoint's own precision
            -> used (set LLM_DTYPE=float32 to switch)
Two speed-ups that compute the same thing (up to bfloat16 rounding):
  - the prompt pass only computes the output layer for the last position
  - prompt caching: the KV cache of a shared prefix (the system prompt, and
    for matching the system prompt + job description) is computed once and
    reused, like prompt caching on hosted APIs
"""
import copy
import os
import time

os.environ.setdefault("HF_HUB_OFFLINE", "1")  # model is already in the HF cache

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

from json_prefix import json_prefix_state

MODEL_ID = "Qwen/Qwen2.5-0.5B-Instruct"
DTYPE = os.environ.get("LLM_DTYPE", "bfloat16")

torch.set_num_threads(os.cpu_count() or 4)
tok = AutoTokenizer.from_pretrained(MODEL_ID)
model = AutoModelForCausalLM.from_pretrained(MODEL_ID, dtype=getattr(torch, DTYPE))
model.eval()
SPECIAL_IDS = set(tok.all_special_ids)
_piece_cache = {}
_prefix_cache = {}  # tuple(prefix token ids) -> KV cache after that prefix


def _ids(messages, generation_prompt):
    return tok.apply_chat_template(messages, add_generation_prompt=generation_prompt,
                                   return_tensors="pt", return_dict=True)["input_ids"]


def _piece(tid):
    if tid not in _piece_cache:
        _piece_cache[tid] = tok.decode([tid])
    return _piece_cache[tid]


def _prefill(input_ids, cache_prefix_messages):
    """Run the prompt. Reuse the KV cache of the first `cache_prefix_messages`
    messages when it is already known. Returns (last logits, cache, n cached)."""
    past, start = None, 0
    if cache_prefix_messages:
        prefix = _ids(cache_prefix_messages, generation_prompt=False)
        n = prefix.shape[1]
        if n < input_ids.shape[1] and torch.equal(input_ids[0, :n], prefix[0]):
            key = tuple(prefix[0].tolist())
            if key not in _prefix_cache:
                with torch.no_grad():
                    out = model(input_ids=prefix, use_cache=True, logits_to_keep=1)
                if len(_prefix_cache) >= 4:    # keep the 4 latest prefixes
                    _prefix_cache.pop(next(iter(_prefix_cache)))
                _prefix_cache[key] = out.past_key_values
            past, start = copy.deepcopy(_prefix_cache[key]), n
    with torch.no_grad():
        out = model(input_ids=input_ids[:, start:], past_key_values=past,
                    use_cache=True, logits_to_keep=1)
    return out.logits[0, -1], out.past_key_values, start


def _repeats(out_ids, tid, n):
    """True if appending tid would repeat an n-token sequence already in out_ids
    (the same idea as no_repeat_ngram_size in Hugging Face generate)."""
    if n <= 0 or len(out_ids) < n - 1:
        return False
    tail = out_ids[len(out_ids) - (n - 1):] + [tid]
    return any(out_ids[i:i + n] == tail for i in range(len(out_ids) - n + 1))


def ask_json_mode(messages, max_new_tokens=600, candidates=3000, cache_prefix=1,
                  no_repeat_ngram=0, should_stop=None):
    """Greedy (temperature 0) generation restricted to valid JSON.
    cache_prefix: how many leading messages form the reusable prefix.
    no_repeat_ngram: if > 0, never repeat a token sequence of that length
    (stops the 'AWS Certified Developer', 'AWS Certified Developer', ... loops).
    should_stop: called before every token; True ends the call early (timeout)."""
    input_ids = _ids(messages, generation_prompt=True)
    start = time.perf_counter()
    logits, past, n_cached = _prefill(input_ids, messages[:cache_prefix])
    text, n_out, finished, out_ids, blocked = "", 0, False, [], 0
    with torch.no_grad():
        for _ in range(max_new_tokens):
            if should_stop is not None and should_stop():
                break
            order = torch.argsort(logits, descending=True)[:candidates].tolist()
            chosen = None
            for tid in order:
                if tid in SPECIAL_IDS:
                    continue  # may not stop before the object is complete
                piece = _piece(tid)
                if not piece or "\ufffd" in piece:
                    continue
                if json_prefix_state(text + piece) == "invalid":
                    continue
                if _repeats(out_ids, tid, no_repeat_ngram):
                    blocked += 1
                    continue
                chosen = tid
                break
            if chosen is None:
                break
            text += _piece(chosen)
            out_ids.append(chosen)
            n_out += 1
            if json_prefix_state(text) == "complete":
                finished = True
                break
            out = model(input_ids=torch.tensor([[chosen]]), past_key_values=past,
                        use_cache=True)
            logits, past = out.logits[0, -1], out.past_key_values
    return {
        "answer": text.strip(),
        "complete": finished,          # False = hit max_new_tokens mid-object
        "tokens_in": int(input_ids.shape[1]),
        "tokens_cached": int(n_cached),
        "tokens_out": n_out,
        "repeats_blocked": blocked,
        "seconds": round(time.perf_counter() - start, 2),
    }
