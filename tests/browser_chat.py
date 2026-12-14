"""Browser integration check for the installed UI using only local fixtures.

Run separately from unittest. Requires Playwright and Chrome or its Chromium build.
"""

import os
import shutil
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

URL = "http://127.0.0.1:8765/"


def check_account_chat(page):
    """Keep the browser test offline and verify the scope of each successive question."""
    calls = []
    owner = "DSABARISH-D"

    def respond(route):
        query = route.request.post_data_json
        calls.append((query["scope"], query["repository"], query["text"]))
        if query["scope"] == "account":
            entries = [
                {"title": project, "detail": "Python", "repository": f"{owner}/{project}",
                 "url": f"https://github.com/{owner}/{project}"}
                for project in ("first-project", "second-project")
            ]
            body = {"tool": "account_activity", "data": {
                "source": "github", "account": owner, "summary": "Two public projects",
                "view": "repositories", "items": entries, "total": 2,
            }}
        else:
            body = {"tool": "repository_overview", "data": {
                "source": "github", "repository": query["repository"], "stars": 3, "forks": 1,
                "visibility": "public", "default_branch": "main", "description": "Project details",
            }}
        route.fulfill(json=body)

    page.route("**/ask", respond)
    try:
        expect(page.locator("#repo-text")).to_contain_text("All projects")
        page.get_by_role("button", name="List all my repositories", exact=True).click()
        expect(page.locator(".account-row")).to_have_count(2)
        box = page.get_by_role("textbox", name="Ask about the repository")
        box.fill("Open the second project")
        box.press("Enter")
        expect(page.locator("#repo-text")).to_contain_text("second-project")
        page.locator("#shortcuts").get_by_text("All activity", exact=True).click()
        expect(page.locator("#repo-text")).to_contain_text("All projects")
        page.locator(".reply").first.get_by_text("first-project", exact=True).click()
        expect(page.locator("#repo-text")).to_contain_text("first-project")
        page.locator(".reply").nth(1).get_by_text("Browse files", exact=True).click()
        expect(page.locator("#repo-text")).to_contain_text("second-project")
        expect(page.locator(".turn")).to_have_count(5)
        expect(page.locator("#history .hist")).to_have_count(1)
        assert [repository for _, repository, _ in calls] == [
            None, owner + "/second-project", None, owner + "/first-project", owner + "/second-project",
        ]
        assert calls[-1][2] == "List files"
        box.fill("Show my full activity")
        box.press("Enter")
        expect(page.locator("#repo-text")).to_contain_text("All projects")
        assert calls[-1][:2] == ("account", None)
        expect(page.locator("#history .hist")).to_have_count(1)
        print("Account and project navigation stayed in one conversation.")
    finally:
        page.unroute("**/ask", respond)
        page.reload()


def exercise(page, output: Path):
    page.set_default_timeout(8000)
    page.goto(URL)
    expect(page.locator("#mode")).to_have_text("Live GitHub")
    expect(page.locator(".suggestion")).to_have_count(4)
    page.screenshot(path=output / "chat.png")
    check_account_chat(page)
    page.locator("#repo").click()
    page.get_by_role("button", name="Try the offline sample").click()
    expect(page.locator("#mode")).to_have_text("Offline demo")
    page.get_by_text("What changed recently?", exact=True).click()
    expect(page.locator(".reply").last).to_contain_text("Fix overdue counts")
    box = page.get_by_role("textbox", name="Ask about the repository")
    box.fill("Show the last 2 commit messages")
    box.press("Enter")
    expect(page.locator(".reply").last).to_contain_text("Showing 2 commit messages")
    expect(page.locator(".reply").last.locator(".row")).to_have_count(2)
    page.get_by_role("button", name="Browse files", exact=True).click()
    page.locator("button.row").filter(has_text="src/").click()
    page.locator("button.row").filter(has_text="loans.py").click()
    expect(page.locator("pre")).to_contain_text("return due < today")
    page.get_by_role("button", name="New chat").click()
    box.fill("Compare main and review")
    box.press("Enter")
    expect(page.locator(".reply").last).to_contain_text("src/returns.py")
    page.screenshot(path=output / "comparison.png")
    page.get_by_role("button", name="Default branch").click()
    page.get_by_placeholder("Branch name or commit ID").fill("review")
    page.get_by_role("button", name="Use revision").click()
    box.fill("Show my last commit")
    box.press("Enter")
    expect(page.locator(".reply").last).to_contain_text("Rename the loans module")
    box.fill("Read missing.txt")
    box.press("Enter")
    expect(page.locator(".reply").last).to_contain_text("Path not found")
    page.get_by_role("button", name="New chat").click()
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.locator("#sidebar")).to_be_hidden()
    expect(page.locator("#suggestions")).to_be_visible()
    assert page.evaluate("document.body.scrollWidth <= innerWidth")
    page.screenshot(path=output / "mobile.png")
    page.get_by_text("Give me a stand-up", exact=True).click()
    expect(page.locator(".reply").last).to_contain_text("Add renewal reminders")
    expect(page.locator(".reply").last).to_contain_text("Draft")
    assert page.evaluate("document.querySelector('#thread').scrollWidth <= innerWidth")
    page.get_by_role("button", name="Toggle color theme").click()
    expect(page.locator("html")).to_have_class("dark")
    page.get_by_role("button", name="Show sidebar").click()
    page.get_by_role("button", name="Compare main and review").click()
    expect(page.locator(".reply").first).to_contain_text("src/returns.py")


def main():
    output = Path(os.environ.get("RUNNER_TEMP", ".")) / "chat-previews"
    output.mkdir(exist_ok=True)
    # Open the public selector without credentials. Switch to fixtures before asking.
    env = {k: v for k, v in os.environ.items() if k not in {"GIT_MCP_REPO", "GIT_MCP_TOKEN"}}
    process = subprocess.Popen(["git-mcp-chat", "--no-browser"], env=env)
    try:
        for _ in range(80):
            if process.poll() is not None:
                raise RuntimeError("Chat server exited before the test.")
            try:
                with urlopen(URL + "config", timeout=1) as response:
                    assert response.status == 200
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise TimeoutError("Local server did not start.")
        with sync_playwright() as playwright:
            chrome = shutil.which("google-chrome")
            browser = playwright.chromium.launch(executable_path=chrome, headless=True)
            page = browser.new_page(viewport={"width": 1400, "height": 900})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            exercise(page, output)
            assert not errors, errors
            browser.close()
            print("Desktop and mobile chat checks passed.")
    finally:
        process.terminate()
        process.wait(timeout=10)


if __name__ == "__main__":
    main()
