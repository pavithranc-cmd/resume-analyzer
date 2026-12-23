import pymupdf
import pytest

from conftest import ROOT
from resume_reader import ResumeReadError, clean_text, read_resume_bytes

RESUMES = sorted((ROOT / "data/resumes").glob("resume_*"))


@pytest.mark.parametrize("path", RESUMES, ids=lambda p: p.name)
def test_all_sample_resumes_are_readable(path):
    assert len(read_resume_bytes(path.name, path.read_bytes())) > 300


def test_repeated_headers_page_numbers_and_hyphens_are_cleaned():
    pages = ["My CV\nweb develop-\nment\n\u2022 Python\n1", "My CV\n\u2022 SQL\nPage 2 of 2"]
    assert clean_text(pages) == "web development\n- Python\n\n- SQL"


def test_windows_encoded_text():
    assert "José" in read_resume_bytes("cv.txt", ("José Example, developer. " * 5).encode("cp1252"))


def test_password_protected_pdf():
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "secret")
    data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="test", owner_pw="test")
    with pytest.raises(ResumeReadError, match="password"):
        read_resume_bytes("locked.pdf", data)


@pytest.mark.parametrize("name, content, reason", [
    ("a.txt", b"", "0 bytes"), ("a.txt", b"too short", "too little text"),
    ("a.docx", b"x", "unsupported"), ("a.pdf", b"%PDF-1.7 broken", "cannot open PDF")])
def test_unreadable_files(name, content, reason):
    with pytest.raises(ResumeReadError, match=reason):
        read_resume_bytes(name, content)
