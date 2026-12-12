import os
from dataclasses import dataclass


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


@dataclass(frozen=True)
class Settings:
    github_token: str
    webhook_secret: str
    gemini_api_key: str
    gemini_model: str
    redis_url: str = "redis://localhost:6379/0"
    github_api: str = "https://api.github.com"
    trigger_label: str = "ai-pr"
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    llm_timeout_s: int = 60
    llm_max_attempts: int = 3
    ctx_max_files: int = 5
    ctx_max_tokens: int = 12000
    ctx_max_file_chars: int = 8000
    max_files_changed: int = 3
    max_content_chars: int = 20000


def load_settings() -> Settings:
    return Settings(
        github_token=_required("GITHUB_TOKEN"),
        webhook_secret=_required("GITHUB_WEBHOOK_SECRET"),
        gemini_api_key=_required("GEMINI_API_KEY"),
        gemini_model=_required("GEMINI_MODEL"),
        redis_url=os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
    )
