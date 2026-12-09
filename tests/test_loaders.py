import logging
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest
from pypdf import PdfWriter

from docspilot.loaders import Document, clean_text, load_file, load_markdown, load_pdf

FIXTURE_PDF = Path(__file__).parent / "fixtures" / "sample_3pages.pdf"


# --- Document ---
def test_document_is_read_only():
    doc = Document(text="hi", source="a.md", page=None)
    with pytest.raises(FrozenInstanceError):
        doc.text = "changed"


# --- clean_text ---
@pytest.mark.parametrize(
    "messy, expected",
    [
        ("a\r\nb", "a\nb"),  # Windows newline
        ("a   \t b", "a b"),  # run of spaces and a tab
        ("a\n\n\n\nb", "a\n\nb"),  # 4 newlines -> 2
        ("  hi  ", "hi"),  # whitespace at the edges
        ("a\nb", "a\nb"),  # a single newline must survive
    ],
)
def test_clean_text(messy, expected):
    assert clean_text(messy) == expected


# --- load_markdown ---
def test_load_markdown_returns_one_document(tmp_path):
    file = tmp_path / "a.md"
    file.write_text("# Hello", encoding="utf-8")
    docs = load_markdown(file, "a.md")
    assert len(docs) == 1
    assert docs[0].page is None  # Markdown has no pages
    assert docs[0].source == "a.md"


def test_empty_markdown_returns_nothing_and_warns(tmp_path, caplog):
    caplog.set_level(logging.WARNING, logger="docspilot.loaders")
    file = tmp_path / "empty.md"
    file.write_text("  \n\n ", encoding="utf-8")  # whitespace only
    assert load_markdown(file, "empty.md") == []
    assert "empty" in caplog.text


# --- load_pdf ---
def test_load_pdf_one_document_per_page():
    docs = load_pdf(FIXTURE_PDF, "sample.pdf")
    assert [d.page for d in docs] == [1, 2, 3]


def test_blank_pdf_page_is_skipped_and_warns(tmp_path, caplog):
    caplog.set_level(logging.WARNING, logger="docspilot.loaders")
    file = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)  # a page with no text
    writer.write(file)
    assert load_pdf(file, "blank.pdf") == []
    assert "empty page" in caplog.text


# --- load_file ---
def test_load_file_md_and_pdf_give_four_documents(tmp_path):
    md = tmp_path / "a.md"
    md.write_text("# Hello", encoding="utf-8")
    # No base_dir for the PDF: it lives outside tmp_path, so relative_to would fail
    docs = load_file(md, tmp_path) + load_file(FIXTURE_PDF)
    assert len(docs) == 4  # 1 from the .md + 3 PDF pages


def test_load_file_unsupported_extension_raises(tmp_path):
    file = tmp_path / "notes.txt"
    file.write_text("hi", encoding="utf-8")
    with pytest.raises(ValueError):
        load_file(file)


def test_same_filename_in_different_folders_gets_different_sources(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    for folder in ("a", "b"):
        (tmp_path / folder / "README.md").write_text("hi", encoding="utf-8")
    source_a = load_file(tmp_path / "a" / "README.md", tmp_path)[0].source
    source_b = load_file(tmp_path / "b" / "README.md", tmp_path)[0].source
    assert source_a == "a/README.md"
    assert source_b == "b/README.md"
