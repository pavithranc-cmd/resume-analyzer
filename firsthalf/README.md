# Week 4 – Day 4 (first half): AI Resume Analyzer, Part 1: parsing, extraction schema, prompting

**Branch:** `feature/resume-analyzer` (git repo in `week 4(LLM)/day 4`, every prompt version is its own commit)
**Model:** `Qwen/Qwen2.5-0.5B-Instruct`, run locally with Hugging Face `transformers` on CPU (same model as Days 1–3), in **bfloat16**.
**Tokens** are counted with Qwen's own tokenizer. **Times** are wall-clock seconds on this laptop.
**All resumes are dummy data**: invented people, companies, emails (`@example.com`) and phone numbers.

### Why bfloat16 and not float32 like Days 1–3
The first float32 run took **1.6 s per token**: this 4 GB laptop had 133 MB of free RAM, so the 2 GB of weights were swapped to disk. I measured three options on a 640-token prompt:

| Precision | Prompt pass | Per output token | Memory | Output quality |
|---|---|---|---|---|
| float32 | 13.5 s | 422 ms | 1.9 GB (swaps) | fine |
| int8 (dynamic quantisation) | 14.6 s | 236 ms | 0.7 GB | **broken**: looped `"Backend", "Developer", …` 300 times, invented "Machine Learning" (also with the output layer left in float32) |
| **bfloat16** (the checkpoint's own precision) | 53 s | 145–300 ms | 1.0 GB | same output as float32 on the resume I compared |

Two speed-ups that compute the same thing, up to bfloat16 rounding (`llm.py`): the prompt pass only computes the output layer for the last position, and the KV cache of the system prompt is computed once and reused for every resume (prompt caching, like hosted APIs do).

| File | What it does |
|---|---|
| `../make_samples.py` | Writes the 8 dummy resumes (5 PDF, 3 text) and 3 bad inputs into `../data/resumes/` |
| `../resume_reader.py` | `read_resume(path)`: PyMuPDF for PDF, plain reading for text, cleaning, clear errors; `count_tokens()` |
| `../schema/resume_schema.json` | The extraction JSON schema |
| `../prompts/extract_v1.md`, `v2.md`, `v3.md` | The three prompt versions (v3 = final) |
| `../llm.py` | Loads the model; `ask_json_mode()` = local JSON mode (greedy = temperature 0, only valid-JSON tokens allowed), returns token usage |
| `../data/gold.json` | My hand-written answers for the 3 checked resumes |
| `task1_read_resumes.py` | Task 1: reads every file, prints characters and tokens, saves the cleaned text to `results/clean/` |
| `task2_extract.py` | Task 2: runs a prompt version on all 8 resumes, checks each output against the JSON schema |
| `check_against_gold.py` | Counts errors on the 3 checked resumes (automatic rules + my hand review in `manual_review_*.json`) |
| `bonus_evidence.py` | Bonus: an evidence quote for every skill, checked by code |
| `*_output.txt`, `results/*.json` | Captured console output; every raw model answer with its token counts |

Run from this folder:

```
$env:PYTHONIOENCODING="utf-8"
..\..\..\venv\Scripts\python.exe ..\make_samples.py
..\..\..\venv\Scripts\python.exe task1_read_resumes.py
..\..\..\venv\Scripts\python.exe task2_extract.py extract_v3
..\..\..\venv\Scripts\python.exe check_against_gold.py extract_v3
..\..\..\venv\Scripts\python.exe bonus_evidence.py
```

---

## Task 1 – Resume Input Handling

### The sample set (11 files)

| File | Type | Person (dummy) | What it tests |
|---|---|---|---|
| resume_01.pdf | PDF, 2 pages | Priya Raman, Python backend dev, 6 yrs | running header + "Page 1 of 2" on each page |
| resume_02.pdf | PDF | Arjun Nair, data analyst, 3 yrs | title line "Arjun Nair - Resume" |
| resume_03.txt | text | Sarah Okafor, fresh MSc graduate | internship only |
| resume_04.pdf | PDF, 2 pages | Daniel Kim, lead Java engineer, 11 yrs | header with an em dash |
| resume_05.txt | text | Lakshmi Krishnan, analyst, 7 yrs | a dated **career break** (caregiving) |
| resume_06.pdf | PDF, 2 pages | Vikram Sethi, data engineer | **messy**: odd spacing, tabs, mixed bullets, typos (`Pyhton`), a word split over a line break, "Total Exp - 2017 to date" |
| resume_07.txt | text | no name, only "Candidate ID: C-4471" | missing name, no education |
| resume_08.pdf | PDF | Tomás Ferreira, graphic designer | accented name, non-tech skills |
| scanned.pdf | PDF | (picture of a resume page) | image only, no text layer |
| blank.pdf | PDF | – | one empty page |
| empty.txt | text | – | whitespace only |

### Output (`task1_output.txt`)

```
blank.pdf: Error - no text found (blank PDF)
empty.txt: Error - file is empty (no text)
resume_01.pdf: 1201 characters, 313 tokens   (raw 1314 chars before cleaning)
resume_02.pdf: 827 characters, 218 tokens   (raw 893 chars before cleaning)
resume_03.txt: 684 characters, 189 tokens   (raw 685 chars before cleaning)
resume_04.pdf: 873 characters, 220 tokens   (raw 989 chars before cleaning)
resume_05.txt: 1002 characters, 261 tokens   (raw 1003 chars before cleaning)
resume_06.pdf: 607 characters, 179 tokens   (raw 768 chars before cleaning)
resume_07.txt: 622 characters, 165 tokens   (raw 623 chars before cleaning)
resume_08.pdf: 694 characters, 172 tokens   (raw 802 chars before cleaning)
scanned.pdf: Error - no text found (scanned file)

8 readable, 3 rejected; average 215 tokens per readable resume
```

### What `read_resume()` does
1. **Validate the file**: missing, 0 bytes, unsupported type, corrupt or password-protected PDF → `ResumeReadError` with a short reason.
2. **Extract**: PDF → `page.get_text("text", sort=True)` page by page (PyMuPDF). Text → UTF-8, falling back to cp1252.
3. **Clean**:
   - Unicode NFKC: ligatures and odd spaces.
   - Re-join words split across lines (`develop-\nment` → `development`).
   - Collapse runs of spaces and tabs.
   - Drop non-printable characters.
   - Drop **running headers and footers**: lines found on at least 60% of the pages. For a 1-page PDF, a first line containing "resume / CV / portfolio".
   - Drop **page numbers** (`Page 1 of 2`, `- 2 -`, `3/4`).
   - Make all bullets `- `.
   - At most one blank line in a row.
4. **Check what is left**: under 50 characters → for a PDF, "scanned file" if the PDF holds images, else "blank PDF"; for text, "file is empty".

Cleaning removed 66–161 characters per PDF (headers, footers, extra spaces). Text files lose only the trailing newline. Every resume is far under the model's 32k context; the largest prompt is about 950 tokens including the system prompt.

**Two bugs I hit and fixed:**
- The header "PRIYA RAMAN  |  Curriculum Vitae" survived at first. I collapsed spaces *before* comparing lines with the header list, but built the list from the raw lines, so they never matched. Both sides now go through the same `_key()`.
- The `▪` bullet in the messy PDF comes out of PyMuPDF as `?`, because the PDF font has no such glyph. I left it as realistic mess; the bullet rule turns it into `- `.

---

## Task 2 – Extraction Prompt and Schema

### The schema (`../schema/resume_schema.json`)

```json
{
  "candidate_name": "string | null",
  "skills": ["string", "... at least 1, unique"],
  "years_of_experience": "number 0-50 | null",
  "education": [{"degree": "string", "institution": "string | null", "year": "integer 1950-2030 | null"}],
  "strengths": ["string", "... at most 3"],
  "gaps": ["string", "... at most 3"]
}
```

All 6 keys are required. A missing value is `null` or `[]`, never left out. `additionalProperties: false`. `years_of_experience` is a duration, not a calendar year. Education holds **degrees only**: the 1950–2030 year range and the 0–50 years cap catch mixed-up numbers.

### The prompt: three versions (all committed)

Every version has **Role / Task / Output format / Constraints**, including "Never invent facts. If a value is not in the resume, use null". Runs use JSON mode at temperature 0 (greedy). The resume goes in the user message between `<resume>` tags.

| Version | What changed and why | Schema-valid (of 8) | Errors on 3 checked resumes | Tokens in / out (8 resumes) |
|---|---|---|---|---|
| v1 | first version | 1/8 | **14** | 4357 / 1545 |
| v2 | after v1: "each skill only once"; strengths must be results not skill names; no "None"; certificates are not education; one worked example | 5/8 | **26** | 6485 / 1646 |
| v3 (final) | after v2: "2017 to date = 2026 − 2017 = 9 years"; an ID is not a name; certificates left out of every field; example shows `"gaps": []` | 5/8 | **18** | 6821 / 1135 |

(Tokens in include the system prompt each time; from v2 on, the example makes it longer.)

The final prompt is [`../prompts/extract_v3.md`](../prompts/extract_v3.md).

### Manual check of 3 resumes – error count

I checked resume_01 (clean 2-page PDF), resume_05 (career break) and resume_06 (messy PDF) against answers I wrote by hand (`../data/gold.json`). Counting rules:

| Field | 1 error for each … |
|---|---|
| name | wrong or missing name |
| years | value outside the accepted range (01: 5.5–6.5, 05: 6.5–7.5, 06: 8–10) |
| skills | missed skill · skill not in the resume · item that glues 2 skills together · item that is a year or a degree · (once) repeated skills |
| education | missed degree · wrong institution or year · entry that is not a degree |
| strengths, gaps (by hand) | field of the wrong kind (bare skill names, "None", skills listed as gaps, more than 3 items) · invented fact |

An invalid JSON answer counts as **every field missed**, because nothing in it can be used.

| Errors by field | v1 | v2 | v3 |
|---|---|---|---|
| name | 1 | 2 | 1 |
| years | 1 | 2 | 1 |
| skills | 7 | 18 | 13 |
| education | 0 | 1 | 0 |
| strengths / gaps | 5 | 3 | 3 |
| **total** | **14** | **26** | **18** |
| by resume (01 / 05 / 06) | 3 / 2 / 9 | 18 / 1 / 7 | 10 / 1 / 7 |

Details for each resume are in `check_v1_output.txt`, `check_v2_output.txt` and `check_v3_output.txt`.

**Final prompt v3 errors, by resume:**
- **resume_01 (10 errors)**
  - 3 skills missed: Docker, GitHub Actions, Git.
  - "B.Tech in Computer Science and Engineering", "2020" and "2023" listed as skills.
  - "AWS Certified Developer" given as a skill instead of AWS.
  - "Redis" listed twice.
  - 5 strengths (the limit is 3).
  - Invented gap: "No degree listed", although she has a B.Tech.
- **resume_05 (1 error)**: name copied as "Lakshmi Krishna" (source: "LAKSHMI KRISHNAN"). The model drops the last letter in all 3 versions. Years (7), all 9 skills and both degrees are correct. The career break is found.
- **resume_06 (7 errors)**
  - `years_of_experience: 2017`. The model copied the year from "Total Exp - 2017 to date", even with v3's worked example of that exact case.
  - AWS Glue, Great Expectations and ETL missed.
  - "AWS-Redshift" glues two skills together; it and "Spark" each appear twice.
  - Bare skills mixed into strengths.

### What I learned from the versions
- **A fix in one place broke another.** v2's rule "certificates are not education" stopped the certificate going into education, but the model then wrote it into *skills* and repeated "AWS Certified Developer - Associate" until the 700-token limit. That one loop cost 18 errors and made v2 the worst version by count. v3's "leave certificates out of every field" ended the loop, but now the degree and two years landed in skills.
- **The count alone is misleading.** v1 has the lowest count, but its strengths are a copy of the skill list in 7 of 8 resumes (1 error each under my rules), and only 1 of 8 outputs passes the schema. v3's strengths are real results ("Reduced nightly load time from 6 hrs to 1.5 hrs"). Part 2 sends strengths to the job matcher, so I use **v3** there.
- **Rules a 0.5B model ignored**:
  - "never a calendar year" plus a worked example (resume_06, all 3 versions).
  - "an ID is not a name": resume_07 still gives `"C-4471"`.
  - "at most 3 strengths": 5 in resume_01 and resume_06, 4 in resume_04.
  - "degrees only": resume_07 got its job "Frontend Developer, PixelCraft" as a degree in v2 and v3.
  - Each of these needs a check in code. Part 2 adds Pydantic validation and retry.
- **JSON mode is not schema mode.** 23 of the 24 extraction outputs were valid JSON (the exception, v2 resume_01, hit the token limit), yet only 1–5 of 8 per version matched the schema.
- **Not counted but seen in the other 5 resumes (v3):** Sarah's MSc is missing and her years are 1 instead of ~0.3 (the internship); Sarah's gaps are `["HealthBridge", "HealthBridge", "HealthBridge"]`.

### Submission summary
- **Schema:** above and in `../schema/resume_schema.json`.
- **Prompt:** `../prompts/extract_v3.md`; history in v1 and v2, one commit each.
- **Error count on 3 resumes with the final prompt v3: 18 errors** (resume_01: 10, resume_05: 1, resume_06: 7). v1: 14, v2: 26.

---

## Bonus – an evidence quote for every skill

Prompt [`../prompts/extract_evidence_v1.md`](../prompts/extract_evidence_v1.md) asks for `{"candidate_name", "skills": [{"skill", "evidence"}]}`, where evidence is the resume line copied word for word. To keep the output short, this bonus schema has only these two keys. The quote is **checked by code** (`bonus_evidence.py`), not trusted:
- **verbatim**: the quote appears in the resume (spacing ignored);
- **names it**: the skill's name appears inside the quote.

| Resume | Skills | Quote copied word for word | Quote names the skill | Fully supported |
|---|---|---|---|---|
| resume_01 | 2 | 2 | 0 | 0 |
| resume_02 | 10 | 9 | 5 | 4 |
| resume_03 | 9 | 9 | 0 | 0 |
| resume_04 | 10 | 10 | 6 | 6 |
| resume_05 | 9 | 9 | 0 | 0 |
| resume_06 | 7 | 7 | 0 | 0 |
| resume_07 | – | invalid JSON (ran to the 900-token limit) | – | – |
| resume_08 | 4 | 4 | 0 | 0 |
| **all** | **51** | **50 (98%)** | **11** | **10 (20%)** |

**The model copies real lines but mostly the wrong ones.** Every skill of resume_06 is "proved" with the contact line `data engineer || Pune || vikram.s@example.com`. resume_05's SQL is "proved" with `MBA (Marketing) - Symbiosis Institute, Pune, 2016`. A verbatim check alone would pass 98% of these quotes. Only the second check (does the quote name the skill?) shows that 80% prove nothing. The one non-verbatim quote, "Basic Tableau skills" for resume_02, is the model's own rewording of "Tableau (basic)". Evidence fields help only when code verifies them. With a model this small they mainly show that the extraction cannot be trusted without review.
