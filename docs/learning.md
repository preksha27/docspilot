# Learning notes

Revision notes, one section per day or ticket. For each topic: **what it is**, **how we used it in DocsPilot**, and **questions** (interview and general) to test yourself. Answers are folded under each question, so try first, then open them.

---

## 2026-12-09 · DP-5: Loaders (Markdown + PDF)

### The big picture: where loaders sit in RAG
RAG answers questions using your own documents. The first stage is **ingest**: turn files into clean text that later stages can chunk, embed and search.

```
files (.md, .pdf) → LOADERS → Documents → (later) chunks → embeddings → search → LLM answer
```

Loaders convert different file types into **one uniform shape** (`Document`), so no later stage needs to know whether text came from a PDF or Markdown.

**Used in DocsPilot:** `src/docspilot/loaders.py`.

<details><summary>Q: Why do RAG systems normalize every file into one shape before chunking?</summary>

So the rest of the pipeline is written once. Chunking, embedding and citation code only handles `Document`, and supporting a new file type means adding one loader, not changing every stage.
</details>

<details><summary>Q: Why keep `source` and `page` on the document and not just the text?</summary>

Citations. An answer can say "from guides/README.md, p.2" only if the origin travels with the text through every stage.
</details>

---

### 1. Dataclasses and `frozen=True`
**What:** `@dataclass` makes Python write `__init__`, `__repr__` and `__eq__` for a class that mainly holds data. `frozen=True` makes instances read-only (assigning to a field raises `FrozenInstanceError`).

**Used:** `Document(text, source, page)` and (from DP-3) `LLMResult`. `Document` is a container. It does no work. The loaders create the Documents.

```python
@dataclass(frozen=True)
class Document:
    text: str
    source: str
    page: int | None
```

<details><summary>Q: Why a dataclass instead of a dict or tuple?</summary>

Named fields (`doc.text`) are readable and checked by tools. A typo in a dict key (`doc["txet"]`) fails silently or late.
</details>

<details><summary>Q: Why make it frozen? What bug does that prevent?</summary>

A later stage can't accidentally change the text or source a citation depends on. Frozen instances are also hashable, so they can be used in sets or as dict keys.
</details>

<details><summary>Q (interview): Dataclass vs NamedTuple vs Pydantic model?</summary>

Dataclass: light, no validation, mutable unless frozen. NamedTuple: immutable and tuple-like (indexable, unpackable). Pydantic: validates and coerces types at runtime, which costs more but suits untrusted input like API payloads.
</details>

---

### 2. Type hints: `int | None`, `list[Document]`, `Callable`
**What:** Annotations describe expected types. They aren't enforced at runtime, but tools like ruff and editors use them.

**Used:**
- `page: int | None` is an int for PDFs and `None` for Markdown.
- `list[Document]` is the return type of every loader.
- `Callable[[Path, str], list[Document]]` types the `LOADERS` dict values (a function taking a `Path` and a `str`).

**Gotcha we hit:** `return list[Document]` returns the *type itself*, not an empty list. A type annotation describes a value and isn't one. An empty list is `[]`.

<details><summary>Q: What does `int | None` mean, and what does it replace?</summary>

"An int or None". It replaces `Optional[int]` in modern Python (3.10+). Ruff's `UP` rules push toward this form.
</details>

<details><summary>Q: What's wrong with `return list[Document]` in a function returning `list[Document]`?</summary>

It returns the generic alias object, not a list. The annotation is a description. To return an empty list you write `[]`.
</details>

---

### 3. Why loaders return a list
One file can produce a different number of Documents:

| File | Documents |
|---|---|
| 3-page PDF | 3 |
| Markdown file | 1 |
| Empty file | 0 |

A list fits all three cases, so every loader has the same return type. `load_file` can pass results through without caring which loader ran, and lists from many files join easily later (`all_docs += load_file(...)`).

<details><summary>Q: Why does `load_markdown` return a list when it only ever gives one document?</summary>

For a consistent interface. `load_file` dispatches to either loader and callers shouldn't have to check whether they got one Document or several. It also lets "empty file" be `[]`.
</details>

---

### 4. Dispatch table (dict of functions)
**What:** A dict that maps a key to a function, replacing an `if/elif` chain.

**Used:**
```python
LOADERS = {".md": load_markdown, ".pdf": load_pdf}
```
`load_file` looks up `path.suffix.lower()`. Missing key → `ValueError("unsupported file type")`. Adding `.txt` later is one new line.

<details><summary>Q: What is the benefit of a dispatch dict over if/elif?</summary>

The mapping is data, so it's easy to extend and test, and the decision logic lives in one place instead of being copied wherever files are loaded.
</details>

<details><summary>Q: Why `.lower()` on the suffix?</summary>

So `REPORT.PDF` and `report.pdf` are treated the same.
</details>

---

### 5. `pathlib`: `path`, `base_dir`, `source`
**What:** `Path` objects represent file paths. Useful pieces: `.suffix`, `.name`, `.read_text(encoding=...)`, `.relative_to(base)`, `.as_posix()`.

**Used:** `source = path.relative_to(base_dir).as_posix()`.

- `path` is **where the file is on disk**. It's used to open the file and then isn't kept.
- `base_dir` is **the corpus folder** (the root all docs live under).
- `source` is **the label stored in each Document**, built from the path.

```
path     = docs/guides/README.md
base_dir = docs
source   = guides/README.md
```

**Why relative + POSIX, not file name or absolute path:**
- A bare file name isn't unique (`guides/README.md` and `notes/README.md` would both be `README.md`), so labels and chunk IDs would collide.
- An absolute path differs per machine (`/Users/you/...`), so it isn't stable.
- POSIX form (`/` separators) is identical on Windows, Mac and Linux.

<details><summary>Q: Why is `source` a relative path and not the file name or absolute path?</summary>

Unique (file names collide), stable across machines (absolute paths don't), and readable as a citation.
</details>

<details><summary>Q (interview): What does `relative_to` do if the path isn't inside the base folder?</summary>

It raises `ValueError`. That's why the test loads the fixture PDF without a `base_dir`: the PDF lives in `tests/`, not in `tmp_path`.
</details>

---

### 6. Text cleaning with `re.sub` (`clean_text`)
**What:** A pure function (text in, text out, no side effects). Steps, in this order:
1. `\r\n` and `\r` → `\n`, so there's one newline style
2. `[ \t]+` → one space
3. `\n{3,}` → `\n\n` (one blank line)
4. `strip()`

**Order matters:** newline normalization comes first. Replace `\r\n` before `\r`, or `\r\n` becomes two newlines. Clean *before* the empty check, since `"  \n\n "` only looks empty after cleaning.

**Open edge case:** `"a \n b"` stays `"a \n b"`, because spaces next to a newline are single spaces and aren't collapsed.

<details><summary>Q: Why replace `\r\n` before `\r`?</summary>

Replacing `\r` first would turn `\r\n` into `\n\n`, creating a spurious blank line.
</details>

<details><summary>Q: Why is `clean_text` easy to test?</summary>

It's pure: no files, no network, no state. Input → output, so a parametrized table of cases covers it.
</details>

<details><summary>Q (general): What does `\n{3,}` match?</summary>

Three or more newlines in a row. `{3,}` means "3 or more" of the preceding item.
</details>

---

### 7. File I/O and encoding
**Used:** `path.read_text(encoding="utf-8")`. The encoding is explicit so behavior is the same on every machine (the default depends on the OS and locale).

**Not handled yet (follow-up):** non-UTF-8 files raise `UnicodeDecodeError`, a corrupt PDF raises `pypdf`'s error, and a missing file raises `FileNotFoundError`.

<details><summary>Q: Why pass `encoding="utf-8"` explicitly?</summary>

The default encoding is platform-dependent, so code can behave differently on another machine. Being explicit makes it deterministic.
</details>

---

### 8. Reading PDFs with `pypdf`
**Used:**
```python
reader = PdfReader(path)
for page_number, page in enumerate(reader.pages, start=1):
    raw = page.extract_text()
```
- `enumerate(..., start=1)` gives 1-based page numbers (people count pages from 1).
- A page with no extractable text (blank, or a scanned image with no text layer) is **skipped with a warning**, so ingest never crashes on it. Scanned-PDF OCR is out of scope for v1 (see `docs/prd-questions.md`, row 3).

**Gotcha we hit:** I'd hardcoded `page=1`, so every page claimed to be page 1. Also `page` is the pypdf page *object* and `page_number` is the *number*. Passing `page` to `%d` in the log is a bug that only shows up when a page is actually empty.

<details><summary>Q: What is `enumerate(x, start=1)` for?</summary>

It yields `(index, item)` pairs with the index starting at 1 instead of 0.
</details>

<details><summary>Q (interview): Why can `extract_text()` return nothing for a page, and what should ingest do?</summary>

The page may be blank or an image-only scan with no text layer. Ingest should skip it and log a warning, not crash. OCR is a later, separate feature.
</details>

<details><summary>Q: Why did the happy-path run not catch the `%d` bug with `page`?</summary>

That log line only runs for an empty page. The fixture pages all have text, so only the blank-page test exercises it. Tests need to cover the unhappy paths too.
</details>

---

### 9. Logging
**Used:** `logger = logging.getLogger(__name__)` (name: `docspilot.loaders`) and lazy formatting:
```python
logger.warning("empty page %d in %s", page_number, source)
```
- Pass values as **arguments**, not an f-string. Formatting only happens if the message is actually emitted.
- Never log page text, prompts or secrets. Log identifiers (source, page number).
- Tests check logs with `caplog`.

<details><summary>Q: `logger.warning("x %s", v)` vs `logger.warning(f"x {v}")`?</summary>

The first formats lazily (only if the level is enabled) and keeps the message template constant, which helps log aggregation. The second always builds the string.
</details>

<details><summary>Q: Why use `logging` and not `print`?</summary>

Levels, per-module loggers, configurable output and handlers, and `caplog` lets tests assert on messages.
</details>

---

### 10. Testing with pytest
Tools we used (all in `tests/test_loaders.py`):

| Tool | What it does | Where we used it |
|---|---|---|
| `tmp_path` | a fresh temporary folder per test | creating `.md` files, the blank PDF, the same-name `README.md` test |
| `@pytest.mark.parametrize` | one test function, many input/expected cases | `clean_text` cases |
| `pytest.raises(...)` | asserts an exception is raised | `FrozenInstanceError`, `ValueError` for unsupported type |
| `caplog` | captures log output | empty `.md` and blank PDF warnings |
| a fixture file | a small static input | `tests/fixtures/sample_3pages.pdf` |
| `Path(__file__).parent` | path relative to the test file, not the working directory | `FIXTURE_PDF` |

**Rule of this repo:** tests use fakes, no real API calls. The loaders make no LLM calls, so none were needed.

**Gotchas we hit:**
- `assert clean_text(messy) == ___` must compare against `expected`, or the parametrized cases are never actually checked.
- Passing tests only prove code and tests agree. To trust a test, break the code on purpose and watch it fail (for example `start=1` → `start=0`).

<details><summary>Q: What does `tmp_path` give you, and why use it?</summary>

A unique temporary directory per test, cleaned up by pytest. Tests can create real files without touching the repo or each other.
</details>

<details><summary>Q: When do you use `parametrize`?</summary>

When one behavior has many input/output cases. It avoids copy-pasted test functions and shows each case as its own result.
</details>

<details><summary>Q (interview): How do you know a test is actually useful?</summary>

Introduce a bug (mutation) and confirm the test fails. A test that passes with broken code guards nothing.
</details>

<details><summary>Q (interview): Why `Path(__file__).parent` for the fixture path?</summary>

It resolves relative to the test file, so tests pass regardless of the directory pytest is run from.
</details>

---

### 11. Execution order vs. definition order
Where a function is **written** in the file isn't the order it **runs** in. `clean_text` is written above `load_markdown` only because Python needs a function defined before it's called. At runtime, `load_markdown` reads the file first, then calls `clean_text`.

Order when you call `load_file(path, base_dir)`:
```
load_file → suffix → LOADERS lookup → (ValueError if missing)
         → _source_name → loader (load_markdown / load_pdf)
              → read → clean_text → empty? → Document(s) → return list
```

---

### 12. Docker and Langflow (earlier today)
**Error:** the `langflow` container exited with code 3:
```
ValueError: Username and password must be set. Set LANGFLOW_SUPERUSER_PASSWORD before starting Langflow.
```
**Cause:** the container had `LANGFLOW_AUTO_LOGIN=false`, and with auto-login off, Langflow requires a superuser at startup.

**Fix:** either `LANGFLOW_AUTO_LOGIN=true` (simple, for local dev) or set `LANGFLOW_SUPERUSER` and `LANGFLOW_SUPERUSER_PASSWORD`. Secrets belong in `.env` (never committed). Remove the dead container with `docker rm langflow` before re-running, since the name is still taken.

**How to find it:** `docker ps -a` (shows `Exited (3)`), then `docker logs <container>`.

<details><summary>Q: A container shows `Exited (3)`. What are the first two commands you run?</summary>

`docker ps -a` to see state and exit code, then `docker logs <name>` to read the actual error.
</details>

<details><summary>Q: Why shouldn't the superuser password be written in the command or committed?</summary>

Secrets in shell history or git are exposed. Keep them in `.env` (gitignored) and pass them with `--env-file`, with only placeholder names in `.env.example`.
</details>

---

### 13. Workflow and git habits
- **Conventional Commits:** `type: summary`, for example `feat: add markdown and pdf loaders (DP-5)`.
- **One ticket = one PR.** Docs-only notes go in their own branch/PR.
- **Pre-commit** runs `ruff check` and `ruff format` on commit.
- **Branch first, then PR:** `git push -u origin <branch>`, then open the PR. `gh` (GitHub CLI) wasn't installed, so the PR was opened in the browser.

<details><summary>Q: What does the `feat:` prefix mean in a Conventional Commit?</summary>

A new feature. Others: `fix:`, `docs:`, `chore:`, `test:`, `refactor:`, `ci:`.
</details>

---

## Mixed self-test (try without opening the folds)
1. A 3-page PDF with a blank middle page goes through `load_file`. What comes back, and what gets logged?
2. Why is `source` built in `load_file` and passed down, rather than computed inside each loader?
3. You add `.txt` support. Which lines change?
4. A teammate on Windows loads the same corpus. Why is `source` identical to yours?
5. Why does `clean_text` run before the emptiness check?

<details><summary>Answers</summary>

1. Two Documents, with pages 1 and 3 (page 2 is skipped), and a warning `empty page 2 in <source>`.
2. One place decides the naming rule, so loaders stay simple and `source` is consistent.
3. Add a `load_text` function and one line to `LOADERS`. `load_file` is unchanged.
4. It's relative to `base_dir` and uses POSIX separators, so no machine-specific prefix and no backslashes.
5. A whitespace-only file only looks non-empty until it's cleaned.
</details>

---

## 2026-12-09 · DP-6: Heading-aware chunker

### The big picture
`Documents → CHUNKS → embeddings → search → LLM`. A whole document is too vague to embed and too big to put in a prompt, so each Document is cut into pieces (~1,000 characters). **Heading-aware** means each chunk also knows which section it lives in (`"Install > Docker"`), which helps both retrieval and citations.

**Used in DocsPilot:** `src/docspilot/chunking.py` (`chunk_documents`).

<details><summary>Q: Why chunk at all? Why not embed whole documents?</summary>

One vector for a 40-page document is too vague to match a specific question, and the LLM prompt has a size limit. Small, focused chunks match better and let us send only the relevant passages.
</details>

<details><summary>Q: What does "heading-aware" add over fixed-size chunking?</summary>

Chunks follow the document's own structure and carry their section path, so a chunk is never a random slice across two topics, and answers can cite "Install > Docker" and not just a file.
</details>

---

### 1. Chunk size and overlap
- `CHUNK_SIZE = 1000`, `CHUNK_OVERLAP = 150` characters (from `docs/prd-questions.md`, row 2; tune later with the eval set).
- Overlap exists so a sentence cut at a boundary still appears whole in at least one chunk.
- Validation: `0 <= overlap < size`, else `ValueError`. With `overlap >= size` the window could never move forward.

<details><summary>Q: Why must overlap be smaller than size?</summary>

Each window starts `size - overlap` characters after the previous one. If that is 0 or negative, the loop never advances (infinite loop).
</details>

<details><summary>Q (interview): Characters or tokens for chunk size?</summary>

Tokens match what the model and embedder actually count, but need a tokenizer dependency. Characters are simple and good enough for v1; revisit with the eval set.
</details>

---

### 2. Parsing Markdown line by line (a small state machine)
State kept while looping over lines: the current heading path, whether we are inside a code fence, and the lines of the current section.
- A line starting with ``` toggles the fence flag; while it is on, `#` lines are plain text (they are code comments).
- A heading regex finds the level and title. A new heading **replaces its own level and clears deeper levels** (`# A`, `## B`, `# C` → sections `A`, `A > B`, `C`).
- Headings with no text under them produce no chunk. Text before the first heading has `section = ""`.

**Bug we hit:** storing the path as a plain list indexed by level breaks when levels are skipped (`## X … ## Y` gave `"X > Y"`). Storing `(level, heading)` pairs and dropping entries `>= new level` fixes it.

<details><summary>Q: Why ignore `#` lines inside code fences?</summary>

In shell, Python and YAML a leading `#` is a comment, not a heading. Treating it as a heading would invent fake sections.
</details>

<details><summary>Q: Why did the positional list fail, and what did we use instead?</summary>

Position isn't the same as heading level once levels are skipped. A list of `(level, heading)` pairs keeps the real level, so "replace this level, clear deeper ones" is a simple filter.
</details>

---

### 3. Sliding window that prefers whitespace
For a section longer than `CHUNK_SIZE`:
1. Take up to `size` characters, but cut at the **last whitespace** so words aren't split.
2. The next window starts about `overlap` characters back, moved forward to a word start.
3. **Progress invariant:** the cut must be past `start + overlap`, so each window starts later than the last.
4. If one word fills the whole window, **hard cut** and keep the exact overlap.

<details><summary>Q: How do you guarantee the loop terminates?</summary>

The cut is always beyond `start + overlap`, so the next start (`cut - overlap`) is greater than the current start. The start strictly increases until it passes the end of the text.
</details>

<details><summary>Q: What happens with a 5,000-character base64 string with no spaces?</summary>

There is no whitespace to cut at, so it falls back to a hard cut at `size` and keeps the exact overlap.
</details>

---

### 4. Deterministic IDs and content hashes
- `content_hash = sha256(text)` (full hex). `chunk_id = sha256(source::page::section::text)[:16]`.
- **Why `hashlib.sha256`, not `hash()` or `uuid4()`:** `hash()` is randomised per process and `uuid4()` is random. Either gives new IDs on every run, so every chunk would look new. A sha256 of the content is the same every time.
- Why the ID includes `source_path` and `page`: the same text in two files (or on two pages) must not collide.
- **Why:** DP-8 re-ingests and skips chunks whose ID already exists.
- **Consequence:** changing a word changes the `chunk_id`, so the old ID becomes stale and must be deleted later.

<details><summary>Q: Why not Python's built-in `hash()` for IDs?</summary>

For strings it uses a per-process random salt, so the same text hashes differently on each run. IDs must be stable across runs.
</details>

<details><summary>Q (interview): `content_hash` and `chunk_id` both come from the text. Why have both?</summary>

`content_hash` identifies the text alone (full digest, change detection). `chunk_id` also folds in location (`source`, `page`, `section`), so identical text in different places gets different IDs.
</details>

<details><summary>Q (interview): What changes if someone edits one word early in a long section?</summary>

That chunk gets a new ID, and because fixed windows shift, all later windows in the same section change too. Fine for v1 because most sections are short.
</details>

---

### 5. Dedupe, and a conflict worth remembering
Two chunks in one file with the same ID (same text, same section) are kept once, with a debug log of the ID and source (never the text).

The spec's example `"word " * 2000` ("several chunks") conflicts with this rule: its windows all have identical text, so they collapse (the real result is 2 chunks). Tests use numbered words (`word0 word1 …`) instead. **When a test example and a rule disagree, say so and pick one explicitly.**

<details><summary>Q: Why does `"word " * 2000` not produce many chunks?</summary>

Full windows are word-aligned and identical, so they have the same text, the same section and the same `chunk_id`, and dedupe keeps only the first.
</details>

---

### 6. Testing lessons from this ticket
- Check unhappy and odd inputs: empty text, skipped heading levels, one giant word, emoji and Kannada text.
- Test the ID formula directly against `hashlib` so an accidental formula change fails loudly.
- Test overlap with **unique** tokens (`w0 w1 …`), or repeated text will match by accident.
- Two failing tests found real bugs (the positional path, the lost overlap), so write the odd cases early.

<details><summary>Self-test</summary>

1. `# A`, `## B`, `### C`, `## D`: what are the four section paths? → `A`, `A > B`, `A > B > C`, `A > D`.
2. A PDF page 3 and page 4 contain identical text. Same chunk ID? → No: `page` is part of the ID.
3. Why is the same `README.md` text under the same heading in `a/` and `b/` safe? → `source_path` is in the ID, so the IDs differ.
4. Where do you change the chunk size for an experiment? → Pass `size=` and `overlap=` to `chunk_documents`, or edit the constants.
</details>

---

### 7. How this comes up in interviews
Nobody asks for the whole chunker typed from memory. Expect these instead.

**Explain your pipeline:** "Files are loaded into Documents (text, source, page), each Document is split into sections by Markdown heading, long sections are cut into ~1,000-character windows with ~150 overlap, and every chunk gets a deterministic ID from a hash of its content and location."

**Small live-coding versions:**
1. *Sliding window with overlap:* start at 0, take `size` characters, move forward by `size - overlap`, stop when the start passes the end. Guard: `overlap < size`.
2. *Nested path while scanning lines:* keep a list of `(level, heading)`. A new heading removes entries with the same or a deeper level, then appends itself.

<details><summary>Q: Walk me through your chunking strategy.</summary>

Split by structure first (headings), then by size (windows) only when a section is too long. Each chunk carries `source`, `page`, `title` and `section` for citations, plus a content-based ID so re-ingesting skips unchanged chunks.
</details>

<details><summary>Q: What are the trade-offs of chunk size?</summary>

Too small: chunks lose context and the search returns fragments. Too big: the embedding gets vague, the prompt fills up, and irrelevant text comes along. ~1,000 characters is a starting point to tune against an eval set.
</details>

<details><summary>Q: What edge cases did you handle?</summary>

Empty text, a heading with no text, a `#` inside a code block, skipped heading levels, a single word longer than the window, text with emoji or non-Latin scripts, and identical text in different files or pages (different IDs).
</details>

<details><summary>Q: What are the limitations?</summary>

A very long section can be cut in the middle of a code block. Editing text early in a long split section changes the IDs of every later window. Indentation is flattened by `clean_text`, so an indented `# x` can look like a heading. These are acceptable for v1 and can be improved later.
</details>

<details><summary>Q: How would you make ingestion incremental?</summary>

Store each chunk's `chunk_id`. On re-ingest, compute the IDs again, embed only the new ones, and delete stored IDs that no longer appear. This works because the IDs are deterministic.
</details>

### 8. A study tip from this ticket: watch the variables change
When a loop with several changing variables is hard to read, add a `print` at the top of the loop (`line`, `match`, `path`, `lines`, `in_fence`) and run it on a tiny input. Reading a trace row by row makes the logic visible. Remove the `print` afterwards.

Things to redo yourself when you have energy:
- Write the simple window loop (`start += size - overlap`) from scratch.
- Trace `_parse_markdown` on a file with a code fence.
- Re-read the tests in `tests/test_chunking.py` and say what each one protects.
