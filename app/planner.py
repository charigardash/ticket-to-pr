import logging

from app.context import CodeContext
from app.guardrails import Guardrails
from app.llm import LlmClient
from app.plan import CodeChangePlan, InvalidPlanError, parse_plan
from app.prompts import system_prompt, user_prompt

log = logging.getLogger(__name__)


class PlanGenerator:
    """
    prompt -> LLM -> parse -> guardrails.
    Malformed output gets a repair retry with the error fed back (no backoff needed: not a transient fault).
    Guardrail violations are NOT retried: fail closed.
    """

    MAX_FORMAT_ATTEMPTS = 2

    def __init__(self, llm: LlmClient, guardrails: Guardrails):
        self.llm = llm
        self.guardrails = guardrails

    def generate(self, ctx: CodeContext) -> CodeChangePlan:
        system = system_prompt(self.guardrails.max_files)
        user = user_prompt(ctx)
        last_error: InvalidPlanError | None = None
        for attempt in range(1, self.MAX_FORMAT_ATTEMPTS + 1):
            raw = self.llm.complete(system, user)
            try:
                plan = parse_plan(raw)
                self.guardrails.validate(plan)  # GuardrailViolation propagates
                return plan
            except InvalidPlanError as exc:
                last_error = exc
                log.warning("Bad model output (attempt %d/%d): %s",
                            attempt, self.MAX_FORMAT_ATTEMPTS, exc)
                user = (user_prompt(ctx) + f"\n\nYour previous output was invalid: {exc}. "
                        "Return ONLY a valid JSON object in the required schema.")
        raise last_error  # type: ignore[misc]
