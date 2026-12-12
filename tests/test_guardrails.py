import pytest

from app.guardrails import GuardrailViolation, Guardrails
from app.plan import CodeChangePlan, FileChange

G = Guardrails(max_files=2, max_content_chars=100)


def plan(*changes):
    return CodeChangePlan(summary="s", changes=[FileChange(path=p, content=c) for p, c in changes])


def test_allows_normal_change():
    G.validate(plan(("src/foo.py", "print(1)")))


@pytest.mark.parametrize("path", [
    "../etc/passwd.md", ".github/workflows/ci.yml", "config/.env.json",
    "run.sh", "/abs/path.py", "a\\b.py", "keys/id_rsa.md", "db_secret.yml",
])
def test_blocks_unsafe_paths(path):
    with pytest.raises(GuardrailViolation):
        G.validate(plan((path, "x")))


def test_blocks_too_many_files():
    with pytest.raises(GuardrailViolation):
        G.validate(plan(("a.py", "x"), ("b.py", "x"), ("c.py", "x")))


def test_blocks_oversized_content():
    with pytest.raises(GuardrailViolation):
        G.validate(plan(("a.py", "x" * 101)))


def test_blocks_duplicate_paths():
    with pytest.raises(GuardrailViolation):
        G.validate(plan(("a.py", "x"), ("a.py", "y")))
