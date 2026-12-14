"""Small, explicit contracts for the structured results sent to MCP clients."""

from datetime import datetime
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import AwareDatetime, BaseModel, Field, StrictBool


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
    message: str | None = None
    message_truncated: bool = False


class RepositoryPage(RepositoryResult):
    page: int
    next_page: int | None


class CommitPage(RepositoryPage):
    ref: str | None
    commits: list[Commit]


class Issue(BaseModel):
    number: Annotated[int, Field(gt=0, strict=True)]
    title: str
    labels: list[str]
    updated_at: AwareDatetime
    url: str


class PullRequest(Issue):
    draft: StrictBool | None


class IssuePage(RepositoryPage):
    issues: list[Issue]


class PullRequestPage(RepositoryPage):
    pull_requests: list[PullRequest]


Item = TypeVar("Item", Commit, Issue, PullRequest)


class BriefingSection(BaseModel, Generic[Item]):
    status: Literal["ok", "empty", "partial", "unavailable"]
    items: list[Item]
    note: str | None = None


class ProjectBriefing(RepositoryResult):
    since: AwareDatetime
    until: AwareDatetime
    ref: str | None
    commits: BriefingSection[Commit]
    issues: BriefingSection[Issue]
    pull_requests: BriefingSection[PullRequest]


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


Count = Annotated[int, Field(ge=0, strict=True)]


class FileChange(BaseModel):
    path: str = Field(min_length=1)
    previous_path: str | None
    status: Literal["added", "removed", "modified", "renamed", "copied", "changed", "unchanged"]
    additions: Count | None
    deletions: Count | None
    likely_test: bool


class ChangeTotals(BaseModel):
    file_count: Count
    additions: Count | None
    deletions: Count | None
    renames: Count
    likely_tests: Count


class DirectoryChanges(BaseModel):
    directory: str
    totals: ChangeTotals
    files: list[FileChange]


class ChangeMap(RepositoryResult):
    base: str
    head: str
    base_sha: str
    head_sha: str
    merge_base_sha: str
    url: str
    status: Literal["ahead", "behind", "diverged", "identical"]
    ahead_by: Count
    behind_by: Count
    partial: bool
    partial_reasons: list[str]
    totals: ChangeTotals
    directories: list[DirectoryChanges]
