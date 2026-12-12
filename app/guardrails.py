from app.plan import CodeChangePlan

ALLOWED_EXTENSIONS = {
    "java", "kt", "py", "js", "ts", "tsx", "jsx", "go", "rb", "rs", "cs", "php",
    "html", "css", "sql", "yml", "yaml", "json", "xml", "properties", "md", "toml",
}
BLOCKED_PREFIXES = (".git/", ".github/")


class GuardrailViolation(Exception):
    pass


def check_path(path: str) -> None:
    p = path.lower()
    if p.startswith("/") or "\\" in p or ".." in p or "\0" in p:
        raise GuardrailViolation(f"Unsafe path: {path}")
    if any(p.startswith(prefix) for prefix in BLOCKED_PREFIXES):
        raise GuardrailViolation(f"Blocked location: {path}")
    name = p.rsplit("/", 1)[-1]
    if name.startswith(".env") or "id_rsa" in name or "secret" in name:
        raise GuardrailViolation(f"Blocked file: {path}")
    if "." not in name[1:] or name.rsplit(".", 1)[-1] not in ALLOWED_EXTENSIONS:
        raise GuardrailViolation(f"File type not allowed: {path}")


class Guardrails:
    """
    Limits the blast radius of wrong or malicious model output (e.g. prompt injection in an issue).
    Even if the model is tricked, it cannot touch CI, secrets, or paths outside the repo,
    and a human still reviews the PR.
    """

    def __init__(self, max_files: int, max_content_chars: int):
        self.max_files = max_files
        self.max_content_chars = max_content_chars

    def validate(self, plan: CodeChangePlan) -> None:
        if len(plan.changes) > self.max_files:
            raise GuardrailViolation(
                f"Too many files changed: {len(plan.changes)} (max {self.max_files})")
        seen: set[str] = set()
        for change in plan.changes:
            check_path(change.path)
            if change.path in seen:
                raise GuardrailViolation(f"Duplicate path: {change.path}")
            seen.add(change.path)
            if len(change.content) > self.max_content_chars:
                raise GuardrailViolation(f"File too large: {change.path}")
