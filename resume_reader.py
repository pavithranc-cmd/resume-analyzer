"""read_resume(path): get clean text out of a PDF (PyMuPDF) or a text file.

Raises ResumeReadError with a short, readable reason when there is nothing
usable to read (empty file, scanned PDF, blank PDF, unsupported type ...).
"""
import os
import re
import unicodedata
from collections import Counter
from pathlib import Path

import pymupdf

MIN_CHARS = 50          # less than this after cleaning = "no usable text"
TEXT_SUFFIXES = {".txt", ".text", ".md"}

PAGE_NUMBER = re.compile(
    r"^\s*(?:-+\s*)?(?:page\s*)?\d{1,3}(?:\s*(?:of|/)\s*\d{1,3})?(?:\s*-+)?\s*$",
    re.IGNORECASE,
)
BULLET = re.compile(r"^[\u2022\u25aa\u25cf\u25e6\u2023\u2043\u2219*>?]\s+")


class ResumeReadError(Exception):
    """The file could not be turned into usable resume text."""


# ----------------------------------------------------------------- reading
def _read_pdf(path):
    try:
        doc = pymupdf.open(path)
    except Exception as exc:  # corrupt or not really a PDF
        raise ResumeReadError(f"cannot open PDF ({exc.__class__.__name__})") from exc
    if doc.needs_pass:
        raise ResumeReadError("PDF is password protected")
    if doc.page_count == 0:
        raise ResumeReadError("PDF has no pages")
    pages = [page.get_text("text", sort=True) for page in doc]
    has_images = any(page.get_images() for page in doc)
    return pages, has_images


def _read_text_file(path):
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


# ----------------------------------------------------------------- cleaning
def _key(line):
    """Compare lines ignoring case and spacing."""
    return " ".join(unicodedata.normalize("NFKC", line).split()).lower()


def _repeated_lines(pages):
    """Lines that appear on (almost) every page: running headers / footers."""
    if len(pages) < 2:
        return set()
    counts = Counter()
    for text in pages:
        counts.update({_key(ln) for ln in text.splitlines() if ln.strip()})
    return {ln for ln, n in counts.items() if n >= max(2, 0.6 * len(pages))}


def clean_text(pages, known_headers=()):
    """pages: list of page strings (a text file is one page)."""
    repeated = _repeated_lines(pages) | {_key(h) for h in known_headers}
    lines = []
    for text in pages:
        text = unicodedata.normalize("NFKC", text)            # ligatures, odd spaces
        text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)           # develop-\nment
        for line in text.splitlines():
            line = line.replace("\t", " ")
            line = re.sub(r"[^\S\n]+", " ", line).strip()      # extra spaces
            line = "".join(ch for ch in line if ch.isprintable())
            if not line:
                lines.append("")
                continue
            if _key(line) in repeated or PAGE_NUMBER.match(line):
                continue                                         # header/footer/page no.
            line = BULLET.sub("- ", line)                        # one bullet style
            lines.append(line)
        lines.append("")                                         # page break
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)                       # max one blank line
    return text.strip()


def _first_line_header(pages):
    """A single-page PDF has no repetition to spot, so treat a first line that
    looks like a running title (contains 'resume', 'cv' ...) as a header."""
    first = next((ln.strip() for ln in pages[0].splitlines() if ln.strip()), "")
    if re.search(r"\b(resume|r\u00e9sum\u00e9|cv|curriculum vitae|portfolio)\b",
                 first, re.IGNORECASE):
        return [first]
    return []


# ----------------------------------------------------------------- public API
def read_resume(path):
    """Return cleaned resume text, or raise ResumeReadError."""
    path = Path(path)
    if not path.exists():
        raise ResumeReadError("file not found")
    if os.path.getsize(path) == 0:
        raise ResumeReadError("file is empty (0 bytes)")

    suffix = path.suffix.lower()
    if suffix == ".pdf":
        pages, has_images = _read_pdf(path)
        text = clean_text(pages, known_headers=_first_line_header(pages))
        if len(text) < MIN_CHARS:
            if has_images:
                raise ResumeReadError("no text found (scanned file)")
            raise ResumeReadError("no text found (blank PDF)")
        return text
    if suffix in TEXT_SUFFIXES:
        text = clean_text([_read_text_file(path)])
        if len(text) < MIN_CHARS:
            raise ResumeReadError("file is empty (no text)" if not text
                                  else f"too little text ({len(text)} characters)")
        return text
    raise ResumeReadError(f"unsupported file type '{suffix}' (use .pdf or .txt)")


# ----------------------------------------------------------------- tokens
_tokenizer = None


def count_tokens(text):
    """Tokens as the model we use (Qwen2.5) sees them, without chat template."""
    global _tokenizer
    if _tokenizer is None:
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        from transformers import AutoTokenizer
        _tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen2.5-0.5B-Instruct")
    return len(_tokenizer(text, add_special_tokens=False)["input_ids"])
