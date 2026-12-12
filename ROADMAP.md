# Git MCP · Five-day build plan

**Goal** — Ask an AI assistant “What changed here, what needs review, and where is the evidence?” Get a short answer with links back to GitHub.

The local Python server exposes read-only tools over the Model Context Protocol (MCP). The user chooses one repository when starting the server. The client handles natural language. The server fetches GitHub data, applies predictable rules and returns structured results.

## Starting point

Build the stdio server, a small GitHub REST client, repository overview and recent commit tools, and a repeatable offline demo. Keep credentials outside the codebase.

## Milestones

- [x] **Day 1 · Explore the code.** `list_directory` and `preview_file` return permanent source links and Git object IDs at a chosen revision. Both flag partial output. [Tests](tests/test_contents.py) cover nested folders, missing paths, binary content and size limits. Try the [sample bug fix](README.md#show-a-bug-fix-in-two-commands).
- [x] **Day 2 · Triage work.** `list_open_issues` and `list_open_pull_requests` show labels, update times, links and PR draft status. [Tests](tests/test_triage.py) verify that PRs appear once and that pagination continues across a page containing only PRs. Try the [triage demo](README.md#check-open-issues-and-pull-requests).
- [x] **Day 3 · Map a change.** `compare_refs` groups files by directory and reports additions, deletions, renames and likely tests. See the [matching rules and limits](README.md#read-a-change-map), [tests](tests/test_comparison.py) for identical revisions, renames and partial results, and the [comparison demo](README.md#compare-two-revisions).
- [x] **Day 4 · Prepare a project briefing.** `project_briefing` combines commits in a selected window with current issues and PRs. The `standup` MCP prompt asks for a short update with links and keeps open PRs pending. [Tests](tests/test_briefing.py) distinguish empty, partial and unavailable sources. Try the [stand-up demo](README.md#prepare-a-stand-up).
- [x] **Day 5 · Make it easy to demonstrate.** The [two-minute demo](README.md#two-minute-demo) follows a rename through the test diff and stand-up. See [setup](README.md#try-it-in-a-minute), [architecture](README.md#architecture), [limitations](README.md#limitations) and [review tests](tests/test_demo.py). [Automated checks](.github/workflows/tests.yml) install in fresh environments and run the full suite. Pushes to main also query this public repository.

## Definition of done

Each milestone includes working code, tests for success and failure, updated examples and a focused commit. Check the box only when its behavior is verified. Keep demo responses clearly labeled, keep ordinary tests offline and treat all repository text as untrusted data. The server must never push, merge or modify the repository.
