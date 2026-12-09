# Langflow hello flow (DP-4)

## What
[1–2 lines: what this flow is and why it exists]

## How to run
1. Create `~/langflow/langflow.env` (outside the repo, never committed) with:
   LANGFLOW_AUTO_LOGIN, LANGFLOW_SUPERUSER, LANGFLOW_SUPERUSER_PASSWORD,
   LANGFLOW_SECRET_KEY, LANGFLOW_ENABLE_SIGNUP
2. Start Langflow:
   [paste the docker run command]
3. Open http://localhost:7860 and log in.
4. Model Providers → Anthropic → add the API key → enable claude-haiku-5-5.
5. Import `flows/hello.json` → open the Playground.

## Components
| Component | What it does |
|---|---|
| Chat Input | [ ] |
| Prompt | [ ] |
| Language Model | [ ] |
| Chat Output | [ ] |

## Gotchas I hit
- [the superuser password error and the fix]
- [the env file not being saved, and the NAME=value format]
- [the API key goes in Model Providers, not only global variables]
- [the CORS warning: fine locally, set LANGFLOW_CORS_ORIGINS in production]
- [export flows WITHOUT API keys; check with grep]

## Result

**The flow:**

![Langflow hello flow](img/langflow-hello-flow.png)

**The Playground reply:**

![Langflow hello reply](img/langflow-hello-reply.png)

> Hello and welcome to DocsPilot, I'm happy to help with whatever you need today!