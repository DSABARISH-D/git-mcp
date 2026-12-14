"""GitHub network boundary for repository tools and anonymous public account reports."""

import re
import time
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

import httpx

from .models import (
    Commit,
    CommitPage,
    Issue,
    IssuePage,
    PullRequest,
    PullRequestPage,
    RepositoryOverview,
)

DEFAULT_REPOSITORY = "DSABARISH-D/git-mcp"
PUBLIC_ACCOUNT = DEFAULT_REPOSITORY.split("/")[0]
API_VERSION = "2026-03-10"
MAX_MESSAGE_CHARS = 2000


class GitHubError(Exception):
    """A short error suitable for the client, without HTTP bodies or credentials."""


class NotFound(GitHubError):
    """GitHub could not find or disclose the requested object."""


@dataclass(frozen=True)
class History:
    head: str | None
    count: int | None
    tree: str | None = None


class PublicReads:
    """Short-lived public API responses. Never store questions, credentials or failures."""

    def __init__(self):
        self.entries: dict[str, tuple[float, httpx.Response]] = {}

    def get(self, key: str) -> httpx.Response | None:
        if key in self.entries:
            expires, response = self.entries[key]
            if expires > time.monotonic():
                return response
            del self.entries[key]
        return None

    def save(self, key: str, response: httpx.Response):
        if len(response.content) <= 400_000:
            if len(self.entries) >= 48:
                self.entries.pop(next(iter(self.entries)))
            self.entries[key] = time.monotonic() + 45, response


def checked_sha(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value):
        raise ValueError("Invalid Git object SHA.")
    return value


def validate_repository(name: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_.-]{1,100}", name):
        raise ValueError("Set GIT_MCP_REPO to owner/repository, e.g. DSABARISH-D/git-mcp.")
    if name.split("/")[1] in {".", ".."}:
        raise ValueError("A repository name cannot be a path segment of '.' or '..'.")
    return name


@asynccontextmanager
async def connect(
    repository: str = DEFAULT_REPOSITORY,
    token: str | None = None,
    *,
    demo: bool = False,
    transport: httpx.AsyncBaseTransport | None = None, cache: PublicReads | None = None,
) -> AsyncIterator["GitHub"]:
    """Use one connection pool per server process. Demo mode always stays offline."""
    if demo:
        from .fixtures import DEMO_REPO, demo_response

        repository, token = DEMO_REPO, None
        transport = httpx.MockTransport(demo_response)

    validate_repository(repository)
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": API_VERSION,
        "User-Agent": "git-mcp-brief",
    }
    if token:
        if not re.fullmatch(r"[!-~]+", token):
            raise ValueError("GIT_MCP_TOKEN contains invalid characters.")
        headers["Authorization"] = f"Bearer {token}"

    async with httpx.AsyncClient(
        headers=headers,
        timeout=10.0,
        follow_redirects=False,
        transport=transport,
    ) as client:
        github = GitHub(repository, client, "demo" if demo else "github")
        github.cache = cache if not demo and not token else None
        yield github


class GitHub:
    def __init__(
        self, repository: str, client: httpx.AsyncClient, source: Literal["github", "demo"]
    ) -> None:
        self.repository = repository
        self.source = source
        self.client = client
        self.base_url = f"https://api.github.com/repos/{repository}"
        self.cache: PublicReads | None = None

    async def _get(self, path: str, **params: str | int) -> httpx.Response:
        return await self._request(self.base_url, path, **params)

    async def account_page(self, feed: str, **params: str | int) -> httpx.Response:
        """The account chat may only read these public endpoints without credentials."""
        if self.source != "github" or "authorization" in self.client.headers:
            raise GitHubError("Account queries require an anonymous public connection.")
        paths = {
            "profile": f"/users/{PUBLIC_ACCOUNT}",
            "repositories": f"/users/{PUBLIC_ACCOUNT}/repos",
            "events": f"/users/{PUBLIC_ACCOUNT}/events/public",
            "commits": "/search/commits",
            "work": "/search/issues",
        }
        return await self._request("https://api.github.com", paths[feed], **params)

    async def _request(self, base: str, path: str, **params: str | int) -> httpx.Response:
        # Restrict shared entries to anonymous, reusable public project data.
        cache = self.cache if (
            "authorization" not in self.client.headers and (
                path == f"/users/{PUBLIC_ACCOUNT}/repos" or
                (self.repository.startswith(PUBLIC_ACCOUNT + "/") and
                 (path in {"", "/commits", "/readme", "/languages"} or
                  path.startswith(("/git/trees/", "/git/blobs/"))) and
                 not {"since", "until"}.intersection(params))
            )
        ) else None
        key = str(httpx.URL(base + path, params=params))
        if cache and (cached := cache.get(key)) is not None:
            return cached
        # Paths come from fixed endpoints. Query values are encoded by httpx.
        try:
            response = await self.client.get(base + path, params=params)
        except httpx.TimeoutException:
            raise GitHubError("GitHub timed out. Try again later.") from None
        except httpx.RequestError:
            raise GitHubError("Could not reach GitHub. Check your connection.") from None

        status = response.status_code
        if status == 200:
            if cache:
                cache.save(key, response)
            return response
        limited = (
            response.headers.get("x-ratelimit-remaining") == "0"
            or "retry-after" in response.headers
        )
        if status == 429 or (status == 403 and limited):
            raise GitHubError("GitHub rate limit reached. Wait before trying again.")
        if status == 409 and path == "/commits":
            try:
                if response.json().get("message") == "Git Repository is empty.":
                    return httpx.Response(200, json=[])
            except (ValueError, AttributeError):
                pass
        messages = {
            401: "GitHub rejected the token. Check GIT_MCP_TOKEN.",
            403: "GitHub denied access. Check repository permissions.",
            404: "Repository, ref or object not found, or access denied.",
            422: "GitHub could not resolve the requested ref or parameters.",
        }
        if status == 404:
            raise NotFound(messages[404])
        if response.is_redirect:
            raise GitHubError("Repository moved. Update GIT_MCP_REPO to the current name.")
        raise GitHubError(messages.get(status, f"GitHub returned HTTP {status}."))

    async def overview(self) -> RepositoryOverview:
        response = await self._get("")
        try:
            data = response.json()
            return RepositoryOverview(
                repository=self.repository,
                source=self.source,
                url=f"https://github.com/{self.repository}",
                description=data.get("description"),
                default_branch=data["default_branch"],
                visibility=data["visibility"],
                language=data.get("language"),
                stars=data["stargazers_count"],
                forks=data["forks_count"],
                pushed_at=data.get("pushed_at"),
            )
        except (ValueError, KeyError, TypeError, AttributeError):
            raise GitHubError("GitHub returned invalid repository data.") from None

    async def _list_page(
        self, endpoint: Literal["/commits", "/issues", "/pulls"], limit: int, page: int,
        **filters: str,
    ) -> tuple[list[dict], int | None]:
        response = await self._get(endpoint, per_page=limit, page=page, **filters)
        try:
            data = response.json()
            if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
                raise ValueError
            return data[:limit], page + 1 if "next" in response.links else None
        except (ValueError, TypeError):
            resource = {"/commits": "commit", "/issues": "issue", "/pulls": "pull request"}[endpoint]
            raise GitHubError(f"GitHub returned invalid {resource} data.") from None

    async def _commit_list(
        self, ref: str | None, limit: int, page: int, *,
        since: str | None = None, until: str | None = None,
    ) -> tuple[list[dict], int | None]:
        filters = {"sha": ref} if ref is not None else {}
        if since is not None:
            filters["since"] = since
        if until is not None:
            filters["until"] = until
        return await self._list_page("/commits", limit, page, **filters)

    async def recent_commits(
        self, ref: str | None, limit: int, page: int, *,
        since: str | None = None, until: str | None = None,
        include_messages: bool = False,
    ) -> CommitPage:
        data, next_page = await self._commit_list(ref, limit, page, since=since, until=until)
        try:
            return CommitPage(
                repository=self.repository,
                source=self.source,
                ref=ref,
                page=page,
                next_page=next_page,
                commits=[self._commit(item, include_messages) for item in data],
            )
        except (ValueError, KeyError, TypeError, AttributeError):
            raise GitHubError("GitHub returned invalid commit data.") from None

    def _commit(self, item: dict, include_messages: bool = False) -> Commit:
        details = item["commit"]
        message = details["message"]
        author = details.get("author") or {}
        login = (item.get("author") or {}).get("login")
        sha = checked_sha(item["sha"])
        return Commit(
            sha=sha,
            subject=message.partition("\n")[0].strip()[:200],
            message=message[:MAX_MESSAGE_CHARS] if include_messages else None,
            message_truncated=include_messages and len(message) > MAX_MESSAGE_CHARS,
            author=login or author.get("name") or "Unknown",
            committed_at=(details.get("committer") or {}).get("date"),
            url=f"https://github.com/{self.repository}/commit/{sha}",
        )

    def _triage_fields(self, item: dict, route: Literal["issues", "pull"]) -> dict:
        labels = item["labels"]
        if not isinstance(labels, list):
            raise ValueError("Invalid label list")
        return {
            "number": item["number"],
            "title": item["title"],
            "labels": [label if isinstance(label, str) else label["name"] for label in labels],
            "updated_at": item["updated_at"],
            "url": f"https://github.com/{self.repository}/{route}/{item['number']}",
        }

    async def list_open_issues(self, limit: int, page: int) -> IssuePage:
        rows, next_page = await self._list_page(
            "/issues", limit, page, state="open", sort="updated", direction="desc"
        )
        try:
            # Filter each GitHub page locally. A page of only PRs can still have a next page.
            issues = [
                Issue(**self._triage_fields(row, "issues"))
                for row in rows
                if "pull_request" not in row and row["state"] == "open"
            ]
            return IssuePage(
                repository=self.repository, source=self.source, page=page,
                next_page=next_page, issues=issues,
            )
        except (KeyError, TypeError, ValueError):
            raise GitHubError("GitHub returned invalid issue data.") from None

    async def list_open_pull_requests(self, limit: int, page: int) -> PullRequestPage:
        rows, next_page = await self._list_page(
            "/pulls", limit, page, state="open", sort="updated", direction="desc"
        )
        try:
            pulls = [
                PullRequest(**self._triage_fields(row, "pull"), draft=row.get("draft"))
                for row in rows
                if row["state"] == "open"
            ]
            return PullRequestPage(
                repository=self.repository, source=self.source, page=page,
                next_page=next_page, pull_requests=pulls,
            )
        except (KeyError, TypeError, ValueError):
            raise GitHubError("GitHub returned invalid pull request data.") from None

    async def history(self, ref: str | None, **filters: str) -> History:
        """One item per page makes the last page number the exact count."""
        if ref:
            filters["sha"] = ref
        first = await self._get("/commits", per_page=1, page=1, **filters)
        try:
            rows = first.json()
            if not isinstance(rows, list) or len(rows) > 1:
                raise ValueError
            if not rows:
                return History(None, 0)
            head = checked_sha(rows[0]["sha"])
            tree = rows[0].get("commit", {}).get("tree", {}).get("sha")
            links = first.links
            if "last" in links:
                # Inspect pagination only. Never request a URL supplied in a header.
                url = urlsplit(links["last"]["url"])
                params = parse_qs(url.query)
                if (url.scheme != "https" or url.netloc != "api.github.com"
                        or (url.path != first.request.url.path and
                            not re.fullmatch(r"/repositories/[0-9]+/commits", url.path))
                        or params.get("per_page") != ["1"]
                        or len(params.get("page", [])) != 1):
                    return History(head, None, tree)
                last = params["page"][0]
                return History(head, int(last) if re.fullmatch(r"[1-9][0-9]{0,9}", last) else None, tree)
            if "next" not in links:
                return History(head, 1, tree)
            # Some endpoints omit the last link. Pin a bounded scan to this revision.
            filters["sha"] = head
            total = 0
            for page in range(1, 4):
                batch, more = await self._list_page("/commits", 100, page, **filters)
                if not batch or (page == 1 and batch[0]["sha"] != head):
                    return History(head, None, tree)
                total += len(batch)
                if not more:
                    return History(head, total, tree)
            return History(head, None, tree)
        except (ValueError, KeyError, TypeError, AttributeError):
            raise GitHubError("GitHub returned invalid commit history.") from None

    async def readme(self, sha: str) -> dict:
        response = await self._get("/readme", ref=checked_sha(sha))
        try:
            data = response.json()
            if isinstance(data, dict) and data.get("type") == "file":
                return data
        except ValueError:
            pass
        raise GitHubError("GitHub did not return a regular README file.")

    async def languages(self) -> list[str]:
        try:
            data = (await self._get("/languages")).json()
            if isinstance(data, dict) and all(type(size) is int and size >= 0 for size in data.values()):
                return sorted(data, key=data.get, reverse=True)[:12]
        except ValueError:
            pass
        raise GitHubError("GitHub returned invalid language data.")

    async def resolve_ref(self, ref: str | None) -> tuple[str, str]:
        """Resolve once so a moving branch cannot mix data from different commits."""
        commits, _ = await self._commit_list(ref, 1, 1)
        if not commits:
            raise GitHubError("No commits to browse at this ref.")
        head = commits[0]
        try:
            return checked_sha(head["sha"]), checked_sha(head["commit"]["tree"]["sha"])
        except (ValueError, KeyError, TypeError):
            raise GitHubError("GitHub returned invalid commit data.") from None

    async def compare_commits(self, base_sha: str, head_sha: str) -> dict:
        """The first page has the file list. Limit the unused commit history to one entry."""
        try:
            pair = f"{checked_sha(base_sha)}...{checked_sha(head_sha)}"
            response = await self._get(f"/compare/{pair}", page=1, per_page=1)
            data = response.json()
            if data["base_commit"]["sha"] != base_sha:
                raise ValueError
            return data
        except (ValueError, KeyError, TypeError):
            raise GitHubError("GitHub returned invalid comparison data.") from None

    async def git_object(self, kind: Literal["trees", "blobs"], sha: str) -> dict:
        """Only a validated object ID goes into the URL, never a user-supplied path."""
        try:
            response = await self._get(f"/git/{kind}/{checked_sha(sha)}")
            obj = response.json()
            if isinstance(obj, dict) and obj.get("sha") == sha:
                return obj
        except ValueError:
            pass
        raise GitHubError("GitHub returned an invalid or mismatched Git object.")
