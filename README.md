# TicketToPR (Python)

Agent that turns a GitHub issue into a pull request.
Label an issue `ai-pr` -> webhook -> agent -> PR opened for human review.

## Architecture

```mermaid
flowchart TD
    A[GitHub issue labeled ai-pr] --> B[Webhook endpoint<br/>HMAC verify, dedupe]
    B <--> R[(Redis<br/>delivery + issue keys)]
    B --> C[Background task<br/>returns 202 fast]
    C --> D[Context builder<br/>rank files, token budget]
    D --> E[LLM client<br/>timeout, retry, JSON output]
    E <--> G[Gemini API]
    E --> F[Parser and guardrails<br/>validate paths, file limits]
    F -->|valid| H[GitHub client<br/>branch, commits, PR]
    F -->|invalid| X[Fail closed<br/>comment on issue, no PR]
    H --> I[PR opened for human review]
```

## Flow
1. GitHub sends an `issues` webhook when the `ai-pr` label is added
2. Verify HMAC signature (`X-Hub-Signature-256`) over the raw body
3. Dedupe twice with Redis `SET NX`: delivery id (GitHub retries) and `repo#issue` (re-label, concurrent labels)
4. Return 202, process in a background task
5. Build context: rank repo files by issue keywords, trim to a token budget
6. LLM returns structured JSON (summary + full file contents); parse and validate it
7. Guardrails: max files, path allowlist, blocks `.github/`, `.env`, traversal, oversized files
8. Create branch, commit, open PR (human review required), comment on the issue
9. On LLM failure or guardrail violation: comment on the issue, open no PR (fail closed)

## Run locally
Prereqs: Python 3.11+, Docker, a **public test repo** you own.

```bash
docker compose up -d redis
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # fill in values
export $(grep -v '^#' .env | xargs)
uvicorn app.main:app --port 8000
ngrok http 8000                 # exposes localhost to GitHub
pytest                          # run the tests
```

GitHub setup (test repo):
- Fine-grained token: Contents (RW), Pull requests (RW), Issues (RW)
- Settings -> Webhooks -> Add: URL `https://<ngrok-id>.ngrok-free.app/webhook/github`, content type `application/json`, secret = `GITHUB_WEBHOOK_SECRET`, event: **Issues** only
- Create label `ai-pr`, open an issue, add the label

LLM: free key at aistudio.google.com. Set `GEMINI_API_KEY` and `GEMINI_MODEL` (copy the current Flash model name from the Gemini API docs).

## Design notes
- Signature compared in constant time, over raw bytes (not re-serialized JSON)
- Idempotency: delivery id + issue key with states (IN_PROGRESS lease, DONE); failures release the key so re-labeling retries
- Redis is a fast guard, GitHub is the source of truth (existing branch = already done)
- LLM calls: timeout, 3 attempts with exponential backoff and jitter on 429/5xx/timeouts; other 4xx are not retried
- Malformed model output gets a repair retry with the error fed back; guardrail violations are never retried
- Issue text is untrusted (prompt injection): guardrails limit what a tricked model can change
- `LlmClient` is a Protocol, so providers can be swapped without touching business logic

## Known limitations / next steps
- Background task is in-process: a crash loses the job. Next: durable queue (Kafka/SQS) with at-least-once consumers
- Keyword path matching misses files that share no words with the issue. Next: embeddings + hybrid retrieval with RRF
- No automated verification of generated code. Next: let CI run on the PR and feed failures back
