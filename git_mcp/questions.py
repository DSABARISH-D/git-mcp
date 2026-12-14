"""Map plain English and explicit file clicks to scoped read-only MCP tools."""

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
    scope: Literal["account", "repository"] | None = None
    demo: bool = False
    ref: str | None = Field(default=None, min_length=1, max_length=200)
    selection: Selection | None = None
    page: int = Field(default=1, ge=1, le=10000)
    offset: int = Field(default=0, ge=0, le=262144)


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


def checked_text(question: Question) -> str:
    text = question.text.strip().rstrip("?!.").strip().replace("’", "'").replace("\x60", "")
    text = re.sub(r"\s+", " ", text)
    if not text:
        raise ValueError(HELP)
    if re.match(r"^(?:please\s+)?(?:can you\s+)?(?:delete|remove|write|push|merge|create|close|edit|run)\b",
                text, re.I):
        raise ValueError("This chat can only read GitHub data. " + HELP)
    return text


def route(question: Question, *, model: bool = False) -> tuple[str, dict]:
    """Choose one bounded request. Never accept an arbitrary MCP tool or URL."""
    ref = question.ref
    if question.selection:
        item = question.selection
        return _file(question, item.path, item.kind == "directory", ref)
    text = checked_text(question)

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
        if folder.lower() in {"root", "the root", "root directory", "repository", "repo", "this repo", "this repository", "this project", "/"}:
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


LANGUAGES = (
    "Python", "JavaScript", "Java", "TypeScript", "HTML", "CSS", "Jupyter Notebook",
    "Dart", "Go", "C++", "C#", "C", "Rust", "PHP", "Kotlin", "Swift", "Ruby", "Shell",
)


def period_for(words: str) -> str | None:
    for pattern, value in (
        (r"today", "today"), (r"yesterday", "yesterday"),
        (r"this week", "this week"), (r"this month", "this month"),
        (r"(?:last|past) (?:7 days|seven days|week)|weekly", "last 7 days"),
        (r"(?:last|past) (?:30 days|month)|monthly", "last 30 days"),
    ):
        if re.search(r"\b(?:" + pattern + r")\b", words):
            return value
    if re.search(r"\b(?:\d+ days?|20\d\d|last year|this year)\b", words):
        raise ValueError("Try today, yesterday, this week, this month, the last 7 days or the last 30 days.")
    return None


def account_route(question: Question) -> tuple[str, dict]:
    """Only structured filters reach GitHub. Never interpolate the raw question."""
    words = checked_text(question).casefold()
    if question.ref or question.selection or question.offset:
        raise ValueError("Choose a repository before selecting a branch or file.")
    if re.search(r"\b(?:private|inbox|direct messages?|chat (?:messages?|history))\b", words):
        raise ValueError("Only public GitHub activity is available here.")
    count = re.search(
        r"\b(\d+) (?:most |last |top |latest |recent |open |public |git )*"
        r"(?:commits?|messages?|events?|repos?|repositories|projects?|issues?|prs?|pull requests?)\b", words,
    )
    limit = int(count[1]) if count else 8
    if not 1 <= limit <= 20:
        raise ValueError("Choose a number from 1 to 20, then ask for more.")
    if not count and re.search(r"\b(?:latest|last|newest) (?:git )?(?:commit|message|project|repository)\b", words):
        limit = 1
    args = {"page": question.page, "limit": limit}
    if period := period_for(words):
        args["period"] = period

    lang = next((s for s in LANGUAGES if re.search(r"(?<![\w+#])" + re.escape(s.casefold()) + r"(?![\w+#])", words)), None)
    if re.search(r"\b(?:issues?|bugs?|tickets?|prs?|pull[- ]?requests?)\b", words):
        view = "pulls" if re.search(r"\b(?:prs?|pull[- ]?requests?)\b", words) else "issues"
        args["owned"] = bool(re.search(r"\b(?:across|in|on) (?:all )?(?:my |the )?(?:repos|repositories|projects)\b", words))
        all_states = re.search(r"\ball (?:my |public )*(?:issues?|bugs?|tickets?|prs?|pull[- ]?requests?)\b", words)
        args["state"] = "closed" if "closed" in words else "all" if all_states else "open"
    elif re.search(r"\b(?:commits?|committed|messages?|msgs?)\b", words):
        view = "commits"
        args["messages"] = bool(re.search(r"\b(?:messages?|msgs?)\b", words))
    elif re.search(r"\b(?:followers?|following|profile|about me|who (?:am i|is sabarish))\b", words):
        view = "profile"
    elif re.search(r"\b(?:languages?|tech stack|technologies)\b", words):
        view = "languages"
    elif re.search(r"\b(?:stars?|starred|popular)\b", words):
        view = "stars"
    elif re.search(r"\b(?:events?|active|most activity|pushes|pushed|timeline|history)\b", words):
        view = "activity"
    elif re.search(r"\b(?:activity|activities|worked|work on|working|done|did|"
                   r"updates?|contributions?|changes?|changed|stand[- ]?up|briefing|summary)\b", words):
        view = "overview"
    elif lang or re.search(r"\b(?:projects?|repos?|repositories|repository|portfolio|files|readme|code)\b", words):
        view = "repositories"
    elif "period" in args or re.search(r"\b(?:github|git|overview|hi|hello|sabarish|dsabarish-d)\b", words):
        view = "overview"
    else:
        raise ValueError("Try “Show my GitHub activity”, “List my repositories” or “Show my latest commits”.")
    if lang and view in {"languages", "repositories", "stars"}:
        args["language"] = lang
    return "account_activity", {"view": view, **args}
