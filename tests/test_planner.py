import pytest

from app.context import CodeContext
from app.guardrails import GuardrailViolation, Guardrails
from app.plan import InvalidPlanError
from app.planner import PlanGenerator

GOOD = '{"summary":"s","changes":[{"path":"a.py","content":"x"}]}'
CTX = CodeContext(prompt="## Issue", included_paths=[], estimated_tokens=1)


class FakeLlm:
    def __init__(self, *outputs):
        self.outputs = list(outputs)
        self.user_prompts = []

    def complete(self, system, user):
        self.user_prompts.append(user)
        return self.outputs.pop(0)


def make(llm):
    return PlanGenerator(llm, Guardrails(max_files=2, max_content_chars=100))


def test_repairs_malformed_output_and_feeds_error_back():
    llm = FakeLlm("not json", GOOD)
    plan = make(llm).generate(CTX)
    assert plan.changes[0].path == "a.py"
    assert "previous output was invalid" in llm.user_prompts[1]


def test_gives_up_after_max_format_attempts():
    llm = FakeLlm("bad", "still bad")
    with pytest.raises(InvalidPlanError):
        make(llm).generate(CTX)


def test_guardrail_violation_is_not_retried():
    bad = '{"summary":"s","changes":[{"path":".github/workflows/ci.yml","content":"x"}]}'
    llm = FakeLlm(bad, GOOD)
    with pytest.raises(GuardrailViolation):
        make(llm).generate(CTX)
    assert len(llm.user_prompts) == 1  # no second LLM call
