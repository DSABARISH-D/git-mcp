"""Small fictional GitHub responses for a reproducible demo without network traffic."""

import httpx

DEMO_REPO = "demo-owner/campus-library"
COMMITS = [
    ("a" * 40, "Mira", "Fix overdue counts for books returned today", "2026-03-04T09:00:00Z"),
    ("b" * 40, "Dev", "Add tests for the return deadline", "2026-03-03T13:00:00Z"),
    ("c" * 40, "Mira", "Show due dates on the loans page", "2026-03-02T10:15:00Z"),
]


def demo_response(request: httpx.Request) -> httpx.Response:
    """Handle the same paths and pagination parameters that live mode sends."""
    root = f"/repos/{DEMO_REPO}"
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
    if request.url.path == root + "/commits":
        params = request.url.params
        ref = params.get("sha", "main")
        if ref == "main":
            history = COMMITS
        else:
            matches = [i for i, row in enumerate(COMMITS) if row[0] == ref]
            if not matches:
                return httpx.Response(422)
            history = COMMITS[matches[0]:]
        limit, page = int(params["per_page"]), int(params["page"])
        start = (page - 1) * limit
        headers = {}
        if start + limit < len(history):
            next_url = request.url.copy_set_param("page", str(page + 1))
            headers["Link"] = f'<{next_url}>; rel="next"'
        return httpx.Response(200, headers=headers, json=[
            {
                "sha": sha,
                "author": {"login": login},
                "commit": {"message": title, "committer": {"date": date}},
            }
            for sha, login, title, date in history[start:start + limit]
        ])
    return httpx.Response(404)
