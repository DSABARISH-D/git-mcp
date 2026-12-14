"""Resolve project references before selecting a tool. No chat history is stored here."""

from dataclasses import dataclass
import re

from . import account, answers
from .github import GitHub, GitHubError, PUBLIC_ACCOUNT, validate_repository
from .questions import Question, account_route, checked_text, period_for, route

# A known project title from its README. A title is only eligible while the
# corresponding public repository remains in the owner's live catalog.
TITLES = {"civic-issue-reporting-app": "CivicConnect"}
NAMED = re.compile(
    r"(?<![\w./])(?:https://github\.com/([a-z\d][\w-]{0,38})/|(" + re.escape(PUBLIC_ACCOUNT) +
    r")/)([\w.-]{1,100})(?:/blob/([\w.-]+)/readme(?:\.\w+)?)?/?(?:#readme)?(?=$|[\s?,!)'])", re.I)
ACCOUNT = re.compile(r"\b(?:all (?:my )?(?:projects|repos|repositories|activity)|my (?:github|account|"
                     r"repositories|projects|activity|profile)|across (?:my|all)|back to (?:the )?account)\b", re.I)
SINGULAR = re.compile(r"\b(?:project|repo|repository|read[ _-]?me|its|this one|that one)\b", re.I)
FILE = re.compile(r"(?:\b(?:read|open|preview|show|explain|does|in|file) |^)(?:[\w.-]+/)+[\w.-]+"
                  r"|(?:^|\s)[\w.-]+\.(?:py|css|js|html|json|toml|yml|txt|ts|java)\b", re.I)


@dataclass(frozen=True)
class Resolution:
    query: Question
    choices: tuple[str, ...] = ()
    prompt: str = ""


def _words(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def _replace(text: str, start: int, end: int) -> str:
    prefix = re.sub(r"\b(?:the |my |his |your )?(?:project|repository|repo)(?: called| named)?\s*$", "", text[:start], flags=re.I)
    suffix = re.sub(r"^(?:'s)?(?:\s+(?:project|repository|repo)\b)?", "", text[end:], flags=re.I)
    if FILE.search(prefix) and not suffix:
        return re.sub(r"\s+(?:of|in|for|from)\s*$", "", prefix, flags=re.I).strip()
    return (prefix + "this repository" + suffix).strip()


def _select(query: Question, target: str, text: str, ref: str | None = None) -> Resolution:
    same = (query.repository or "").casefold() == target.casefold()
    return Resolution(query.model_copy(update={
        "repository": validate_repository(target), "scope": "repository",
        "ref": ref or (query.ref if same else None), "text": text,
    }))


def _matches(text: str, catalog: list[str]) -> list[tuple[str, int, int]]:
    """Prefer the longest complete name. Only suggest partial matches, never guess."""
    hits = []
    for full_name in catalog:
        name = full_name.split("/")[-1]
        for spelling in (name, TITLES.get(name.casefold(), "")):
            parts = _words(spelling).split()
            if not parts:
                continue
            # Match "Git MCP", "git-mcp" and "GitMCP" as one project.
            pattern = r"(?<![\w/])" + r"[\s_.-]*".join(map(re.escape, parts)) + r"(?![\w/-])"
            match = re.search(pattern, text, re.I)
            if match:
                hits.append((full_name, match.start(), match.end()))
                break
    return [hit for hit in hits if not any(start <= hit[1] and end >= hit[2] and
            (start, end) != hit[1:] for _, start, end in hits)]


def needs_catalog(query: Question, account_scope: bool) -> bool:
    if query.selection or query.offset or query.page != 1:
        return False
    text = checked_text(query)
    if re.search(r"\b(?:private|inbox|direct messages?)\b", text, re.I):
        return False
    if NAMED.search(text):
        return True
    if account_scope and re.fullmatch(r"(?:who is sabarish(?: d)?|who am i|(?:show )?my profile)", text, re.I):
        return False
    if FILE.search(text):
        return account_scope or bool(re.search(r"\s(?:of|in|for|from)\s", text, re.I))
    if (re.match(r"^(?:compare|diff|difference between)\b", text, re.I)
            or (not account_scope and re.search(r"\b(?:files|folders|directories) (?:in|under) [\w_]+(?:/|$)", text, re.I))
            or (ACCOUNT.search(text) and not SINGULAR.search(text))):
        return False
    if re.search(r"\b(?:projects|repositories|repos)\b", text, re.I) and not SINGULAR.search(text):
        return False
    if re.fullmatch(r"(?:(?:show|list|get|find|any|all|my|his|your|the|open|closed|latest|last|recent|\d+) )*"
                    r"(?:issues?|pull requests?|prs?|commits?|(?:commit )?messages?|events?|timeline)"
                    r"(?: on [\w./-]+)?(?: today| yesterday| this week)?", text, re.I):
        return False
    if not account_scope:
        if re.fullmatch(r"(?:(?:tell me about|what is|show|open|list|read|browse|explain|preview|what does) )?"
                        r"(?:(?:this|that|the|my|its) )?(?:repository|repo|project|overview|files|"
                        r"readme(?:\.md)?|it|its files)(?: about| do)?", text, re.I):
            return False
        if re.search(r"\b(?:messages?|commits?) (?:on |from )?(?:main|github|today|yesterday)\b", text, re.I):
            return False
    if SINGULAR.search(text) or re.search(r"\b(?:about|called|named|open|explore|describe|explain|"
            r"built|build|stack|architecture|features|designed|developed|using|of|in|for|from|does|is)\b"
            r"|[a-z0-9][._-][a-z0-9]", text, re.I):
        return True
    if account_scope:
        try:
            account_route(query)
        except ValueError:
            return True
    return False


async def resolve(github: GitHub, query: Question, account_scope: bool) -> Resolution:
    text = checked_text(query)
    direct = NAMED.search(text)
    if direct:
        owner, own, name, branch = direct.groups()
        target = f"{owner or own}/{name.removesuffix('.git')}"
        prompt = _replace(text, *direct.span())
        if branch or "#readme" in direct[0].casefold():
            prompt += " README"
        return _select(query, target, prompt, branch)

    try:
        report = await account.report(github, "repositories", limit=300)
    except GitHubError:
        if not account_scope:
            return Resolution(query)
        raise
    catalog = [item.repository for item in report.items]
    hits = _matches(text, catalog)
    if query.repository and len(hits) > 1:
        hits = [hit for hit in hits if hit[0] == query.repository] or hits
    if len(hits) == 1:
        target, start, end = hits[0]
        return _select(query, target, _replace(text, start, end))
    if hits:
        return Resolution(query, tuple(h[0] for h in hits[:8]), "Which project should I answer about first?")
    useful = set(_words(text).split()) - set(
        "the my a app an with that its this repo file of in all what project repository readme show about "
        "tell read me open give how many do i there commits does is have and please his github for it "
        "sabarish dsabarish login sample test code chat chatbot page data using when which".split())
    possible = [full for full in catalog if any(
        len(word) >= 3 and word in _words(full.split("/")[-1]).split() for word in useful)]
    if possible and (account_scope or re.search(r"\b(?:about|open|for|called|named)\b", text, re.I)):
        if query.repository in possible or len(possible) == 1:
            name = query.repository if query.repository in possible else possible[0]
            word = next(w for w in sorted(useful, key=len, reverse=True)
                        if w in _words(name.split("/")[-1]).split())
            return _select(query, name, re.sub(r"\b" + re.escape(word) + r"\b", "this repository", text, flags=re.I))
        return Resolution(query, tuple(possible[:8]), "I found several possible matches. Which project did you mean?")
    if account_scope and re.search(r"\b(?:repo(?:sitory)?|project) (?:named|called) |^(?:open|explore|switch to) (?!this|that|it|the |readme|issues|pull|a |my )"
                 r"|\bcommits? does (?!this|that|it|the )\S+ have\b", text, re.I) and not FILE.search(text):
        return Resolution(query, tuple(catalog), "I couldn’t identify that public project. Which repository did you mean?")
    if not account_scope:
        return Resolution(query)
    if not SINGULAR.search(text) and not re.search(r"\b(?:open (?!issues?|pull|prs?)|explain|tell me about|stack|architecture|built|"
                                                   r"features|using)\b", text, re.I):
        try:
            account_route(query)
            return Resolution(query)
        except ValueError:
            pass
    return Resolution(query, tuple(catalog), "Which project do you mean? Type its name or choose one below. "
                      "I’ll use it to answer your question.")


def project_route(query: Question, *, model: bool, offline: bool):
    """Preserve explicit file, history, comparison, issue and PR operations."""
    if query.selection:
        return route(query, model=model)
    text = checked_text(query)
    if re.search(r"\b(?:private messages?|inbox|direct messages?|chat history)\b", text, re.I):
        raise ValueError("I can only read repository information here.")
    if FILE.search(text):
        return route(query, model=model)
    count = answers.count_question(text)
    if (offline and not count) or re.search(r"^(?:compare|diff|difference between)\b|\.\.\.", text, re.I):
        return route(query, model=model)
    if not count and not answers.README.search(text) and not re.search(
            r"^(?:why|how (?:do|does|can|to|is|are)|can (?:i|it|you use)|does (?:it|this) support)\b", text, re.I):
        if re.search(r"\b(?:files|folders|directories|directory|issues?|bugs?|tickets?|pull[- ]?requests?|"
                     r"prs?|drafts?|commits?|committed|messages?|msgs?|pushed|updates|history|stand[- ]?up|"
                     r"briefing|48 hours|changes?|changed|activity|forks?|stars?|visibility|default branch|"
                     r"owner|compare|diff|contributors?)\b", text, re.I) or text.lower() == "overview":
            return route(query, model=model)
        if re.fullmatch(r"(?:(?:open|show|read|preview) )?(?:[\w.-]+/)*[\w-]+\.\w+", text, re.I):
            return route(query, model=model)
    ref = query.ref
    branch = re.search(r"\s+(?:on|at|from)\s+(?:the\s+)?(?:branch\s+)?([\w][\w./-]{0,199})(?:\s+branch)?$", text, re.I)
    if (count or answers.README.search(text)) and branch and branch[1].casefold() not in {
        "today", "yesterday", "github", "it", "this", "here", "repo", "repository", "project",
        "default", "readme", "readme.md", "there", "all",
    }:
        ref, text = branch[1], text[:branch.start()]
    if count:
        period_for(text.casefold())
    return "project_answer", {"question": text, "ref": ref, "offset": query.offset}
