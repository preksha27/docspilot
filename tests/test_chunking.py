import hashlib
import logging
from dataclasses import FrozenInstanceError

import pytest

from docspilot.chunking import CHUNK_OVERLAP, CHUNK_SIZE, Chunk, chunk_documents
from docspilot.loaders import Document


def md(text: str, source: str = "guide.md") -> Document:
    return Document(text=text, source=source, page=None)


def chunks_of(text: str, source: str = "guide.md", **kwargs) -> list[Chunk]:
    return chunk_documents([md(text, source)], **kwargs)


def shared_length(first: str, second: str) -> int:
    """Longest prefix of `second` that is also a suffix of `first`."""
    limit = min(len(first), len(second))
    return max((k for k in range(1, limit + 1) if first.endswith(second[:k])), default=0)


# --- Chunk ---
def test_chunk_is_read_only():
    chunk = chunks_of("hello")[0]
    with pytest.raises(FrozenInstanceError):
        chunk.text = "changed"


# --- empty input ---
@pytest.mark.parametrize(
    "docs",
    [
        [],
        [md("")],
        [md("  \n\n ")],
        [Document(text="", source="report.pdf", page=1)],
    ],
)
def test_empty_input_gives_no_chunks(docs):
    assert chunk_documents(docs) == []


# --- no headings ---
def test_markdown_without_headings_has_empty_section_and_filename_title():
    chunks = chunks_of("Just some text.\n\nMore text.", source="notes/setup.md")
    assert len(chunks) == 1
    assert chunks[0].section == ""
    assert chunks[0].title == "setup"
    assert chunks[0].text == "Just some text.\n\nMore text."


# --- heading paths ---
@pytest.mark.parametrize(
    "text, expected_sections",
    [
        (
            "# Install\nintro\n## Docker\nd\n### Compose\nc\n## Pip\np",
            ["Install", "Install > Docker", "Install > Docker > Compose", "Install > Pip"],
        ),
        ("# A\na\n## B\nb\n# C\nc", ["A", "A > B", "C"]),
        ("# A\na\n### C\nc", ["A", "A > C"]),  # a skipped level adds no empty segment
        ("## X\nx\n## Y\ny", ["X", "Y"]),  # no "#" heading at all
        ("# A\na\n## B\nb\n## C\nc", ["A", "A > B", "A > C"]),  # back to a level clears deeper
    ],
)
def test_nested_headings_give_section_paths(text, expected_sections):
    assert [chunk.section for chunk in chunks_of(text)] == expected_sections


def test_text_before_first_heading_has_empty_section():
    chunks = chunks_of("intro\n# Title\nbody")
    assert [(c.section, c.text) for c in chunks] == [("", "intro"), ("Title", "body")]


def test_closing_hashes_are_dropped_but_c_sharp_keeps_its_hash():
    chunks = chunks_of("## Setup ##\na\n## C#\nb")
    assert [c.section for c in chunks] == ["Setup", "C#"]


def test_heading_without_text_produces_no_chunk():
    chunks = chunks_of("# Empty\n## Full\ntext")
    assert [c.section for c in chunks] == ["Empty > Full"]


# --- code fences ---
def test_hash_line_inside_code_fence_is_not_a_heading():
    text = "# Real\nbefore\n```bash\n# just a comment\necho hi\n```\nafter"
    chunks = chunks_of(text)
    assert [c.section for c in chunks] == ["Real"]
    assert "# just a comment" in chunks[0].text


def test_heading_after_closed_fence_is_a_heading_again():
    chunks = chunks_of("# A\n```\n# no\n```\n## B\nb")
    assert [c.section for c in chunks] == ["A", "A > B"]


# --- title ---
@pytest.mark.parametrize(
    "text, expected_title",
    [
        ("intro\n# My Title\ntext\n# Second\nmore", "My Title"),
        ("## Only a sub-heading\ntext", "guide"),
        ("no headings at all", "guide"),
    ],
)
def test_title_is_first_h1_or_filename_stem(text, expected_title):
    assert {c.title for c in chunks_of(text, source="docs/guide.md")} == {expected_title}


# --- long sections ---
def test_long_paragraph_is_split_into_chunks_within_size_limit():
    text = " ".join(f"word{i}" for i in range(2000))
    chunks = chunks_of(text)
    assert len(chunks) > 1
    assert all(len(chunk.text) <= CHUNK_SIZE for chunk in chunks)


def test_consecutive_chunks_overlap_at_word_boundaries():
    size, overlap = 100, 20
    text = " ".join(f"w{i}" for i in range(300))
    chunks = chunks_of(text, size=size, overlap=overlap)
    assert len(chunks) > 2
    for first, second in zip(chunks, chunks[1:], strict=False):
        assert 0 < shared_length(first.text, second.text) <= overlap
    # No word is split: every chunk is made of whole words from the original text.
    original_words = set(text.split())
    assert all(set(chunk.text.split()) <= original_words for chunk in chunks)


def test_overlap_zero_is_valid():
    text = " ".join(f"w{i}" for i in range(300))
    chunks = chunks_of(text, size=100, overlap=0)
    assert len(chunks) > 1
    assert all(len(chunk.text) <= 100 for chunk in chunks)


def test_single_word_longer_than_window_is_hard_cut_with_exact_overlap():
    text = "".join(f"{i:04d}" for i in range(625))  # 2500 characters, no whitespace, no repeats
    chunks = chunks_of(text, size=1000, overlap=150)
    assert len(chunks) == 3
    assert all(len(chunk.text) <= 1000 for chunk in chunks)
    assert chunks[0].text[-150:] == chunks[1].text[:150]


def test_repeated_window_text_is_kept_once():
    # "word " * 2000 splits into identical windows; identical text in the same section has the
    # same chunk_id, so the duplicates collapse. Real text rarely repeats a whole window.
    chunks = chunks_of("word " * 2000)
    assert len({chunk.chunk_id for chunk in chunks}) == len(chunks)
    assert len(chunks) < 3


def test_duplicate_is_logged_at_debug(caplog):
    caplog.set_level(logging.DEBUG, logger="docspilot.chunking")
    text = "# A\nsame\n# A\nsame"  # identical text under the identical heading path "A"
    assert len(chunks_of(text)) == 1
    assert "duplicate chunk skipped" in caplog.text


# --- config validation ---
@pytest.mark.parametrize(
    "size, overlap",
    [(100, 100), (100, 150), (100, -1), (0, 0)],
)
def test_bad_size_or_overlap_raises(size, overlap):
    with pytest.raises(ValueError):
        chunk_documents([md("text")], size=size, overlap=overlap)


def test_defaults_come_from_constants():
    assert (CHUNK_SIZE, CHUNK_OVERLAP) == (1000, 150)


# --- unusual characters ---
@pytest.mark.parametrize(
    "text",
    [
        "Launch 🚀 done ✅",
        "ಕನ್ನಡ ಭಾಷೆ ಮತ್ತು ದಸ್ತಾವೇಜು",
        "“curly” and 'straight' quotes — plus an em dash",
    ],
)
def test_unusual_characters_are_preserved(text):
    chunks = chunks_of(text)
    assert [c.text for c in chunks] == [text]
    assert len(chunks[0].chunk_id) == 16


# --- ids and hashes ---
def test_ids_follow_the_documented_formula():
    chunk = chunk_documents([Document(text="hello", source="a.md", page=None)])[0]
    expected_id = hashlib.sha256(b"a.md::None::::hello").hexdigest()[:16]
    assert chunk.chunk_id == expected_id
    assert chunk.content_hash == hashlib.sha256(b"hello").hexdigest()


def test_same_input_gives_identical_chunks_and_ids():
    text = "# A\nalpha\n## B\nbeta\n" + " ".join(f"w{i}" for i in range(500))
    first = chunks_of(text)
    second = chunks_of(text)
    assert first == second
    assert [c.chunk_id for c in first] == [c.chunk_id for c in second]


def test_changing_one_word_changes_only_that_chunk():
    before = chunks_of("# A\nthe quick fox\n# B\nstays the same")
    after = chunks_of("# A\nthe slow fox\n# B\nstays the same")
    assert before[0].content_hash != after[0].content_hash
    assert before[0].chunk_id != after[0].chunk_id
    assert before[1].content_hash == after[1].content_hash
    assert before[1].chunk_id == after[1].chunk_id


def test_same_section_text_in_different_files_gets_different_ids():
    docs = [md("# Setup\nrun it", "a/README.md"), md("# Setup\nrun it", "b/README.md")]
    first, second = chunk_documents(docs)
    assert first.content_hash == second.content_hash
    assert first.chunk_id != second.chunk_id
    assert (first.source_path, second.source_path) == ("a/README.md", "b/README.md")


# --- PDF pages ---
def test_pdf_pages_keep_their_page_number():
    docs = [
        Document(text="first page text", source="docs/report.pdf", page=1),
        Document(text="third page text", source="docs/report.pdf", page=3),
    ]
    chunks = chunk_documents(docs)
    assert [(c.page, c.section, c.title) for c in chunks] == [
        (1, "", "report"),
        (3, "", "report"),
    ]


def test_pdf_page_text_is_not_parsed_for_headings():
    doc = Document(text="# not a heading on a PDF page", source="r.pdf", page=2)
    chunks = chunk_documents([doc])
    assert [(c.section, c.text) for c in chunks] == [("", "# not a heading on a PDF page")]


def test_same_text_on_different_pages_gets_different_ids():
    docs = [Document(text="same", source="r.pdf", page=page) for page in (1, 2)]
    first, second = chunk_documents(docs)
    assert first.chunk_id != second.chunk_id
