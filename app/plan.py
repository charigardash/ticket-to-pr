from pydantic import BaseModel, ValidationError


class InvalidPlanError(Exception):
    pass


class FileChange(BaseModel):
    path: str
    content: str


class CodeChangePlan(BaseModel):
    summary: str = ""
    changes: list[FileChange]


def strip_fences(raw: str) -> str:
    """Models sometimes wrap JSON in markdown fences even when told not to."""
    s = raw.strip()
    if s.startswith("```"):
        newline = s.find("\n")
        if newline > 0:
            s = s[newline + 1:]
        if s.endswith("```"):
            s = s[:-3]
    return s.strip()


def parse_plan(raw: str) -> CodeChangePlan:
    """Never trust model output: parse strictly and validate the structure."""
    try:
        plan = CodeChangePlan.model_validate_json(strip_fences(raw))
    except ValidationError as exc:
        raise InvalidPlanError("Model output was not valid JSON in the expected schema") from exc
    if not plan.changes:
        raise InvalidPlanError("Model returned no changes")
    if any(not c.path.strip() for c in plan.changes):
        raise InvalidPlanError("A change is missing its path")
    return plan
