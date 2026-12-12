import logging
import re
from dataclasses import dataclass, field

from app.models import IssueEvent

log = logging.getLogger(__name__)

STOP_WORDS = {
    "the", "and", "for", "with", "this", "that", "from", "should", "when", "then",
    "not", "are", "can", "please", "need", "want", "make", "add", "fix", "use",
    "has", "have", "will", "into", "also", "but", "its", "our", "any", "all",
}
CODE_EXTENSIONS = {
    "java", "kt", "py", "js", "ts", "tsx", "jsx", "go", "rb", "rs", "cs", "php",
    "html", "css", "sql", "yml", "yaml", "json", "xml", "properties", "md", "toml",
}
SKIPPED_DIRS = ("node_modules/", "target/", "build/", "dist/", ".git/", ".idea/",
                "vendor/", "__pycache__/", ".venv/", "ai-demo/")
OVERVIEW_FILES = ("README.md", "pom.xml", "build.gradle", "package.json",
                  "requirements.txt", "pyproject.toml")

CHARS_PER_TOKEN = 4  # rough estimate, good enough for budgeting
MAX_ISSUE_CHARS = 4000
MAX_OVERVIEW_CHARS = 1500
MIN_TOKENS_TO_BOTHER = 200


@dataclass
class CodeContext:
    prompt: str
    included_paths: list[str] = field(default_factory=list)
    estimated_tokens: int = 0


def extract_keywords(text: str | None) -> list[str]:
    """Issue text -> search keywords. Simple on purpose: easy to explain and defend."""
    if not text:
        return []
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)  # PaymentService -> Payment Service
    seen: dict[str, None] = {}
    for token in re.split(r"[^a-z0-9]+", spaced.lower()):
        if len(token) >= 3 and token not in STOP_WORDS:
            seen.setdefault(token)
    return list(seen)


def _is_eligible(path: str) -> bool:
    if any(path.startswith(d) or f"/{d}" in path for d in SKIPPED_DIRS):
        return False
    name = path.rsplit("/", 1)[-1]
    return "." in name[1:] and name.rsplit(".", 1)[-1].lower() in CODE_EXTENSIONS


def rank_paths(all_paths: list[str], keywords: list[str], limit: int) -> list[str]:
    """Pure function (no network), so it is easy to unit test."""
    scored: list[tuple[int, int, str]] = []
    for path in all_paths:
        if not _is_eligible(path):
            continue
        lower = path.lower()
        file_name = lower.rsplit("/", 1)[-1]
        score = 0
        for kw in keywords:
            if kw in file_name:
                score += 3  # filename match is a strong signal
            elif kw in lower:
                score += 1  # directory match is weaker
        if score > 0:
            scored.append((-score, len(path), path))
    scored.sort()
    return [p for _, _, p in scored[:limit]]


def _truncate(text: str | None, max_chars: int) -> str:
    if not text or max_chars <= 0:
        return ""
    return text if len(text) <= max_chars else text[:max_chars] + "\n...[truncated]"


class ContextBuilder:
    """issue + overview files + the repo files most relevant to the issue, trimmed to a token budget."""

    def __init__(self, github, max_files: int, max_tokens: int, max_file_chars: int):
        self.github = github
        self.max_files = max_files
        self.budget_chars = max_tokens * CHARS_PER_TOKEN
        self.max_file_chars = max_file_chars

    def build(self, issue: IssueEvent, ref: str) -> CodeContext:
        all_paths = self.github.list_files(issue.owner, issue.repo, ref)
        keywords = extract_keywords(f"{issue.title} {issue.body}")
        log.info("Keywords for #%s: %s", issue.number, keywords)

        parts = [f"## Issue #{issue.number}: {issue.title}\n{_truncate(issue.body, MAX_ISSUE_CHARS)}\n\n"]
        included: list[str] = []

        def used() -> int:
            return sum(len(p) for p in parts)

        def remaining() -> int:
            return self.budget_chars - used()

        def add_file(path: str, max_chars: int) -> None:
            try:
                content = self.github.read_file(issue.owner, issue.repo, path, ref)
            except Exception as exc:  # unreadable file: skip, never fail the whole run
                log.warning("Skipping %s: %s", path, exc)
                return
            allowed = min(max_chars, remaining() - 100)
            parts.append(f"### {path}\n```\n{_truncate(content, allowed)}\n```\n")
            included.append(path)

        enough = MIN_TOKENS_TO_BOTHER * CHARS_PER_TOKEN
        parts.append("## Project overview files\n")
        for name in OVERVIEW_FILES:
            if name in all_paths and remaining() > enough:
                add_file(name, MAX_OVERVIEW_CHARS)

        parts.append("\n## Relevant files\n")
        for path in rank_paths(all_paths, keywords, self.max_files):
            if path in included:
                continue
            if remaining() < enough:
                break
            add_file(path, self.max_file_chars)

        prompt = "".join(parts)
        tokens = len(prompt) // CHARS_PER_TOKEN
        log.info("Context built: %d files, ~%d tokens", len(included), tokens)
        return CodeContext(prompt, included, tokens)
