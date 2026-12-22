"""Incremental check: is a string the valid start of one JSON object?"""
import re

_NUM_PREFIX = re.compile(r"-?(0|[1-9]\d*)?(\.\d*)?([eE][+-]?\d*)?")
_NUM_FULL = re.compile(r"-?(0|[1-9]\d*)(\.\d+)?([eE][+-]?\d+)?")
_MAX_WS = 12  # stop "JSON mode" from looping on whitespace forever


def json_prefix_state(s):
    """'invalid', 'partial' or 'complete' for s as the start of ONE JSON object."""
    stack, state, i, n = [], "start", 0, len(s)
    is_key, buf, lit, ws_run = False, "", "", 0
    while i < n:
        c = s[i]
        if state in ("string", "escape", "unicode"):
            if state == "string":
                if c == '"':
                    state = "colon" if is_key else "after"
                elif c == "\\":
                    state = "escape"
                elif ord(c) < 0x20:
                    return "invalid"
            elif state == "escape":
                if c == "u":
                    state, buf = "unicode", ""
                elif c in '"\\/bfnrt':
                    state = "string"
                else:
                    return "invalid"
            else:  # unicode
                if c not in "0123456789abcdefABCDEF":
                    return "invalid"
                buf += c
                if len(buf) == 4:
                    state = "string"
            i += 1
            continue
        if state == "number":
            if c in "0123456789.eE+-" and _NUM_PREFIX.fullmatch(buf + c):
                buf += c
                i += 1
                continue
            if not _NUM_FULL.fullmatch(buf):
                return "invalid"
            state = "after"  # re-read c below
        if state == "literal":
            if c != lit[len(buf)]:
                return "invalid"
            buf += c
            if buf == lit:
                state = "after"
            i += 1
            continue
        if c in " \t\r\n":
            ws_run += 1
            if ws_run > _MAX_WS:
                return "invalid"
            i += 1
            continue
        ws_run = 0
        if state == "start":
            if c != "{":
                return "invalid"
            stack.append("{")
            state = "key_or_end"
        elif state in ("value", "value_or_end"):
            if state == "value_or_end" and c == "]":
                stack.pop()
                state = "after"
            elif c == "{":
                stack.append("{")
                state = "key_or_end"
            elif c == "[":
                stack.append("[")
                state = "value_or_end"
            elif c == '"':
                state, is_key = "string", False
            elif c == "-" or c.isdigit():
                state, buf = "number", c
            elif c in "tfn":
                state, lit, buf = "literal", {"t": "true", "f": "false", "n": "null"}[c], c
            else:
                return "invalid"
        elif state in ("key_or_end", "key"):
            if state == "key_or_end" and c == "}":
                stack.pop()
                state = "after"
            elif c == '"':
                state, is_key = "string", True
            else:
                return "invalid"
        elif state == "colon":
            if c != ":":
                return "invalid"
            state = "value"
        elif state == "after":
            if not stack:
                return "invalid"  # text after the finished object
            top = stack[-1]
            if c == ",":
                state = "key" if top == "{" else "value"
            elif (c == "}" and top == "{") or (c == "]" and top == "["):
                stack.pop()
            else:
                return "invalid"
        i += 1
    if state == "number" and not stack:
        return "invalid"
    return "complete" if (state == "after" and not stack) else "partial"
