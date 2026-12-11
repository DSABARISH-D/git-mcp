"""Small, explicit contracts for the structured results sent to MCP clients."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class RepositoryResult(BaseModel):
    repository: str
    source: Literal["github", "demo"]


class RepositoryOverview(RepositoryResult):
    url: str
    description: str | None
    default_branch: str
    visibility: str
    language: str | None
    stars: int
    forks: int
    pushed_at: datetime | None


class Commit(BaseModel):
    sha: str
    subject: str
    author: str
    committed_at: datetime | None
    url: str


class CommitPage(RepositoryResult):
    ref: str | None
    page: int
    next_page: int | None
    commits: list[Commit]
