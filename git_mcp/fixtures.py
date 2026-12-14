"""Small fictional GitHub responses for a reproducible demo without network traffic."""

import base64
import hashlib

import httpx

DEMO_REPO = "demo-owner/campus-library"
DEMO_NOW = "2026-03-05T12:00:00Z"
# The review branch extends main by one commit. All four revisions share a linear history.
REVIEW, MAIN, BEFORE_FIX, BEFORE_TESTS = ("d" * 40, "a" * 40, "b" * 40, "c" * 40)
REFS = {"review": REVIEW, "main": MAIN, "before-fix": BEFORE_FIX, "before-tests": BEFORE_TESTS}
COMMITS = [
    (REVIEW, "Dev", "Rename the loans module and update its test", "2026-03-05T09:00:00Z"),
    (MAIN, "Mira", "Fix overdue counts for books returned today", "2026-03-04T09:00:00Z"),
    (BEFORE_FIX, "Dev", "Add tests for the return deadline", "2026-03-03T13:00:00Z"),
    (BEFORE_TESTS, "Mira", "Show due dates on the loans page", "2026-03-02T10:15:00Z"),
]
POSITION = {row[0]: index for index, row in enumerate(COMMITS)}

README = b"# Campus Library\n\nTrack loans and returns.\n"

PULLS = [
    {
        "number": 12, "state": "open", "title": "Add renewal reminders", "draft": True,
        "labels": [{"name": "enhancement"}], "updated_at": "2026-03-05T11:00:00Z",
    },
    {
        "number": 9, "state": "open", "title": "Cover returns at midnight", "draft": False,
        "labels": [{"name": "tests"}], "updated_at": "2026-03-04T08:00:00Z",
    },
]
ISSUES = [
    {**PULLS[0], "pull_request": {"url": f"https://api.github.com/repos/{DEMO_REPO}/pulls/12"}},
    {
        "number": 11, "state": "open", "title": "Show the due date on renewal receipts",
        "labels": [{"name": "bug"}, {"name": "receipts"}], "updated_at": "2026-03-05T10:00:00Z",
    },
    {**PULLS[1], "pull_request": {"url": f"https://api.github.com/repos/{DEMO_REPO}/pulls/9"}},
    {
        "number": 7, "state": "open", "title": "Document the holiday return policy",
        "labels": [], "updated_at": "2026-03-03T12:00:00Z",
    },
]


def _snapshot(revision: str) -> tuple[str, dict[str, dict]]:
    """Use distinct file revisions so comparing two demo commits is meaningful."""
    operator = "<" if revision in (MAIN, REVIEW) else "<="
    module = "returns" if revision == REVIEW else "loans"
    code = f"def is_overdue(due, today):\n    return due {operator} today\n".encode()
    objects = {}

    def file(name: str, raw: bytes) -> dict:
        sha = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()
        objects["blobs/" + sha] = {
            "sha": sha, "size": len(raw), "encoding": "base64",
            "content": base64.b64encode(raw).decode(),
        }
        return {"path": name, "mode": "100644", "type": "blob", "size": len(raw), "sha": sha}

    def folder(name: str, entries: list[dict]) -> dict:
        sha = hashlib.sha1(repr(entries).encode(), usedforsecurity=False).hexdigest()
        objects["trees/" + sha] = {"sha": sha, "tree": entries, "truncated": False}
        return {"path": name, "mode": "040000", "type": "tree", "sha": sha}

    src = folder("src", [file(f"{module}.py", code)])
    entries = [file("README.md", README), src]
    if revision != BEFORE_TESTS:
        test = (
            f"from src.{module} import is_overdue\n\n"
            "def test_due_today():\n    assert not is_overdue(3, 3)\n"
        ).encode()
        entries.append(folder("tests", [file("test_loans.py", test)]))
    return folder("", entries)["sha"], objects


SNAPSHOTS = {sha: _snapshot(sha) for sha in POSITION}
OBJECTS = {key: obj for _, objects in SNAPSHOTS.values() for key, obj in objects.items()}


def _page(request: httpx.Request, rows: list[dict]) -> httpx.Response:
    params = request.url.params
    limit, page = int(params["per_page"]), int(params["page"])
    start = (page - 1) * limit
    headers = {}
    if start + limit < len(rows):
        next_url = request.url.copy_set_param("page", str(page + 1))
        headers["Link"] = f'<{next_url}>; rel="next"'
    return httpx.Response(200, headers=headers, json=rows[start:start + limit])


def _comparison(pair: str) -> httpx.Response:
    base, _, head = pair.partition("...")
    if base not in POSITION or head not in POSITION:
        return httpx.Response(404)
    distance = POSITION[base] - POSITION[head]
    files = []
    if distance > 0:
        renamed = head == REVIEW
        fixed = POSITION[head] <= POSITION[MAIN] < POSITION[base]
        if renamed or fixed:
            source = {
                "filename": "src/loans.py", "status": "modified",
                "additions": int(fixed), "deletions": int(fixed),
            }
            if renamed:
                source.update(
                    filename="src/returns.py", status="renamed", previous_filename="src/loans.py"
                )
            files.append(source)
        if base == BEFORE_TESTS or renamed:
            added = base == BEFORE_TESTS
            files.append({
                "filename": "tests/test_loans.py", "status": "added" if added else "modified",
                "additions": 4 if added else 1, "deletions": 0 if added else 1,
            })
    return httpx.Response(200, json={
        "base_commit": {"sha": base},
        "merge_base_commit": {"sha": base if distance >= 0 else head},
        "status": "ahead" if distance > 0 else "behind" if distance < 0 else "identical",
        "ahead_by": max(distance, 0), "behind_by": max(-distance, 0), "files": files,
    })


def demo_response(request: httpx.Request) -> httpx.Response:
    """Handle the same paths and pagination parameters that live mode sends."""
    root = f"/repos/{DEMO_REPO}"
    if request.url.path.startswith(root + "/git/"):
        item = OBJECTS.get(request.url.path.removeprefix(root + "/git/"))
        return httpx.Response(200, json=item) if item else httpx.Response(404)
    if request.url.path == root:
        return httpx.Response(200, json={
            "description": "Track book loans and overdue returns on campus.",
            "default_branch": "main",
            "visibility": "public",
            "language": "Python",
            "stargazers_count": 8,
            "forks_count": 2,
            "pushed_at": COMMITS[0][3],
        })
    if request.url.path == root + "/readme":
        sha = request.url.params.get("ref", MAIN)
        if sha not in SNAPSHOTS:
            return httpx.Response(404)
        tree, objects = SNAPSHOTS[sha]
        entry = objects["trees/" + tree]["tree"][0]
        return httpx.Response(200, json={
            **objects["blobs/" + entry["sha"]], "type": "file", "path": "README.md",
        })
    if request.url.path == root + "/languages":
        return httpx.Response(200, json={"Python": 256})
    if request.url.path == root + "/issues":
        return _page(request, ISSUES)
    if request.url.path == root + "/pulls":
        return _page(request, PULLS)
    if request.url.path.startswith(root + "/compare/"):
        return _comparison(request.url.path.removeprefix(root + "/compare/"))
    if request.url.path == root + "/commits":
        ref = request.url.params.get("sha", "main")
        sha = REFS.get(ref, ref)
        if sha not in POSITION:
            return httpx.Response(422)
        history = COMMITS[POSITION[sha]:]
        # The adapter sends UTC timestamps at second precision, just like the fixtures.
        since = request.url.params.get("since")
        until = request.url.params.get("until")
        return _page(request, [
            {
                "sha": sha,
                "author": {"login": login},
                "commit": {
                    "message": title, "committer": {"date": date},
                    "tree": {"sha": SNAPSHOTS[sha][0]},
                },
            }
            for sha, login, title, date in history
            if (since is None or date >= since) and (until is None or date <= until)
        ])
    return httpx.Response(404)
