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
