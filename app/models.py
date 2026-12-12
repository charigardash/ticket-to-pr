from dataclasses import dataclass


@dataclass(frozen=True)
class IssueEvent:
    owner: str
    repo: str
    number: int
    title: str
    body: str
