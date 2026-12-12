import json
import logging
from functools import lru_cache

import redis
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from app.config import load_settings
from app.context import ContextBuilder
from app.github_client import GitHubClient
from app.guardrails import Guardrails
from app.idempotency import Idempotency
from app.llm import GeminiClient
from app.models import IssueEvent
from app.planner import PlanGenerator
from app.processor import IssueProcessor
from app.security import verify_signature

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("tickettopr")

app = FastAPI(title="TicketToPR")


class Deps:
    def __init__(self):
        s = load_settings()
        self.settings = s
        self.idem = Idempotency(redis.Redis.from_url(s.redis_url, decode_responses=True))
        github = GitHubClient(s.github_token, s.github_api)
        llm = GeminiClient(s.gemini_api_key, s.gemini_model, s.llm_base_url,
                           s.llm_timeout_s, s.llm_max_attempts)
        guardrails = Guardrails(s.max_files_changed, s.max_content_chars)
        builder = ContextBuilder(github, s.ctx_max_files, s.ctx_max_tokens, s.ctx_max_file_chars)
        self.processor = IssueProcessor(github, builder, PlanGenerator(llm, guardrails), self.idem)


@lru_cache
def get_deps() -> Deps:
    return Deps()


@app.get("/health")
def health():
    return {"status": "ok"}


# Raw bytes are required: the signature is computed over the exact bytes GitHub sent.
@app.post("/webhook/github")
async def receive(
    request: Request,
    background: BackgroundTasks,
    x_hub_signature_256: str | None = Header(default=None),
    x_github_delivery: str | None = Header(default=None),
    x_github_event: str | None = Header(default=None),
):
    deps = get_deps()
    raw = await request.body()

    if not verify_signature(deps.settings.webhook_secret, raw, x_hub_signature_256):
        log.warning("Rejected webhook: bad signature")
        raise HTTPException(status_code=401, detail="invalid signature")

    if not x_github_delivery or not deps.idem.first_delivery(x_github_delivery):
        return {"status": "duplicate"}
    if x_github_event != "issues":
        return {"status": "ignored event"}

    payload = json.loads(raw)
    is_trigger = (payload.get("action") == "labeled"
                  and payload.get("label", {}).get("name") == deps.settings.trigger_label)
    if not is_trigger:
        return {"status": "ignored action"}

    issue = payload["issue"]
    event = IssueEvent(
        owner=payload["repository"]["owner"]["login"],
        repo=payload["repository"]["name"],
        number=issue["number"],
        title=issue.get("title") or "",
        body=issue.get("body") or "",
    )
    background.add_task(deps.processor.process, event)  # runs after the 202 is sent
    return JSONResponse(status_code=202, content={"status": "accepted"})
