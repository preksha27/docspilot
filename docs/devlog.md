# Devlog

A record of what was done per ticket, detailed enough to revise from. Newest first.

---

## DP-6 · Heading-aware chunker (2026-12-09)

**Branch:** `feat/DP-6-chunker` (from `main` after DP-5 was squash-merged as #6) · **File:** `src/docspilot/chunking.py` · **Tests:** `tests/test_chunking.py` · **Status:** implemented, not committed yet

This entry is written to be re-read days later: what the ticket does, the vocabulary, how the functions call each other, then every function explained step by step with an example.

---

### 1. What this ticket does
DP-5 gave us `Document`s: the text of a whole file (or one PDF page) plus where it came from. A whole document is too big and too vague to search, so DP-6 cuts each Document into **Chunks** of about 1,000 characters.

Each chunk also remembers:
- **where it came from** (`source_path`, `page`),
- **which section it is in** (`section`, e.g. `Install > Docker`) and the document's `title`,
- **a deterministic ID** (`chunk_id`) and a `content_hash`, so that a second ingest (DP-8) can recognise chunks it already stored and skip them.

**Example.** This Document (`source = "guides/README.md"`, `page = None`):

````
# Install
intro
```
# comment
```
## Docker
run it
````

becomes 2 chunks:

| `section` | `text` | `title` |
|---|---|---|
| `Install` | the intro line plus the code block (`# comment` stays inside as plain text) | `Install` |
| `Install > Docker` | `run it` | `Install` |

---

### 2. Vocabulary
| Term | Meaning |
|---|---|
| **Document** | (from DP-5) `text`, `source`, `page`. One per Markdown file, one per PDF page. |
| **Chunk** | The final output: `chunk_id, content_hash, source_path, title, section, page, text`. |
| **Section** | Internal box: `path` (the heading path as text) and `text` (what is under that heading). |
| **Heading level** | The number of `#` characters. `#` = 1 (main title), `##` = 2 (a part of it), `###` = 3 (a part of that). |
| **Heading path / breadcrumb** | The headings above you right now, e.g. `Install > Docker`. Stored as `[(1, "Install"), (2, "Docker")]`. |
| **Code fence** | A line starting with three backticks. It opens a code block, and the next such line closes it. Inside, a `#` line is a comment, not a heading. |
| **Window** | One piece cut from a long section, at most `size` characters. |
| **Overlap** | Characters shared by two neighbouring windows, so a sentence cut at a boundary is whole in at least one chunk. |
| **Hard cut** | Cutting at exactly `size` because there was no whitespace to cut at (one huge word). |
| **content_hash** | Full SHA-256 of the text. Identifies the text alone. |
| **chunk_id** | First 16 hex characters of SHA-256 of `source::page::section::text`. Identifies the text *and where it lives*. |

---

### 3. How the pieces fit together
```
chunk_documents(docs)                  ← the only public function
 ├─ _validate(size, overlap)           ← reject bad settings before doing any work
 └─ for each Document:
     _chunks_for_document
      ├─ _title_and_sections           ← Markdown or PDF page? get the title and sections
      │    └─ _parse_markdown          ← (Markdown only) cut the text into sections
      │         └─ _join_path          ← [(1,"A"),(2,"B")] → "A > B"
      ├─ _split_windows                ← cut each section into pieces ≤ size
      │    ├─ _find_cut                ← where does this window end?
      │    └─ _next_start              ← where does the next window begin?
      └─ _make_chunk                   ← wrap one piece in a Chunk
           ├─ _chunk_id → _sha256
           └─ _sha256
     then skip duplicate IDs, collect the rest
```

Data shapes along the way:
```
list[Document] → (per Document) title + list[Section] → (per Section) list[str] pieces → list[Chunk]
```

---

### 4. Every function, step by step

#### Constants (top of the file)
| Name | Value | Why it exists |
|---|---|---|
| `CHUNK_SIZE` | 1000 | Target characters per chunk (starting value from `docs/prd-questions.md`, row 2; tune later with the eval set). |
| `CHUNK_OVERLAP` | 150 | Characters shared by neighbouring windows of one long section. |
| `SECTION_SEPARATOR` | `" > "` | Joins the heading path. |
| `CHUNK_ID_LENGTH` | 16 | How many hex characters of the hash form the ID. |
| `FENCE` | three backticks | Marks the start and end of a code block. |
| `HEADING_PATTERN` | a regex | Recognises a heading line (explained next). |

**`HEADING_PATTERN`** = `^ {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$`, read left to right:
- `^` start of the line.
- ` {0,3}` up to 3 leading spaces are allowed (Markdown allows that).
- `(#{1,6})` one to six `#` characters, captured as **group 1**. Its length is the level.
- `[ \t]+` at least one space or tab after the hashes (so `#hashtag` is not a heading).
- `(.+?)` the heading text, captured as **group 2** (the `?` makes it stop as early as possible).
- `(?:[ \t]+#+)?` an optional closing run of hashes, preceded by a space (`## Title ##` becomes `Title`, but `C#` keeps its `#`).
- `[ \t]*$` trailing spaces, then the end of the line.

#### `Chunk` and `Section` (frozen dataclasses)
- `Chunk` is the output box. `Section` is a helper box used between parsing and splitting.
- `frozen=True` means they are read-only after creation, so nothing downstream can alter the text a citation points to.
- `page: int | None`: a number for PDFs, `None` for Markdown.

#### `_validate(size, overlap)`
- **Input:** two ints. **Output:** nothing, or `ValueError`.
- **Rule:** `0 <= overlap < size`.
- **Why:** each window starts `size - overlap` characters after the previous one. If `overlap >= size` that step is zero or negative and the loop would never advance. A negative overlap is meaningless.
- It runs first in `chunk_documents`, even when there are no documents, so a bad setting always fails early.

#### `_sha256(value)`
- **Input:** a string. **Output:** 64 hex characters.
- It encodes the string as UTF-8 (so emoji and Kannada work) and hashes it. The same input always gives the same output.

#### `_chunk_id(source_path, page, section, text)`
- **Output:** the first 16 characters of `_sha256("source::page::section::text")`.
- Because `source_path`, `page` and `section` are inside the hash, the same text in two files, on two pages, or under two headings gets different IDs.
- When `page` is `None` the text `None` is part of the string. That is deterministic, so it is fine.
- **Why a hash and not `uuid4()` or `hash()`:** `uuid4()` is random and `hash()` is randomised per process, so the IDs would change on every run and every chunk would look new. A SHA-256 of the content never changes.

#### `_join_path(path)`
- **Input:** `[(1, "Install"), (2, "Docker")]`. **Output:** `"Install > Docker"`.
- It keeps only the heading names (`name for _, name in path`) and joins them with `SECTION_SEPARATOR`. An empty path gives `""`.

#### `_parse_markdown(text)` ← the heading logic
- **Input:** the Markdown text. **Output:** `(title, sections)`: the first `#` heading (or `None`) and the non-empty sections in order.

**The five variables** (its working memory):
| Variable | Meaning | Starts as |
|---|---|---|
| `title` | the first level-1 heading | `None` |
| `path` | the breadcrumb, `(level, heading)` pairs | `[]` |
| `lines` | plain-text lines collected for the current section | `[]` |
| `sections` | finished sections | `[]` |
| `in_fence` | are we inside a code block right now? | `False` |

**The loop**, for every `line` of `text.split("\n")`:
1. **Fence check:** `line.lstrip().startswith(FENCE)` is true for a three-backtick line (even if indented). Then `in_fence = not in_fence` flips the flag: the first fence turns it on, the next turns it off.
2. **Heading check:** `match = None if in_fence else HEADING_PATTERN.match(line)`. Inside a code block `match` is always `None`, so a `#` comment there can never be a heading.
3. **Plain text:** if `match is None`, `lines.append(line)` keeps the line and `continue` jumps to the next line. (Fence lines and code lines end up here too, so a code block stays inside its section.)
4. **A heading arrived, so close the old section:** `sections.append(Section(_join_path(path), "\n".join(lines)))`. This uses the **old** `path`, because the collected text belongs to the previous heading. Then `lines = []` starts a fresh bag.
5. **Update the breadcrumb:** `level = len(match.group(1))` (number of `#`), `heading = match.group(2)`. Then `path = [(lvl, name) for lvl, name in path if lvl < level] + [(level, heading)]`: keep only entries with a **smaller** level, then add the new heading. That is the rule "a new heading replaces its own level and clears everything deeper".
6. **Title:** `if level == 1 and title is None: title = heading` takes the first level-1 heading only.

**After the loop:** the last section never meets a following heading, so it is packed up with one more `sections.append(...)`.
**The return line** keeps only sections with real text (`section.text.strip()`), which drops the empty piece before the first heading and any heading with nothing under it.

**Why the path stores the level too:** with only names you could not tell what to replace. With `## X … ## Y` and no `#` heading at all, the level 2 entry `X` must be replaced by `Y`, which a position-based list gets wrong.

**Trace** of `# Install`, `intro`, a code fence containing `# comment`, `## Docker`, `run it`:

| Line | What happens | `path` afterwards |
|---|---|---|
| `# Install` | heading: packs an empty section (dropped later); `title = "Install"` | `[(1,"Install")]` |
| `intro` | plain text → `lines` | same |
| fence line | `in_fence = True`; kept as text | same |
| `# comment` | `in_fence` is true, so `match = None`; kept as text | same |
| fence line | `in_fence = False`; kept as text | same |
| `## Docker` | heading: packs `Install` (intro + code block); new path | `[(1,"Install"),(2,"Docker")]` |
| `run it` | plain text → `lines` | same |
| (after loop) | packs `Install > Docker` with `run it` | |

Without the fence rule, `# comment` would become a fake section and `Docker` would be filed under `comment > Docker`.

#### `_find_cut(text, start, size, overlap)` ← where does this window end?
- **Called only when** `start + size < len(text)`, so every index it reads exists.
- `hard_end = start + size` is the far edge of the window.
- It scans **backwards** from `hard_end` down to just past `start + overlap` and returns the first (so the last) whitespace index. Cutting there keeps words whole.
- It never looks inside the overlap zone (`<= start + overlap`). That guarantees the cut is far enough along that the next window starts later than this one, so the loop always advances.
- If there is no whitespace at all (one huge word), it returns `hard_end`: a hard cut.

#### `_next_start(text, end, overlap)` ← where does the next window begin?
- `pos = end - overlap`: go back `overlap` characters from the cut.
- If the character before `pos` is whitespace, `pos` is already the start of a word: return it.
- Otherwise `pos` is in the middle of a word. Scan forward to the first whitespace inside the overlap zone, skip all whitespace, and return that word start. The actual overlap is then a little smaller than `overlap`, but no chunk begins mid-word.
- If there is no whitespace in the overlap zone (one huge word), return `pos` and keep the exact overlap.

#### `_split_windows(text, size, overlap)` ← the sliding window
- **Input:** one section's text. **Output:** a list of strings, each at most `size` characters.
1. `text = text.strip()`. Empty text means the loop never runs, so the result is `[]`.
2. `start = 0`, `pieces = []`.
3. While `start < len(text)`:
   - If the rest fits (`start + size >= len(text)`), `end = len(text)`: the last piece.
   - Else `end = _find_cut(...)`.
   - `piece = text[start:end].strip()`; add it if it is not empty.
   - If `end >= len(text)`, stop.
   - Else `start = _next_start(...)` and go round again.
- Short text gives exactly one piece.

**Numeric example** (`size = 20`, `overlap = 6`) on `"aaa bbb ccc ddd eee fff ggg hhh iii jjj"` (39 characters):

| Window | start | cut at | piece | next start |
|---|---|---|---|---|
| 1 | 0 | 19 | `aaa bbb ccc ddd eee` | 16 (13 is mid-word, so move forward to the word start) |
| 2 | 16 | 35 | `eee fff ggg hhh iii` | 32 |
| 3 | 32 | end (39) | `iii jjj` | done |

Result: `['aaa bbb ccc ddd eee', 'eee fff ggg hhh iii', 'iii jjj']`. Neighbours share `eee` and `iii` (at most 6 characters) and no word is split.

#### `_title_and_sections(doc)`
- `file_title = PurePosixPath(doc.source).stem`: the file name without its extension (`guides/README.md` gives `README`). It is the fallback title.
- If `doc.page is not None` (a PDF page): PDFs have no `#` headings, so the whole page is one `Section("", doc.text)` and the title is the file name.
- Otherwise (Markdown): `_parse_markdown`; the title is the first `#` heading, or the file name if there is none (`heading_title or file_title`).
- Routing on `doc.page` and not on the file extension means a future `.txt` loader would work without changes.

#### `_make_chunk(doc, title, section, text)`
- Builds one `Chunk`: `chunk_id` from `_chunk_id(...)`, `content_hash` from `_sha256(text)`, and the other fields copied from the Document, title and section.

#### `_chunks_for_document(doc, size, overlap)`
- Gets the title and sections, then for **every section** and **every piece** of that section builds a Chunk (a nested list comprehension). Order follows the document: section by section, window by window.

#### `chunk_documents(docs, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP)` ← the public function
1. `_validate(size, overlap)` first.
2. `chunks = []`, `seen = set()` (IDs already used).
3. For every Document and every chunk made from it: if its `chunk_id` is already in `seen`, log at debug level (the ID and source only, **never the text**) and skip it; otherwise remember the ID and keep the chunk.
- **Why dedupe:** identical text in the same section of the same file gets the same ID, and we keep it once.
- **Returns:** a list of `Chunk`s in document order.

---

### 5. Full example, end to end
`chunk_documents([Document(text, "guides/README.md", None)])` with the Install/Docker text from section 1:
1. `_validate(1000, 150)` passes.
2. `_title_and_sections`: `page is None`, so `_parse_markdown` gives title `Install` and two sections (`Install`, `Install > Docker`).
3. `_split_windows` on each section: both are far shorter than 1000 characters, so each gives a single piece.
4. `_make_chunk` twice. Results (checked by running it):

| section | text | `chunk_id` |
|---|---|---|
| `Install` | `intro` + code block | `3f84d2fb32122632` |
| `Install > Docker` | `run it` | `e047f8c72c5f2079` |

Running it again gives the same IDs. That is the whole point.

---

### 6. Design decisions
| Decision | Choice | Why |
|---|---|---|
| `section` before the first heading and for PDF pages | `""` | the title already has its own field |
| Skipped heading levels (`#` then `###`) | path `"A > C"`, no empty segment | simple and readable |
| Markdown vs PDF routing | `doc.page is None` | not tied to file extensions |
| Config source | module constants, not env vars | nothing needs to change them yet; no `.env.example` change |
| Heading regex | up to 3 leading spaces; closing `##` dropped, `C#` kept | CommonMark-style, small |
| Hashing | `hashlib.sha256` | stable across runs; `hash()` and `uuid4()` are not |
| Heading line in the chunk text | excluded (it lives in `section`) | avoids repeating it in every chunk |

---

### 7. Tests (`tests/test_chunking.py`, 40 tests) and what each group protects
| Group | What it protects |
|---|---|
| Chunk is read-only | `frozen=True` works |
| Empty input (`[]`, `""`, whitespace, empty PDF page) | no chunks and no crash |
| No headings | `section = ""`, title from the file name |
| Nested heading paths (5 cases, parametrized) | replace-own-level / clear-deeper rule, skipped levels, no-`#` start |
| Text before the first heading | gets `section = ""` |
| Closing hashes and `C#` | the regex |
| Heading with no text | produces no chunk |
| Code fences (2) | `#` inside a block is not a heading; headings work again after the block |
| Title (3 cases) | first `#` heading, otherwise the file name |
| Long paragraph | every chunk is within `CHUNK_SIZE` |
| Overlap at word boundaries | neighbours share 1 to `overlap` characters and no word is split |
| `overlap = 0`, one huge word | edge cases of the window loop (exact overlap on a hard cut) |
| Repeated window text, duplicate logged | the dedupe rule and its debug log |
| `ValueError` cases and default constants | validation and `CHUNK_SIZE`/`CHUNK_OVERLAP` values |
| Emoji, Kannada, curly quotes | Unicode is preserved and hashed |
| ID formula, determinism, change detection, different files | IDs follow the documented formula; same input gives the same IDs; changing one word changes only that chunk; same text in two files gets different IDs |
| PDF pages | page kept, `#` not parsed as a heading, same text on different pages gets different IDs |

---

### 8. Bugs found while building
- The heading path was first stored by list position. After a skipped level, `## X … ## Y` gave `"X > Y"`. Fixed by storing `(level, heading)` pairs.
- A single huge word lost its overlap entirely and, with a repeated-character test input, produced identical windows that the dedupe rule collapsed. Fixed: keep the exact overlap when there is no word boundary in the overlap zone.
- A test input of `"word " * 2000` was expected to give several chunks, but its windows have identical text, so dedupe keeps only 2. Tests use numbered words (`word0 word1 …`) instead.

### 9. Known limits and follow-ups
1. Editing a chunk's text gives it a new `chunk_id`, so DP-8 must delete stale IDs.
2. Editing early text in a long split section shifts every later window, so later chunk IDs change too (acceptable for v1; most sections are short).
3. A very long section can be cut in the middle of a code block.
4. DP-5's `clean_text` flattens indentation, so a 4-space-indented code block containing `# x` can look like a heading.
5. A code fence that is never closed makes the rest of the file count as code (no further headings).
6. Hand-built Documents with `\r\n` line endings keep the `\r` in heading names; Documents from the DP-5 loaders are already cleaned. `text.splitlines()` would make `_parse_markdown` robust on its own.
7. `~~~` fences are not handled.
8. If a caller passes no `base_dir` upstream, `source_path` can be an absolute path and appear in the debug log.

### 10. Verification
`ruff check --fix .` and `ruff format .` clean; `pytest -q`: 78 passed (40 new, 38 from before). A fuzz run of `_split_windows` on 30,000 random inputs (random size and overlap, emoji, Kannada, tabs, newlines) found 0 failures on: every piece non-empty and within `size`, no stray edge whitespace, first and last pieces match the text's ends, no non-space character lost, always terminates.

### 11. Practice for revision
1. Predict `_split_windows("aaa bbb ccc ddd eee fff ggg hhh iii jjj", 20, 6)` without looking, then run it.
2. Add a `print` of `line`, `match`, `path`, `lines`, `in_fence` at the top of the `_parse_markdown` loop and run it on a file containing a code fence. Remove it afterwards.
3. Write the simple version of the window loop from scratch (`start += size - overlap`, no whitespace snapping) and see which tests would fail.
4. For `# A`, `## B`, `### C`, `## D` work out the four section paths by hand (`A`, `A > B`, `A > B > C`, `A > D`).
5. Pick any test and say what bug it would catch if the code were wrong.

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
