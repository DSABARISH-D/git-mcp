"""Map plain English and explicit file clicks to the eight read-only MCP tools."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Selection(BaseModel):
    """A clicked file name is data, never another natural-language question."""

    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["file", "directory"]
    path: str = Field(max_length=1024)


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1, max_length=1200)
    repository: str | None = Field(default=None, max_length=140)
    demo: bool = False
    ref: str | None = Field(default=None, min_length=1, max_length=200)
    selection: Selection | None = None
    page: int = Field(default=1, ge=1, le=10000)
    offset: int = Field(default=0, ge=0, le=100000)


HELP = (
    "Try asking about this repository, its latest commits, open issues, pull requests, "
    "files or stand-up. You can also ask to compare two branches."
)
REF = r"[\w][\w./-]{0,199}"


def _file(question: Question, path: str, directory: bool, ref: str | None) -> tuple[str, dict]:
    if question.selection is None:
        path = path.strip().strip("'\"\x60").removesuffix("/")
    if directory:
        return "list_directory", {"path": path, "ref": ref, "limit": 20, "offset": question.offset}
    if question.selection is None and path.lower() == "readme":
        path = "README.md"
    return "preview_file", {"path": path, "ref": ref, "max_chars": 4000}


def route(question: Question, *, model: bool = False) -> tuple[str, dict]:
    """Choose one bounded request. Never accept an arbitrary MCP tool or URL."""
    ref = question.ref
    if question.selection:
        item = question.selection
        return _file(question, item.path, item.kind == "directory", ref)

    text = question.text.strip().rstrip("?!.").strip().replace("’", "'").replace("\x60", "")
    text = re.sub(r"\s+", " ", text)
    if not text:
        raise ValueError(HELP)
    if re.match(r"^(?:please\s+)?(?:can you\s+)?(?:delete|remove|write|push|merge|create|close|edit|run)\b",
                text, re.I):
        raise ValueError("This chat can only read GitHub data. " + HELP)

    pair = re.search(
        rf"(?:compare|diff|difference between|changes between)\s+({REF})(?:\s+(?:to|with|and|vs\.?|against)\s+|\s+)({REF})$",
        text, re.I,
    ) or re.fullmatch(rf"(?:compare\s+)?({REF}?)\.\.\.({REF})", text, re.I)
    if pair:
        return "compare_refs", {"base": pair[1], "head": pair[2]}
    if re.search(r"\b(?:compare|diff|difference between)\b", text, re.I):
        raise ValueError("Give two branches or commit IDs, for example “Compare main and review”.")

    suffix = re.search(rf"\s+(?:on|at|from)\s+(?:branch\s+)?({REF})$", text, re.I)
    if suffix and suffix[1].lower() not in {"github", "git", "this", "here", "last", "today"}:
        ref, text = suffix[1], text[:suffix.start()]

    # Match paths before words such as "issues" or "commits" inside file names.
    read = re.search(r"(?:^|\s)(?:read|open|show|preview|explain|display|view|summarize|contents? of|inside|in)"
                     r"\s+(?:me\s+)?(?:the\s+)?(?:file\s+|code in\s+)?(.+)$", text, re.I)
    path = (read[1] if read else text).strip().strip("'\"\x60")
    path = re.sub(r"\s+file$", "", path, flags=re.I)
    explain = re.fullmatch(r"what does (?:the file )?(\S+) do", text, re.I)
    if explain:
        path = explain[1]
    if re.search(r"\b(?:list|show|browse|what|which|explore)\b.*\b(?:files|folders|directories)\b", text, re.I):
        where = re.search(r"\b(?:files|folders|directories)(?: are)? (?:in|inside|under) (?:the )?(.+)$", text, re.I)
        folder = where[1] if where else ""
        folder = re.sub(r" (?:folder|directory)$", "", folder, flags=re.I)
        if folder.lower() in {"root", "the root", "root directory", "repository", "repo", "this repo", "/"}:
            folder = ""
        return _file(question, folder, True, ref)
    folder = re.fullmatch(r"(?:browse|list directory|show folder|show directory|what's in|what is in)\s+(.+)", text, re.I)
    if folder and not re.search(r"\.[\w-]+$", folder[1]) and folder[1].lower() not in {
        "this repo", "this repository", "this project", "the repo", "the repository", "the project",
    }:
        return _file(question, folder[1], True, ref)
    if re.fullmatch(r"(?:files|folders|browse|list directory|directory|file tree|project structure)", text, re.I):
        return _file(question, "", True, ref)
    if path.lower() == "readme" or re.fullmatch(r"(?:[\w.-]+/)*[\w.-]*\.[\w-]+", path) or (
        read and ("/" in path or path in {"LICENSE", "Dockerfile", "Makefile"})
    ):
        return _file(question, path, path.endswith("/"), ref)

    words = text.casefold()
    if re.search(r"\b(?:inbox|(?:direct|private|chat) messages?|chat history)\b", words):
        raise ValueError("I can read Git commit messages. Try “Show the last 3 commit messages”.")
    count = re.search(
        r"\b(\d+) (?:latest |(?:most )?recent |open |last )?(?:git )?"
        r"(?:commits?|messages?|msgs?|issues?|prs?|pull requests?)\b", words,
    )
    limit = int(count[1]) if count else 5
    if not 1 <= limit <= 20:
        raise ValueError("Choose a number from 1 to 20.")
    paging = {"page": question.page, "limit": limit}
    issues = bool(re.search(r"\b(?:issues?|bugs?|tickets?)\b", words))
    pulls = bool(re.search(r"\b(?:pull[- ]?requests?|prs?|drafts?)\b", words))
    if (issues or pulls) and re.search(r"\b(?:closed|merged)\b", words):
        raise ValueError("I can list currently open issues and pull requests, including drafts.")
    if (issues and pulls) or re.search(r"\b(?:stand[- ]?up|briefing|open work|daily update|project update|48 hours)\b", words):
        return "project_briefing", {"ref": ref}
    if issues:
        return "list_open_issues", paging
    if pulls:
        return "list_open_pull_requests", paging
    messages = bool(re.search(r"\b(?:messages?|msgs?)\b", words))
    if messages or re.search(r"\b(?:commits?|committed|pushed|change[ds]?|history|activity|updates|contributors?)\b", words):
        if messages:
            paging["include_messages"] = True
            singular = re.search(r"\b(?:message|msg)\b", words)
        else:
            singular = re.search(r"\b(?:(?:last|latest|newest) (?:git )?commit|(?:committed|pushed) last)\b", words)
        if not count and singular:
            paging["limit"] = 1
        return "recent_commits", {"ref": ref, **paging}
    if re.search(r"\b(?:overview|about|stars?|forks?|language|branch|visibility|repository|repo|project|details|description|owner)\b", words):
        return "repository_overview", {}
    if model:
        # For an open-ended question, give the optional model actual project documentation.
        return _file(question, "README.md", False, ref)
    raise ValueError(HELP)
