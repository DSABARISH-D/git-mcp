"""Small fictional GitHub responses for a reproducible demo without network traffic."""

import base64
import hashlib

import httpx

DEMO_REPO = "demo-owner/campus-library"
COMMITS = [
    ("a" * 40, "Mira", "Fix overdue counts for books returned today", "2026-03-04T09:00:00Z"),
    ("b" * 40, "Dev", "Add tests for the return deadline", "2026-03-03T13:00:00Z"),
    ("c" * 40, "Mira", "Show due dates on the loans page", "2026-03-02T10:15:00Z"),
]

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


def _snapshot(index: int) -> tuple[str, dict[str, dict]]:
    """Use distinct file revisions so comparing two demo commits is meaningful."""
    revision = "<" if index == 0 else "<="
    code = f"def is_overdue(due, today):\n    return due {revision} today\n".encode()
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

    src = folder("src", [file("loans.py", code)])
    entries = [file("README.md", README), src]
    if index < 2:
        test = b"from src.loans import is_overdue\n\ndef test_due_today():\n    assert not is_overdue(3, 3)\n"
        entries.append(folder("tests", [file("test_loans.py", test)]))
    return folder("", entries)["sha"], objects


SNAPSHOTS = {row[0]: _snapshot(i) for i, row in enumerate(COMMITS)}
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
    if request.url.path == root + "/issues":
        return _page(request, ISSUES)
    if request.url.path == root + "/pulls":
        return _page(request, PULLS)
    if request.url.path == root + "/commits":
        params = request.url.params
        ref = params.get("sha", "main")
        if ref == "main":
            history = COMMITS
        elif ref == "before-fix":
            history = COMMITS[1:]
        else:
            matches = [i for i, row in enumerate(COMMITS) if row[0] == ref]
            if not matches:
                return httpx.Response(422)
            history = COMMITS[matches[0]:]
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
        ])
    return httpx.Response(404)
