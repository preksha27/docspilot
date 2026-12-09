import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

logger = logging.getLogger(__name__)  # "docspilot.loaders"


@dataclass(frozen=True)
class Document:
    text: str
    source: str  # path relative to the corpus folder, POSIX form, e.g. "guides/README.md"
    page: int | None  # 1-based page number for PDFs, None for Markdown


def clean_text(text: str) -> str:
    """Normalize newlines, collapse spaces/tabs and blank lines, strip. Keeps newlines."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")  # 1. one newline style first
    text = re.sub(r"[ \t]+", " ", text)  # 2. runs of spaces/tabs -> one space
    text = re.sub(r"\n{3,}", "\n\n", text)  # 3. 3+ newlines -> one blank line
    return text.strip()


def load_markdown(path: Path, source: str) -> list[Document]:
    """Read a .md file as UTF-8 -> 1 Document (page=None); [] + warning if empty."""
    raw = path.read_text(encoding="utf-8")
    text = clean_text(raw)
    if not text:
        logger.warning("empty file, skipping: %s", source)
        return []
    return [Document(text=text, source=source, page=None)]


def load_pdf(path: Path, source: str) -> list[Document]:
    """1 Document per page (1-based); skip pages with no text, with a warning."""
    docs: list[Document] = []
    reader = PdfReader(path)
    for page_number, page in enumerate(reader.pages, start=1):
        raw = page.extract_text()
        text = clean_text(raw)
        if not text:
            logger.warning("empty page %d in %s", page_number, source)
            continue
        docs.append(Document(text=text, source=source, page=page_number))
    return docs


# Which loader handles which file extension. Adding ".txt" later = one new line here.
LOADERS: dict[str, Callable[[Path, str], list[Document]]] = {
    ".md": load_markdown,
    ".pdf": load_pdf,
}


def _source_name(path: Path, base_dir: Path | None) -> str:
    """Stable id for a file: relative to the corpus folder, or the path as given."""
    if base_dir is None:
        return path.as_posix()
    return path.relative_to(base_dir).as_posix()


def load_file(path: Path, base_dir: Path | None = None) -> list[Document]:
    suffix = path.suffix.lower()
    loader = LOADERS.get(suffix)
    if loader is None:
        raise ValueError(f"unsupported file type: {suffix!r} ({path.name})")
    return loader(path, _source_name(path, base_dir))
