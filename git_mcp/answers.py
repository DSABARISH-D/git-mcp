"""Grounded project answers for MCP clients and the web conversation."""

import asyncio
from datetime import datetime, timedelta, timezone
import re
from urllib.parse import quote

from pydantic import BaseModel, Field

from . import contents, evidence
from .account import window
from .github import GitHub, GitHubError, History, NotFound, PUBLIC_ACCOUNT, checked_sha
from .models import RepositoryOverview, RepositoryResult
from .questions import period_for

PAGE = 5000
COUNT = re.compile(r"\b(?:how many|number of|count|total|amount of|quantity of|how often)\b", re.I)
COMMITS = re.compile(r"\b(?:commits?|committed|committing)\b", re.I)
README = re.compile(r"\bread[ _-]?me(?:\.(?:md|rst|txt|markdown))?\b", re.I)
STACK = re.compile(r"\b(?:stack|technologies|tech|languages?|frameworks?|dependencies|"
                   r"built (?:with|using|in)|backend|frontend|libraries)\b", re.I)


class Source(BaseModel):
    label: str
    url: str
    text: str = ""


class Answer(RepositoryResult):
    summary: str
    url: str
    ref: str | None = None
    commit_sha: str | None = None
    commit_count: int | None = None
    sources: list[Source] = Field(default_factory=list)
    note: str = ""
    readme: str | None = None
    next_offset: int | None = None


def count_question(question: str) -> bool:
    return bool(COUNT.search(question) and COMMITS.search(question))


def wants_file(question: str) -> bool:
    if README.search(question) and re.search(
            r"\b(?:show|display|print|fetch|download|contents? of|what is in|what's in|"
            r"what is (?:the |its |your |my )?read[ _-]?me)\b", question, re.I):
        return True
    return bool(README.search(question) and not re.search(
        r"\b(?:summari[sz]e|summary|explain|describe|according|based|why|how (?:do|does|to)|"
        r"what (?:does|is|are)|which|where|who)\b", question, re.I))


def _history_filters(question: str) -> tuple[dict, str]:
    filters, label = {}, ""
    if re.search(r"\b(?:my|his|her|your|sabarish(?:'s)?|dsabarish-d(?:'s)?) (?:own |total )?commits?\b"
                 r"|\b(?:did|has|have) (?:i|he|she|you|sabarish|dsabarish-d)\b"
                 r"|\bby (?:me|him|her|you|sabarish|dsabarish-d)\b", question, re.I):
        filters["author"] = PUBLIC_ACCOUNT
        label = " by " + PUBLIC_ACCOUNT
    period = period_for(question.casefold())
    if period:
        start, end = window(period, datetime.now(timezone.utc))
        def stamp(value):
            return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        filters["since"] = stamp(start)
        filters["until"] = stamp(end - timedelta(seconds=1))
        label += f" · {period} (IST)"
    return filters, label


def _document(data: dict) -> tuple[str, str]:
    try:
        size, path = data["size"], data["path"]
        checked_sha(data["sha"])
        if (type(size) is not int or size < 0 or not isinstance(path, str)
                or not re.fullmatch(r"(?:(?:\.github|docs)/)?readme(?:\.[a-z0-9_-]+)*", path, re.I)
                or "target" in data or "submodule_git_url" in data):
            raise ValueError
        if size > contents.MAX_FILE_BYTES:
            raise GitHubError("The README exceeds the 256 KiB reading limit.")
        return path, contents._decode(data, size)
    except (ValueError, TypeError, KeyError, AttributeError):
        raise GitHubError("GitHub returned an invalid README.") from None


async def _root_files(github: GitHub, history: History, question: str, stack: bool) -> list[Source]:
    """On demand, inspect up to three manifests or two small root documents at this SHA."""
    if not history.tree:
        return []
    try:
        root = await contents._read_tree(github, checked_sha(history.tree), "")
    except (GitHubError, ValueError):
        return []
    if stack:
        names = ["pyproject.toml", "package.json", "requirements.txt"]
    else:
        names = [name for name in root.entries
                 if re.fullmatch(r"(?:architecture|roadmap|design|overview|contributing|features|setup)\.md", name, re.I)]
        names.sort(key=lambda name: not bool(evidence.terms(name) & evidence.terms(question)))
        names = names[:2]

    async def read(name: str) -> Source | None:
        entry = root.entries.get(name)
        if not entry or entry.kind != "file" or not entry.size_bytes or entry.size_bytes > 64_000:
            return None
        try:
            obj = await github.git_object("blobs", entry.sha)
            text = contents._decode(obj, entry.size_bytes)
            url = f"https://github.com/{github.repository}/blob/{history.head}/{name}"
            if stack:
                packages = evidence.packages(name, text)
                if packages:
                    return Source(label=name, url=url,
                                  text="Declared dependencies include " + ", ".join(packages) + ".")
            else:
                for item in evidence.rank(question, evidence.passages(text), 1):
                    return Source(label=f"{name} · line {item.line}", url=f"{url}#L{item.line}", text=item.text)
        except (GitHubError, TypeError, ValueError, AttributeError, RecursionError):
            pass
        return None

    matches = await asyncio.gather(*(read(name) for name in names))
    return [item for item in matches if item]


def _is_overview(question: str) -> bool:
    boilerplate = set("""
        overview summary introduction purpose open explore describe details summarize summarise explain
        project readme code name general brief briefly commits commit count total many number repository
        first give provide github overall full short entire kindly detail tell latest information info
        plain english simple term terms sentence sentences mean exactly kind tool tools
    """.split())
    focus = evidence.terms(question) - boilerplate
    return not focus or focus <= {"problem", "solve", "solves", "build", "built", "intended"}


async def project_answer(github: GitHub, question: str, ref: str | None = None,
                         offset: int = 0) -> Answer:
    """Use the branch head for all file evidence and keep totals distinct from samples."""
    name = github.repository.split("/")[-1]
    answer = Answer(repository=github.repository, source=github.source, summary="",
                    url="https://github.com/" + github.repository, ref=ref)
    counting, reading = count_question(question), wants_file(question)
    stack = bool(STACK.search(question))
    author = bool(re.search(r"\bwho (?:built|made|created|owns|developed|wrote|authored)\b", question, re.I))
    filters, extra = _history_filters(question) if counting else ({}, "")
    about = bool(re.search(r"\b(?:overview|describe|about|summary|purpose|summari[sz]e|"
                           r"what (?:is|does)|explain|details|introduction|open|explore)\b", question, re.I))
    just_count = counting and not (reading or stack or re.search(
        r"\b(?:overview|describe|about|summary|explain|what does|details)\b", question, re.I))
    meta, history = await asyncio.gather(github.overview(), github.history(ref, **(filters if just_count else {})),
                                         return_exceptions=True)
    if just_count and isinstance(history, Exception):
        raise history
    notes, lines = [], []
    if not isinstance(meta, RepositoryOverview):
        if not isinstance(history, History):
            raise GitHubError("GitHub could not read this repository. Check its name or try again later.")
        meta = None
    branch = ref or (meta.default_branch if meta else "the default branch")
    if not isinstance(history, History):
        if ref:
            raise GitHubError("I could not read that revision. Check the selected branch or commit.")
        notes.append("GitHub could not return the commit history.")
        history = History(None, None)
    answer.commit_sha = history.head
    count = history.count
    if filters and not just_count and history.head:
        try:
            count = (await github.history(history.head, **filters)).count
        except GitHubError:
            count = None
    if counting or (about and not reading and not stack and _is_overview(question)) or question.casefold() == "this repository":
        answer.commit_count = count
        if count is None:
            lines.append(f"I couldn’t verify the total number of commits on {branch}.")
        else:
            noun = "commit" if count == 1 else "commits"
            lines.append(f"{name} has {count:,} {noun}{extra} on {branch}.")
        if history.head:
            answer.sources.append(Source(label="Commit history", url=f"{answer.url}/commits/{history.head}"))
    if author and not reading:
        owner = github.repository.split("/")[0]
        lines.insert(0, f"{owner} owns the {name} repository. Ownership alone doesn’t establish who wrote the code.")
        if history.head and github.source == "github":
            try:
                contribution = await github.history(history.head, author=PUBLIC_ACCOUNT)
                if contribution.count is not None:
                    noun = "commit" if contribution.count == 1 else "commits"
                    lines.append(f"GitHub credits {PUBLIC_ACCOUNT} with {contribution.count:,} {noun} on {branch}.")
            except GitHubError:
                notes.append("GitHub couldn’t verify the author’s commit count.")
            answer.sources.append(Source(label="Contributors", url=f"{answer.url}/graphs/contributors"))
        answer.summary, answer.note = "\n\n".join(lines), " ".join(notes)
        return answer
    if just_count:
        answer.summary = "\n".join(lines)
        return answer

    markdown = ""
    if history.head:
        try:
            path, markdown = _document(await github.readme(history.head))
            url = f"{answer.url}/blob/{history.head}/{quote(path)}"
            if reading:
                if offset > len(markdown):
                    raise GitHubError("This README has no more text at that position.")
                answer.readme = markdown[offset:offset + PAGE]
                if offset + PAGE < len(markdown):
                    answer.next_offset = offset + PAGE
                lines.insert(0, f"Here’s {path} from {name} at {history.head[:7]}.")
                answer.sources.append(Source(label="Full README", url=url))
        except NotFound:
            notes.append(f"GitHub didn’t find a README for {name} at {history.head[:7]}.")
        except GitHubError as exc:
            notes.append(f"I couldn’t read the README. {exc}")
    elif history.count == 0:
        notes.append("This repository is empty.")
    if not reading or answer.readme is None:
        blocks = evidence.passages(markdown)
        overview = _is_overview(question)
        if re.search(r"\bhow (?:does|do|is) (?:it|this (?:repository|repo|project)) work\b", question, re.I):
            overview = False
            question += " architecture workflow"
        selected = evidence.introduction(blocks) if overview else evidence.rank(question, blocks)
        if not selected and "workflow" in question:
            selected = evidence.introduction(blocks)
            overview = True
        if not selected and overview and meta and meta.description:
            lines.insert(0, meta.description[:500])
        if selected:
            first = selected[0]
            if overview:
                lines.insert(0, "\n\n".join(p.text for p in selected))
                answer.sources.insert(0, Source(label=path, url=f"{url}#L{first.line}"))
            else:
                lines.insert(0, f"From {name}’s README")
                for item in selected:
                    label = item.heading or path
                    answer.sources.append(Source(label=f"{label} · line {item.line}",
                                                 url=f"{url}#L{item.line}", text=item.text))
        elif markdown and not blocks:
            notes.append("The README has no descriptive text.")
        if stack:
            try:
                languages = await github.languages()
                if languages:
                    lines.insert(0, "GitHub detected " + ", ".join(languages) + ".")
            except GitHubError:
                notes.append("The language breakdown is unavailable.")
            answer.sources.extend(await _root_files(github, history, question, True))
        elif not selected and not overview and not reading:
            matches = await _root_files(github, history, question, False)
            if matches:
                answer.sources.extend(matches)
                lines.insert(0, f"From {name}’s documentation")
            else:
                lines.insert(0, f"I couldn’t verify that detail in {name}’s project documentation.")
        if meta and (overview or reading or (stack and not selected)):
            language = f" Its primary language is {meta.language}." if meta.language else ""
            lines.append(f"{name} uses {meta.default_branch} as its default branch.{language}")
        if not selected and markdown:
            answer.sources.append(Source(label="Read the README", url=url))
    answer.summary = "\n\n".join(lines) or f"Here’s what I could verify about {name}."
    answer.note = " ".join(notes)
    return answer
