# DocsPilot
RAG + agent assistant for engineering docs. Python 3.11, pytest, ruff.

## Commands
- Test: `pytest` · Lint: `ruff check .`

## Rules
- All LLM calls go through `complete()` in `src/docspilot/llm.py`. Never call the SDK directly.
- Tests use FakeLLM / fakes. No real API calls in tests.
- Never read or edit `.env`. Secrets only in `.env`; update `.env.example`.
- Conventional Commits. One ticket = one PR.

## Teach me (learning rules)
- Before coding a ticket, explain the concept and why we need it. Wait for my go-ahead.
- Let me write the core logic (the loop, the decision, the tests). Give hints first, not full answers.
- You write plumbing only: imports, config, CLI wiring, boilerplate.
- Keep diffs small and explain each change so I can read every line.
- After a ticket, ask me 2 questions: what does it do, and why is it built this way.
