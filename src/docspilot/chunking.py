import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from docspilot.loaders import Document

logger = logging.getLogger(__name__)  # "docspilot.chunking"

CHUNK_SIZE = 1000  # characters per chunk
CHUNK_OVERLAP = 150  # characters shared by neighbouring chunks of one long section
SECTION_SEPARATOR = " > "  # joins the heading path, e.g. "Install > Docker"
CHUNK_ID_LENGTH = 16  # hex characters kept from the sha256 digest
FENCE = "```"  # a line starting with this opens or closes a code block

# "# Title" ... "###### Title": up to 3 leading spaces, 1-6 hashes, then text.
# An optional closing run of hashes ("## Title ##") is dropped; "C#" keeps its "#".
# group(1) = the hashes (len = heading level), group(2) = the heading text.
HEADING_PATTERN = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")


@dataclass(frozen=True)
class Chunk:
    chunk_id: str  # first CHUNK_ID_LENGTH hex chars of sha256(source::page::section::text)
    content_hash: str  # full sha256 hex of the text
    source_path: str  # Document.source (POSIX path relative to the corpus folder)
    title: str  # first "# " heading of a Markdown file, else the file name without extension
    section: str  # heading path such as "Install > Docker"; "" before the first heading / PDF
    page: int | None  # 1-based page for PDFs, None for Markdown
    text: str


@dataclass(frozen=True)
class Section:
    path: str  # heading path joined with SECTION_SEPARATOR ("" if no heading yet)
    text: str  # the text under that heading, without the heading line itself


# --- Config ---
def _validate(size: int, overlap: int) -> None:
    if not 0 <= overlap < size:
        raise ValueError(f"need 0 <= overlap < size, got size={size}, overlap={overlap}")


# --- IDs ---
def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _chunk_id(source_path: str, page: int | None, section: str, text: str) -> str:
    return _sha256(f"{source_path}::{page}::{section}::{text}")[:CHUNK_ID_LENGTH]


# --- Markdown: split into sections by heading ---
def _join_path(path: list[tuple[int, str]]) -> str:
    """[(1, "Install"), (2, "Docker")] -> "Install > Docker"."""
    return SECTION_SEPARATOR.join(name for _, name in path)


def _parse_markdown(text: str) -> tuple[str | None, list[Section]]:
    """Return (first "# " heading or None, the non-empty sections in document order)."""
    title = None
    path: list[tuple[int, str]] = []
    lines: list[str] = []
    sections: list[Section] = []
    in_fence = False
    for line in text.split("\n"):
        if line.lstrip().startswith(FENCE):
            in_fence = not in_fence
        match = None if in_fence else HEADING_PATTERN.match(line)
        if match is None:
            lines.append(line)
            continue
        sections.append(Section(_join_path(path), "\n".join(lines)))
        lines = []
        level, heading = len(match.group(1)), match.group(2)
        path = [(lvl, name) for lvl, name in path if lvl < level] + [(level, heading)]

        if level == 1 and title is None:
            title = heading

    sections.append(Section(_join_path(path), "\n".join(lines)))
    return title, [section for section in sections if section.text.strip()]


# --- Long sections: windows that prefer to cut at whitespace ---
def _find_cut(text: str, start: int, size: int, overlap: int) -> int:
    """Where this window ends: the last whitespace inside the window, past the overlap zone.

    Falls back to a hard cut at `size` when one word fills the whole window.
    Only called when start + size < len(text), so every index below is valid.
    """
    hard_end = start + size
    for index in range(hard_end, start + overlap, -1):  # look backwards from the far end
        if text[index].isspace():
            return index
    return hard_end


def _next_start(text: str, end: int, overlap: int) -> int:
    """Where the next window starts: about `overlap` characters back, moved to a word start.

    If the overlap zone has no word boundary (one huge word), keep the exact overlap instead.
    """
    pos = end - overlap
    if text[pos - 1].isspace():  # already at the start of a word
        return pos
    for index in range(pos, end):
        if text[index].isspace():  # first word boundary inside the overlap zone
            while index < end and text[index].isspace():
                index += 1
            return index
    return pos


def _split_windows(text: str, size: int, overlap: int) -> list[str]:
    """Cut text into pieces of at most `size` characters; neighbours share ~`overlap` characters.

    Prefer cutting at whitespace so words aren't split. Short text -> 1 piece. Empty -> [].
    """
    text = text.strip()
    pieces: list[str] = []
    start = 0
    while start < len(text):
        if start + size >= len(text):  # the rest fits in one window: this is the last piece
            end = len(text)
        else:
            end = _find_cut(text, start, size, overlap)
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= len(text):
            break
        start = _next_start(text, end, overlap)
    return pieces


# --- Documents -> Chunks ---
def _title_and_sections(doc: Document) -> tuple[str, list[Section]]:
    file_title = PurePosixPath(doc.source).stem
    if doc.page is not None:  # a PDF page: no "#" headings, the whole page is one section
        return file_title, [Section("", doc.text)]
    heading_title, sections = _parse_markdown(doc.text)
    return heading_title or file_title, sections


def _make_chunk(doc: Document, title: str, section: str, text: str) -> Chunk:
    return Chunk(
        chunk_id=_chunk_id(doc.source, doc.page, section, text),
        content_hash=_sha256(text),
        source_path=doc.source,
        title=title,
        section=section,
        page=doc.page,
        text=text,
    )


def _chunks_for_document(doc: Document, size: int, overlap: int) -> list[Chunk]:
    title, sections = _title_and_sections(doc)
    return [
        _make_chunk(doc, title, section.path, piece)
        for section in sections
        for piece in _split_windows(section.text, size, overlap)
    ]


def chunk_documents(
    docs: list[Document], size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP
) -> list[Chunk]:
    _validate(size, overlap)  # fail early, even if docs is empty
    chunks: list[Chunk] = []
    seen: set[str] = set()
    for doc in docs:
        for chunk in _chunks_for_document(doc, size, overlap):
            if chunk.chunk_id in seen:  # same text in the same section of the same file
                logger.debug("duplicate chunk skipped: %s (%s)", chunk.chunk_id, chunk.source_path)
                continue
            seen.add(chunk.chunk_id)
            chunks.append(chunk)
    return chunks
