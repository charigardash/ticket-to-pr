import pytest

from app.plan import InvalidPlanError, parse_plan

GOOD = '{"summary":"s","changes":[{"path":"a.py","content":"x"}]}'


def test_parses_plain_json():
    assert parse_plan(GOOD).changes[0].path == "a.py"


def test_parses_json_wrapped_in_fences():
    assert len(parse_plan(f"```json\n{GOOD}\n```").changes) == 1


@pytest.mark.parametrize("raw", [
    "not json at all",
    '{"summary":"s","changes":[]}',
    '{"summary":"s","changes":[{"content":"x"}]}',
    '{"summary":"s","changes":[{"path":"  ","content":"x"}]}',
])
def test_rejects_bad_output(raw):
    with pytest.raises(InvalidPlanError):
        parse_plan(raw)
