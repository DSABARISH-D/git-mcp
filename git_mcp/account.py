"""Public, account-wide GitHub reports. Repository sessions remain isolated."""

import asyncio
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

from .github import GitHub, GitHubError, PUBLIC_ACCOUNT, checked_sha, validate_repository

IST = timezone(timedelta(hours=5, minutes=30))
View = Literal["overview", "repositories", "languages", "stars", "activity", "commits", "issues", "pulls", "profile"]
Period = Literal["all", "today", "yesterday", "this week", "this month", "last 7 days", "last 30 days"]


class Entry(BaseModel):
    repository: str
    title: str
    detail: str = ""
    date: AwareDatetime | None = None
    url: str


class Report(BaseModel):
    account: str = PUBLIC_ACCOUNT
    source: Literal["github"] = "github"
    view: View
    summary: str
    total: int
    items: list[Entry] = Field(default_factory=list)
    note: str = ""
    next_page: int | None = None
    sections: list["Report"] = Field(default_factory=list)


def window(period: Period, now: datetime) -> tuple[datetime | None, datetime]:
    today = now.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "yesterday":
        return today - timedelta(days=1), today
    offsets = {"today": 0, "this week": today.weekday(), "this month": today.day - 1,
               "last 7 days": 6, "last 30 days": 29}
    return (None if period == "all" else today - timedelta(days=offsets[period])), now


def _when(period: Period) -> str:
    return "" if period == "all" else f" · {period} (IST)"


def _when_matches(item: Entry, bounds: tuple[datetime | None, datetime]) -> bool:
    start, end = bounds
    return start is None or (item.date is not None and start <= item.date < end)


def _root(name: str) -> str:
    return "https://github.com/" + validate_repository(name)


def _visible(repo: dict) -> bool:
    return repo["private"] is False and repo.get("visibility", "public") == "public"


async def _pages(github: GitHub, feed: str, **params) -> tuple[list[dict], str]:
    """Never follow a URL from a Link header. Only advance the numeric page."""
    rows = []
    seen = set()
    for page in range(1, 4):
        try:
            response = await github.account_page(feed, page=page, per_page=100, **params)
            batch = response.json()
            if not isinstance(batch, list):
                raise ValueError
            for item in batch:
                if item["id"] not in seen:
                    seen.add(item["id"])
                    rows.append(item)
        except (GitHubError, ValueError, KeyError, TypeError):
            if not rows:
                raise
            return rows, "Partial results. GitHub could not return every page."
        if "next" not in response.links:
            return rows, ""
    return rows, "Partial results. Only the first three GitHub pages were scanned."


def _slice(view: View, summary: str, rows: list[Entry], page: int, limit: int, note: str) -> Report:
    start = (page - 1) * limit
    return Report(view=view, summary=summary, total=len(rows), note=note,
                  items=rows[start:start + limit], next_page=page + 1 if start + limit < len(rows) else None)


async def _projects(github, view, period, bounds, page, limit, language):
    repos, note = await _pages(github, "repositories", type="owner", sort="pushed", direction="desc")
    rows = []
    languages = Counter()
    stars = 0
    for repo in repos:
        name = repo["full_name"]
        if not _visible(repo) or name.split("/")[0].casefold() != PUBLIC_ACCOUNT.casefold():
            continue
        lang = repo.get("language") or "Unspecified"
        if language and language.casefold() != lang.casefold():
            continue
        count = repo["stargazers_count"]
        meta = f"{lang} · {count} {'star' if count == 1 else 'stars'}" + (" · Fork" if repo["fork"] else "")
        if repo.get("archived"):
            meta += " · Archived"
        description = (repo.get("description") or "")[:200]
        item = Entry(repository=name, title=repo["name"], url=_root(name), date=repo.get("pushed_at"),
                     detail=meta + ("\n" + description if description else ""))
        if _when_matches(item, bounds):
            languages[lang] += 1
            stars += count
            rows.append((count, item))
    rows.sort(key=lambda pair: pair[0] if view == "stars" else
              (pair[1].date.timestamp() if pair[1].date else 0), reverse=True)
    label = "repository" if len(rows) == 1 else "repositories"
    qualifier = f"{language} " if language else ""
    suffix = " by latest push" + _when(period) if period != "all" else ""
    summary = f"{PUBLIC_ACCOUNT} owns {len(rows)} public {qualifier}{label}{suffix}."
    if view == "languages" or (view == "repositories" and not language):
        breakdown = ", ".join(f"{lang} ({count})" for lang, count in languages.most_common())
        if breakdown:
            summary += "\nPrimary languages by project count — " + breakdown + "."
    if view == "stars":
        summary += f" They have {stars} stars in total. The most starred appear first."
    return _slice(view, summary, [item for _, item in rows], page, limit, note)


def _event(event: dict) -> Entry:
    name, kind = event["repo"]["name"], event["type"]
    url = _root(name)
    data = event.get("payload") or {}
    action = data.get("action", "").capitalize()
    title = {
        "WatchEvent": "Starred a repository", "ForkEvent": "Forked a repository",
        "PublicEvent": "Made a repository public", "ReleaseEvent": "Published a release",
        "CommitCommentEvent": "Commented on a commit", "MemberEvent": "Updated collaborators",
    }.get(kind, kind.removesuffix("Event"))
    detail = ""
    if kind == "PushEvent":
        branch = (data.get("ref") or "").removeprefix("refs/heads/")
        title = "Pushed" + (f" to {branch}" if branch else " changes")
        if data.get("head") and data["head"].strip("0"):
            sha = checked_sha(data["head"])
            url += "/commit/" + sha
            detail = sha[:7]
    elif kind in ("CreateEvent", "DeleteEvent"):
        verb = "Created" if kind == "CreateEvent" else "Deleted"
        title = f"{verb} {data.get('ref_type', 'ref')} {data.get('ref') or ''}".strip()
    elif kind in ("IssuesEvent", "IssueCommentEvent", "PullRequestEvent",
                  "PullRequestReviewEvent", "PullRequestReviewCommentEvent"):
        issue = data.get("issue") or data.get("pull_request") or {}
        pr = kind.startswith("PullRequest") or "pull_request" in issue
        number = issue.get("number") or data.get("number")
        verb = "Commented on" if "Comment" in kind else "Reviewed" if "Review" in kind else action or "Updated"
        title = f"{verb} {'pull request' if pr else 'issue'}"
        if isinstance(number, int) and number > 0:
            title += f" #{number}"
            url += f"/{'pull' if pr else 'issues'}/{number}"
        detail = (issue.get("title") or "")[:200]
    return Entry(repository=name, title=title[:200], detail=detail, url=url, date=event["created_at"])


async def _activity(github, period, bounds, page, limit):
    events, warning = await _pages(github, "events")
    rows = []
    for event in events:
        if event["public"] is not True or event["actor"]["login"].casefold() != PUBLIC_ACCOUNT.casefold():
            continue
        item = _event(event)
        if _when_matches(item, bounds):
            rows.append(item)
    rows.sort(key=lambda item: item.date, reverse=True)
    counts = Counter(item.repository for item in rows)
    events_label = "event" if len(rows) == 1 else "events"
    repos_label = "repository" if len(counts) == 1 else "repositories"
    summary = (f"GitHub returned {len(rows)} public {events_label} by {PUBLIC_ACCOUNT} "
               f"across {len(counts)} {repos_label}{_when(period)}.")
    if counts:
        summary += "\nMost activity — " + ", ".join(f"{name} ({n})" for name, n in counts.most_common(3)) + "."
    note = "GitHub’s public activity feed covers recent events and can be delayed. Pushes may contain several commits."
    return _slice("activity", summary, rows, page, limit, (warning + " " + note).strip())


async def _search(github, view, period, bounds, page, limit, messages, state, owned):
    start, end = bounds
    commits = view == "commits"
    query = f"author:{PUBLIC_ACCOUNT}"
    if commits:
        label = "commits"
        note = "GitHub indexes commits on default branches. Recent commits may take time to appear."
    else:
        kind = "issue" if view == "issues" else "pr"
        label = "issues" if view == "issues" else "pull requests"
        if owned:
            query = f"user:{PUBLIC_ACCOUNT}"
        query += f" is:{kind} is:public"
        if state != "all":
            query += f" is:{state}"
            label = state + " " + label
        note = "Sorted by latest update."
    if start:
        def stamp(d):
            return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        field = "author-date" if commits else "created"
        query += f" {field}:{stamp(start)}..{stamp(end - timedelta(seconds=1))}"
    if page * limit > 1000:
        raise GitHubError("GitHub search allows up to 1,000 results. Try a shorter period.")
    response = await github.account_page("commits" if commits else "work", q=query,
                                         sort="author-date" if commits else "updated",
                                         order="desc", page=page, per_page=limit)
    result = response.json()
    total = result["total_count"]
    rows = []
    for record in result["items"][:limit]:
        if commits:
            repo = record["repository"]
            if not _visible(repo):
                continue
            name = repo["full_name"]
            commit = github._commit(record, messages)
            text = commit.message or commit.subject
            title, _, detail = text.partition("\n")
            if commit.message_truncated:
                detail += "\nMessage shortened. Open the commit for more."
            item = Entry(repository=name, date=record["commit"]["author"]["date"],
                         url=_root(name) + "/commit/" + commit.sha,
                         title=title, detail=detail.strip())
        else:
            name = record["repository_url"].removeprefix("https://api.github.com/repos/")
            number = int(record["number"])
            path = "issues" if view == "issues" else "pull"
            item = Entry(repository=name, title=f"#{number} {record['title'][:250]}",
                         url=_root(name) + f"/{path}/{number}", date=record["updated_at"],
                         detail=record["state"].capitalize() + (" · Draft" if record.get("draft") else ""))
        rows.append(item)
    who = f"in {PUBLIC_ACCOUNT}’s repositories" if owned and not commits else f"authored by {PUBLIC_ACCOUNT}"
    if total == 1:
        label = label.removesuffix("s")
    if not commits and start:
        note = "Filtered by creation date. " + note
    summary = f"GitHub found {total} public {label} {who}{_when(period)}."
    if result.get("incomplete_results"):
        note += " GitHub marked this search incomplete."
    if total > 1000:
        note += " GitHub limits pagination to the first 1,000 matches."
    more = page * limit < total and (page + 1) * limit <= 1000 and bool(result["items"])
    return Report(view=view, summary=summary, total=total, items=rows, note=note,
                  next_page=page + 1 if more else None)


async def report(github: GitHub, view: View, *, period: Period = "all", page: int = 1,
                 limit: int = 8, language: str | None = None, messages: bool = False,
                 state: str = "open", owned: bool = False) -> Report:
    bounds = window(period, datetime.now(timezone.utc))
    try:
        if view == "overview":
            parts = ("repositories", "commits", "activity")
            results = await asyncio.gather(*(
                report(github, part, period=period, limit=3) for part in parts
            ), return_exceptions=True)
            sections = [r for r in results if isinstance(r, Report)]
            missing = [part for part, r in zip(parts, results) if not isinstance(r, Report)]
            if not sections:
                raise GitHubError("GitHub could not return the public overview. Try again later.")
            return Report(view=view, total=len(sections), sections=sections,
                          summary=f"Public GitHub activity for {PUBLIC_ACCOUNT}{_when(period)}",
                          note="Partial overview. Unavailable — " + ", ".join(missing) if missing else "")
        if view == "profile":
            profile = (await github.account_page("profile")).json()
            if profile["login"].casefold() != PUBLIC_ACCOUNT.casefold():
                raise ValueError
            summary = (f"{PUBLIC_ACCOUNT} has {profile['public_repos']} public repositories and "
                       f"{profile['followers']} followers, and follows {profile['following']} accounts.")
            return Report(view=view, total=profile["public_repos"], summary=summary)
        if view in {"repositories", "languages", "stars"}:
            return await _projects(github, view, period, bounds, page, limit, language)
        if view == "activity":
            return await _activity(github, period, bounds, page, limit)
        return await _search(github, view, period, bounds, page, limit, messages, state, owned)
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        raise GitHubError("GitHub returned invalid account data. Try again later.") from None
