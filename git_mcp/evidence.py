"""Rank real passages from repository documentation without executing its contents."""

from collections import Counter
from dataclasses import dataclass
from math import log
import json
import re
import tomllib

# Related vocabulary helps questions match the author's terminology. Relevance is
# still computed from the contents, including terms we've never seen.
RELATED = (
    "database db storage persistence datastore postgres postgresql sqlite mysql mongodb supabase redis",
    "authentication auth login signin signup password jwt oauth session",
    "testing test tests tested unittest pytest coverage validation checks",
    "deploy deployment hosting hosted vercel production render",
    "architecture structure components design workflow pipeline system",
    "feature features capabilities functionality supported",
    "installation install setup start run running launch prerequisites requirements development",
    "language languages framework frameworks stack dependencies technologies technology built backend frontend tech",
    "audience users user customers residents students administrators",
    "safety security secure permissions authentication privacy authorization",
    "limitations limits restrictions constraints drawbacks",
    "accuracy metrics evaluation performance results",
    "motivation problem purpose solve solves goals objective solution",
    "workflow works architecture design processing flow",
)
STOP = set("""
a an the these those this that it its to of in on at as is be by has for are from and or
he she his her they their them there you yours your we our me my mine i us have had was were
please can could would should give tell explain show about how what does do did which when who
where why any with into used use using work works project projects repository repo application
app readme file md sabarish dsabarish details more also want need know here implemented made
main key top important major specific especially primary really exactly currently kind example
make makes making much many generate generates generated get gets getting earn earns earned have
happen happens done given provide provided provides say says find actually based according
""".split())


@dataclass(frozen=True)
class Passage:
    heading: str
    text: str
    line: int


def terms(value: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9][a-z0-9+#]*", value.casefold())) - STOP
    return words | {w[:-1] for w in words if len(w) > 4 and w.endswith("s") and not w.endswith("ss")}


def clean(line: str) -> str:
    line = re.sub(r"!\[[^]]*\]\([^)]*\)", "", line)
    line = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", line)
    line = re.sub(r"<[^>]*>", "", line)
    line = re.sub(r"^\s*(?:[-+*>]|\d+\.)\s+", "", line)
    return re.sub(r"\s+", " ", line.replace("**", "").replace("`", "")).strip(" |")


def passages(markdown: str) -> list[Passage]:
    """Track one-based source lines through paragraphs, lists, tables and code fences."""
    result = []
    heading, block, fence, comment = "", [], "", False
    start = 1

    def flush():
        if block:
            text = ("\n" if fence else " ").join(block)
            if len(text) >= 4 and not text.startswith(("flowchart ", "graph ", "sequenceDiagram")):
                result.append(Passage(heading, text[:650] + ("…" if len(text) > 650 else ""), start))
            block.clear()

    for line_no, raw in enumerate(markdown.splitlines(), 1):
        line = raw.strip()[:2000]
        if comment or line.startswith("<!--"):
            comment = "-->" not in line
            continue
        if line.startswith(("~~~", "```")):
            flush()
            fence = "" if fence else line[0:3]
            continue
        if not fence:
            # A table of sample prompts describes the interface, not project facts.
            if line.startswith("|") and "?" in line.split("|")[1]:
                flush()
                continue
            if re.match(r"^#{1,6}\s+", line):
                flush()
                heading = clean(line.lstrip("# "))[:100]
                continue
            if not line or re.fullmatch(r"[-=| :*]+", line):
                flush()
                continue
            if line.startswith(("![", "[![", "<img", "<a ", "<picture", "<source")):
                continue
            if line.startswith(("- ", "* ", "|", "+ ")):
                flush()
            line = clean(line)
        if not line:
            continue
        if sum(map(len, block)) + len(line) > 540:
            flush()
        if not block:
            start = line_no
        block.append(line)
    flush()
    return result


def rank(question: str, blocks: list[Passage], limit: int = 3) -> list[Passage]:
    """Rank exact term matches above synonyms and give rare terms more weight."""
    # Filler verbs and the name of a hosting site cannot support a claim.
    # Require literal evidence for a named technology in a yes/no question,
    # even if another database, platform or library belongs to the same group.
    wanted = terms(question) - {"github", "information", "info", "detail", "overview"}
    if not wanted:
        return []
    named = re.search(
        r"\b(?:uses?|using|built (?:with|on)|supports?|integrates? with)\s+(?:the |an? )?([a-z0-9][a-z0-9+#]*)",
        question, re.I,
    )
    required = terms(named[1]) & wanted if named else set()
    related = set()
    for group in RELATED:
        words = set(group.split())
        if wanted & words:
            related.update(words)
    related -= wanted
    indexed = [(terms(item.heading), terms(item.text)) for item in blocks]
    frequencies = Counter(word for head, body in indexed for word in head | body)
    weights = {word: 1 + log((len(blocks) + 1) / (freq + 1)) for word, freq in frequencies.items()}

    def score(pair):
        head, body = pair
        if required and not required.intersection(head | body):
            return 0
        overlap = (head | body) & wanted
        nearby = (head | body) & related
        exact = sum(weights[word] * (1.6 if word in head else 1) for word in overlap)
        return exact + min(1.2, 0.35 * len(nearby)) + 0.2 * bool(nearby & head)

    ranked = sorted(((score(pair), item) for pair, item in zip(indexed, blocks)),
                    key=lambda pair: pair[0], reverse=True)
    best = ranked[0][0] if ranked else 0
    return [item for value, item in ranked if value > 0 and value >= best * 0.45][:limit]


def packages(filename: str, text: str) -> list[str]:
    """Extract package names without exposing indexes, version URLs or scripts."""
    if filename == "package.json":
        deps = json.loads(text).get("dependencies", {})
        if not isinstance(deps, dict):
            return []
        return [k for k in deps if re.fullmatch(r"(?:@[\w.-]+/)?[\w.-]+", k)][:15]
    if filename == "pyproject.toml":
        deps = tomllib.loads(text).get("project", {}).get("dependencies", [])
    else:
        deps = text.splitlines()
    if not isinstance(deps, list):
        return []
    return [m[1] for line in deps if isinstance(line, str) and
            (m := re.match(r"^\s*([a-zA-Z0-9][\w.-]*)(?:\s|$|[<>=~!\[])", line))][:15]


def introduction(blocks: list[Passage]) -> list[Passage]:
    """Prefer introductory prose over badges, navigation and setup commands."""
    first = []
    for item in blocks:
        if re.search(r"\b(install\w*|setup|testing|requirements|prerequisites|commands|contents|usage)\b",
                     item.heading, re.I):
            continue
        if (item.text.startswith(("Open the live", "See the ", "View the ")) or len(item.text.split()) < 3 or item.text.count("|") > 1 or item.text.count("·") > 1
                or item.text.startswith(("$", "http", "pip ", "npm ", "git clone", "python -m "))):
            continue
        if first and first[0].heading != item.heading:
            break
        first.append(item)
        if len(first) == 2:
            break
    return first
