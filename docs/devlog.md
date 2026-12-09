# Devlog

A short record of what was done per ticket, newest first.

---

## DP-5 · Markdown and PDF loaders (2026-12-09)

**Branch:** `feat/DP-5-loaders` · **Commit:** `a127857` · **PR:** branch pushed; PR to be opened from
https://github.com/preksha27/docspilot/pull/new/feat/DP-5-loaders (`gh` is not installed locally)

### Goal
First ingest stage of the RAG pipeline: turn `.md` and `.pdf` files into a uniform `Document(text, source, page)` so chunking, embedding and citations don't care about file type.

### What was built
`src/docspilot/loaders.py`:
- `Document`: frozen dataclass (`text: str`, `source: str`, `page: int | None`).
- `clean_text(text)`: `\r\n`/`\r` → `\n`, runs of spaces/tabs → one space, 3+ newlines → 2, strip. Newlines are kept.
- `load_markdown(path, source)`: reads UTF-8 and returns 1 Document (`page=None`). Empty or whitespace-only files return `[]` with a warning.
- `load_pdf(path, source)`: uses `pypdf` and returns 1 Document per page (1-based). Pages with no text are skipped with a warning.
- `load_file(path, base_dir=None)`: picks the loader by lowercase extension from a `LOADERS` dict. An unsupported extension raises `ValueError`.
- `_source_name(path, base_dir)`: `path.relative_to(base_dir).as_posix()`, or `path.as_posix()` if there is no `base_dir`.

Other changes: `pypdf` added to `dependencies` in `pyproject.toml`; `tests/fixtures/sample_3pages.pdf` (generated, 1 KB, one line of text per page).

### Decisions
| Decision | Choice | Why |
|---|---|---|
| Empty or whitespace-only `.md` | return `[]` + warning | don't send blank content into embedding later; same treatment as skipped PDF pages |
| `source` format | POSIX path relative to the corpus folder (`base_dir`) | file name alone collides (two `README.md`s) and an absolute path differs per machine |
| Return type of every loader | `list[Document]` | one file can yield 0, 1 or many Documents; consistent interface for `load_file` |
| Loader signature | `load_x(path, source)`, and `load_file` computes `source` | one place owns the naming rule |
| Dispatch | dict of extension → function | adding a type is one line |
| Scanned PDFs (no text layer) | skipped with a warning, no OCR | out of scope for v1 (`docs/prd-questions.md`, row 3) |

### Tests (`tests/test_loaders.py`, 14 new)
- `Document` is read-only.
- `clean_text`: CRLF, space/tab runs, 4 newlines, edge whitespace, single newline kept (parametrized, 5 cases).
- `load_markdown`: 1 Document, `page is None`, correct source.
- Empty `.md` → `[]` and a warning in the log.
- `load_pdf`: pages `[1, 2, 3]` from the fixture.
- Blank-page PDF (built in `tmp_path`) → `[]` and a warning.
- `load_file`: 1 `.md` + 3-page PDF → 4 Documents; unsupported extension → `ValueError`.
- Two `README.md` files in different folders → sources `a/README.md` and `b/README.md`.

### Verification
- `pytest`: 38 passed (14 new, 24 existing). `ruff check .`: clean. Pre-commit hooks (`ruff check`, `ruff format`) passed on commit.
- Manual check of `load_pdf` on the fixture: pages 1, 2, 3 with the right text.
- `/review-pr` checklist: no blocking issues; no `.env` changes, no secrets, no LLM calls (so nothing bypassing `complete()`).

### Bugs found and fixed along the way
- `load_markdown` returned `list[Document]` (the type) instead of `[]`.
- `load_pdf` hardcoded `page=1` for every page (should be `page_number`), and passed the page object to `%d` in the log message (would have failed on the first empty page).
- A parametrized test compared against `___` and not `expected`, so the cases would never have been checked.

### Follow-ups (not in this PR)
1. Corrupt PDFs, non-UTF-8 files and missing files currently raise. Decide whether ingest should log and skip, or stop.
2. `relative_to` raises a plain `ValueError` if `base_dir` isn't a parent of `path`. A clearer message is needed.
3. With no `base_dir`, `source` is the path as given. An absolute path could put a username in warning logs. The corpus loader should always pass `base_dir`.
4. Missing tests: uppercase extension (`.PDF`) and the `relative_to` failure.
5. Optional: add the fixture generator script to the repo so the PDF is reproducible.

### Process notes
- Learning mode: core logic (`load_markdown`, `load_pdf`, tests) written by the developer, with plumbing and review from Claude.
- Earlier the same day: diagnosed a Langflow container exiting with code 3 (superuser credentials not set while `LANGFLOW_AUTO_LOGIN=false`). Not part of this ticket's code.
