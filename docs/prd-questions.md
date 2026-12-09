# PRD questions (DP-4)
Questions I had after reading the DocsPilot design doc, each with my proposed answer. Decisions here feed the tickets listed.

| # | Question | Proposed answer | Affects |
|---|---|---|---|
| 1 | **Which documents go in the sample corpus?** | Public, permissively licensed engineering docs (e.g. open-source tool docs: Playwright, Python packaging) plus my own notes. Never employer documents. About 10–20 files, Markdown and PDF. | DP-9 (sample corpus), evals |
| 2 | **Chunk size in characters or tokens, and what starting value?** | Characters for v1 (simple, no tokenizer dependency): ~1,000 characters with ~150 overlap. Tune on Dec 18 with the eval set; consider tokens later. | DP-6, DP-17 |
| 3 | **What happens with scanned PDFs (images, no text layer)?** | Out of scope for v1. Pages with no extractable text are skipped with a log warning, so ingest never crashes on them. | DP-5 |
| 4 | **How does a user tell "not found" from an error?** | "Not found" is a normal answer with a fixed sentence (*"I couldn't find this in the documents."*) and no sources. Errors show a friendly error message; details go to the logs only. | DP-10, DP-35 |
| 5 | **Which model for the LLM-as-judge?** | `claude-haiku-5-5` to keep costs low, with a fixed judge prompt and low temperature. Spot-check 10 judgements by hand; upgrade the judge only if they're unreliable. | DP-15 |
| 6 | **Which model for development and evals?** | `claude-haiku-5-5` for everything in December. Compare a larger model only where it matters (agent tool selection, Dec 21–25). | DP-3 (`LLM_MODEL`), evals |
| 7 | **Does the deployed Langflow keep authentication on?** | Yes. Recent Langflow images require a superuser login anyway; keep `LANGFLOW_AUTO_LOGIN=False`, set `LANGFLOW_CORS_ORIGINS`, and keep credentials in an env file or SSM, never in the repo. | DP-36, DP-38, DP-44 |
| 8 | **How is the index kept fresh when documents change?** | v1: re-run `docspilot ingest`; content hashes make it cheap (only changed chunks are re-embedded). Automatic sync is Phase 2 (see `DocsPilot-Phase-2.md`). | DP-8, Phase 2 |