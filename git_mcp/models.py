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


class DirectoryEntry(BaseModel):
    path: str
    kind: Literal["file", "directory", "symlink", "submodule"]
    sha: str
    size_bytes: int | None


class Snapshot(RepositoryResult):
    ref: str | None
    commit_sha: str
    path: str
    sha: str
    url: str
    truncated: bool


class DirectoryListing(Snapshot):
    entries: list[DirectoryEntry]
    next_offset: int | None
    github_truncated: bool


class FilePreview(Snapshot):
    size_bytes: int
    text: str
