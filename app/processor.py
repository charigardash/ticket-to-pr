import logging

from app.context import ContextBuilder
from app.github_client import GitHubClient
from app.guardrails import GuardrailViolation
from app.idempotency import Idempotency
from app.llm import LlmError
from app.models import IssueEvent
from app.plan import InvalidPlanError
from app.planner import PlanGenerator

log = logging.getLogger(__name__)


class IssueProcessor:
    """issue -> claim -> context -> LLM plan -> guardrails -> branch + commits -> PR for human review."""

    def __init__(self, github: GitHubClient, context_builder: ContextBuilder,
                 planner: PlanGenerator, idempotency: Idempotency):
        self.github = github
        self.context_builder = context_builder
        self.planner = planner
        self.idem = idempotency

    def process(self, e: IssueEvent) -> None:
        if not self.idem.claim_issue(e.owner, e.repo, e.number):
            log.info("Issue %s/%s#%s already claimed or done, skipping", e.owner, e.repo, e.number)
            return
        try:
            log.info("Processing %s/%s#%s: %s", e.owner, e.repo, e.number, e.title)
            branch = f"ai/issue-{e.number}"

            # Redis is only a fast guard: GitHub is the source of truth.
            if self.github.branch_exists(e.owner, e.repo, branch):
                log.info("Branch %s already exists, treating as done", branch)
                self.idem.mark_done(e.owner, e.repo, e.number)
                return

            base = self.github.default_branch(e.owner, e.repo)
            base_sha = self.github.branch_sha(e.owner, e.repo, base)
            ctx = self.context_builder.build(e, base)

            try:
                plan = self.planner.generate(ctx)
            except (GuardrailViolation, InvalidPlanError, LlmError) as exc:
                log.warning("No PR for #%s: %s", e.number, exc)
                self.github.comment_on_issue(
                    e.owner, e.repo, e.number,
                    f"TicketToPR could not produce a safe change for this issue: {exc}")
                self.idem.release(e.owner, e.repo, e.number)  # re-labeling can retry
                return  # fail closed: no branch, no PR

            self.github.create_branch(e.owner, e.repo, branch, base_sha)
            for change in plan.changes:
                self.github.commit_file(e.owner, e.repo, branch, change.path, change.content,
                                        f"feat: update {change.path} (issue #{e.number})")

            changed = "\n".join(f"- `{c.path}`" for c in plan.changes)
            context_files = "\n".join(f"- `{p}`" for p in ctx.included_paths) or "- none"
            body = (
                f"Closes #{e.number}\n\n"
                "**AI-generated. Human review required before merging.**\n\n"
                f"**Summary**\n{plan.summary}\n\n"
                f"**Files changed**\n{changed}\n\n"
                f"**Context given to the model (~{ctx.estimated_tokens} tokens)**\n{context_files}\n"
            )
            pr_url = self.github.open_pull_request(e.owner, e.repo, branch, base,
                                                   f"AI: {e.title}", body)
            self.github.comment_on_issue(e.owner, e.repo, e.number,
                                         f"Opened PR for review: {pr_url}")
            self.idem.mark_done(e.owner, e.repo, e.number)
            log.info("PR opened: %s", pr_url)
        except Exception:
            log.exception("Failed processing issue #%s", e.number)
            self.idem.release(e.owner, e.repo, e.number)
