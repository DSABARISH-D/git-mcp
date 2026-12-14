# Git MCP

[![Test Git MCP](https://github.com/DSABARISH-D/git-mcp/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/DSABARISH-D/git-mcp/actions/workflows/tests.yml)

Git MCP lets a recruiter ask about Sabarish’s public GitHub projects in one conversation. It reads project documentation, checks commit totals and links each answer to GitHub so a reader can verify it.

The web app connects a JavaScript chat interface to a Python Model Context Protocol (MCP) server. It retrieves public data from GitHub’s REST API. The hosted chat works without an AI subscription or GitHub sign-in.

[**Open the live chat**](https://git-mcp-sabarish.vercel.app/)

## Features

A recruiter can move from a portfolio overview to one repository, read its README and check how many commits it has without losing the conversation. Project answers cite GitHub files and commit history.

Developers can browse files at a fixed revision, compare branches, review open issues and pull requests, and generate a linked stand-up briefing.

[GitHub chat](#chat-with-github) · [Two-minute demo](#two-minute-demo) · [Live GitHub](#query-github) · [Tool reference](#available-tools) · [Architecture](#architecture) · [Tests](#automated-checks)

## Chat with GitHub

The [public chat](https://git-mcp-sabarish.vercel.app/) opens on
[DSABARISH-D](https://github.com/DSABARISH-D). “My” refers to this account
for every visitor. Use the GitHub links to check individual results.

### Try an interview in one chat

Type a question in your own words. A project name, owner/repository pair
or GitHub repository URL can appear inside the question. The suggestions
are examples. If a name matches several projects, pick one or type its full name.

| Type this | What the chat should do |
| --- | --- |
| Tell me about Git MCP | Explain the project from its README, show the language and count commits on the default branch. |
| How many commits does it have? | Give the branch total, including other authors, with a history link. |
| How many commits did Sabarish make here? | Filter the same history by the GitHub author `DSABARISH-D`. |
| Show me its README | Display the file with a link to the exact revision. Type “continue” to read the next section. |
| How is it tested? | Find related passages in the README with links to their source lines. |
| What tech stack does it use? | Check GitHub’s language breakdown and dependency names from supported manifests. |
| Read the README of CivicConnect | Switch to `Civic-Issue-Reporting-App` without starting a new chat. |

Use **All activity** to return to the account. Select an earlier result
to revisit that project. Date filters use India time.

### Ask about the account

| Ask about the account | What the answer covers |
| --- | --- |
| What did I work on this week? | Projects by latest push, commits credited to the account and recent public events. Date filters use India time. |
| List all my repositories | Owned public projects, including forks, sorted by last push. Type “more” for the next page or “Open the second project” to explore it. |
| Show my latest 5 commit messages | Authored commits across public projects, including contributions to other owners’ repositories. |
| Which languages do I use? | Number of owned projects by primary language. Try “List my Java projects” to narrow the list. |
| Which projects have the most stars? | Owned projects ranked by stars received. |
| Show my open pull requests | Public pull requests the account opened. Try “Open issues across all my projects” to include other authors. |

Select any project name or **Explore** beside a result to ask about that
repository. Use the selector at the top to enter a different public GitHub
URL or try the fictional campus library. Select a branch or paste a commit
ID under the message box to change the revision for code and commits.

[Repository view](docs/chat.png) · [Offline branch comparison](docs/comparison.png) · [Mobile layout](docs/mobile.png)

| Ask in the chat | What you can do next |
| --- | --- |
| Show the last 3 commit messages | Read the author, date and up to 2,000 characters per message. Follow the link for the full commit. |
| What is this repository about? | Check the language, default branch, stars and forks. |
| Show the last 5 commits | Open a commit on GitHub or type “more” if another page exists. |
| List files in git_mcp | Click a file to preview it at the same revision. |
| Read README.md | Copy the preview or follow the source link. |
| Show open issues | Switch to pull requests and check draft labels. |
| Give me a stand-up | Review the last 48 hours of commits and current open work. |
| Compare main and review | In the sample repository, click the modified test to inspect its new import. |

**Public demo limits.** The server reads public GitHub data without a token.
It ranks README passages by the words in the question, related terms and
section headings. It shows the sources and flags missing information.
It cannot verify claims about personal responsibility, production usage
or business impact from commit counts alone. Chat history stays in the
browser tab and clears on reload. Never enter secrets. Repeated public
queries can reuse GitHub results for 45 seconds. GitHub’s public
event feed shows recent activity and can lag. Commit search covers indexed
default branches. A repository’s last push can come from a collaborator.
If GitHub limits requests, use **Try sample** to explore the fictional repository.

### Run the chat locally

**Windows** — Install Python 3.11 or newer. [Download the project](https://github.com/DSABARISH-D/git-mcp/archive/refs/heads/main.zip),
extract the ZIP, then double-click `start-chat.cmd` inside the extracted folder.
The first launch creates a virtual environment and installs dependencies there.
Keep the terminal open while chatting. Press Ctrl+C in that terminal to stop.

**Already installed** — Run `python -m git_mcp.chat` with the [project environment](#try-it-in-a-minute).
The app opens [127.0.0.1:8765](http://127.0.0.1:8765/) in your browser.
Use `--port 8766` if the port is busy or `--no-browser` to open it yourself.

The local launcher listens on this computer only.
Setting `GIT_MCP_REPO` or `GIT_MCP_TOKEN` at launch locks the app to one repository.
Keep any token in the server environment. Never paste it into chat.
Use `python -m git_mcp.chat --demo` to force offline mode.

**Optional AI summaries.** The [project answer tool](git_mcp/answers.py)
uses GitHub metadata and document retrieval. It does not read the entire
codebase. If you already run Ollama with a
downloaded model, try `python -m git_mcp.chat --ollama qwen3.5:4b`.
On Windows, use `.\start-chat.cmd --ollama qwen3.5:4b` in PowerShell from the extracted folder.
This sends the question and up to 12,000 characters of retrieved data to
the [Ollama chat API](https://docs.ollama.com/api/chat) on this computer.
Use a local model you trust with the repository. Check generated text against
the evidence below it. If Ollama is unavailable, the records still appear.

## Try it in a minute

Use Git and Python 3.11 or newer. The first install downloads dependencies.
After that, the review runs offline without an AI account or GitHub token.
It starts a real MCP client and server with fictional GitHub responses.

**Windows PowerShell**

```powershell
git clone https://github.com/DSABARISH-D/git-mcp.git
cd git-mcp
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe -m git_mcp.demo --review
```

**macOS and Linux**

```sh
git clone https://github.com/DSABARISH-D/git-mcp.git
cd git-mcp
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/python -m git_mcp.demo --review
```

## Two-minute demo

**A teammate renamed a Python module. Did the test follow the rename?**
Run the last command above and talk through the three sections in the terminal.

| Time | What to show | What to explain |
| --- | --- | --- |
| 0–20 s | Fictional campus library | The client starts a local Python MCP server. Only the GitHub responses are simulated. |
| 20–50 s | Change map | Comparing `main` to `review` finds two files. The module moves from `src/loans.py` to `src/returns.py` with no lines changed. The test has one line added and one removed. |
| 50–90 s | Test diff | The client picks the modified test from the map and reads it at two fixed commit IDs. Its import follows the rename. The assertion still checks that a book due today is on time. |
| 90–120 s | Stand-up | The client requests the `standup` prompt at the reviewed commit. Show the rename commit and open work. PR #12 is a draft and #9 is open. Neither is evidence of a deployment. |

The two lines that answer the review question appear in `tests/test_loans.py`.

```diff
-from src.loans import is_overdue
+from src.returns import is_overdue
```

The demo compares text. A reviewer still needs a test run to confirm the code
works. The last section displays the prompt's data directly, so the walkthrough
needs no language model. `--review` always uses the sample branches. For a real
repository, use [live mode](#query-github) with `--compare` or `--standup`.

## Explore the sample repository

Omit `--review` to see the available tools, recent commits and a README preview.

```text
Offline demo (fictional repository)
Tools: repository_overview, project_answer, recent_commits, list_directory, preview_file, list_open_issues, list_open_pull_requests, compare_refs, project_briefing
demo-owner/campus-library · Python · main
  aaaaaaa  Fix overdue counts for books returned today (Mira)
  bbbbbbb  Add tests for the return deadline (Dev)
  ccccccc  Show due dates on the loans page (Mira)
Files at aaaaaaa: src/, tests/, README.md
README.md · 43 bytes · 7ae100f
  | # Campus Library
  |
  | Track loans and returns.
```

### Show a bug fix in two commands

In the fictional campus library, a book due today appeared overdue. Run these
PowerShell commands to inspect the old and current versions of the same file.
On macOS or Linux use `.venv/bin/python` in place of the Windows interpreter.

```powershell
.\.venv\Scripts\python.exe -m git_mcp.demo --preview src/loans.py --ref before-fix
.\.venv\Scripts\python.exe -m git_mcp.demo --preview src/loans.py --ref main
```

| Revision | Condition | A book due today |
| --- | --- | --- |
| `before-fix` | `due <= today` | Counted as overdue |
| `main` | `due < today` | Still on time |

The client asks for recent commits, lists the parent directory and previews the
file at the selected commit. Compare the two file IDs printed above the code.

### Check open issues and pull requests

Run the offline triage demo from the project folder.

```powershell
.\.venv\Scripts\python.exe -m git_mcp.demo --triage
```

On macOS or Linux, run `.venv/bin/python -m git_mcp.demo --triage`.
The sample library has two issues (#11 and #7) and two pull requests.
PR #12 is a draft. PR #9 covers returns at midnight and is open for review.
The demo prints each item once, with labels and its last update time.
Add `--live` to query the configured repository and see GitHub links.

Try asking your MCP client “Which bugs are open, and which pull requests are
still drafts? Include links and check every page.”

Each tool reads one GitHub page, most recently updated first. The GitHub issues
feed also contains pull requests. The server filters those entries out of the
issues list. Even an empty page can have a `next_page`. Keep the same `limit`
and use the returned page number until `next_page` is null. For example, in the
offline demo, `list_open_issues(limit=1, page=1)` returns an empty list and
`next_page=2`. Page 2 contains issue #11.

### Compare two revisions

The sample `review` branch renames a Python module. Which test needs a new import?

```powershell
.\.venv\Scripts\python.exe -m git_mcp.demo --compare main review
```

On macOS or Linux, run `.venv/bin/python -m git_mcp.demo --compare main review`.
The comparison shows a rename with zero line changes in the module. The test
replaces one line to import `src.returns`.

```text
demo-owner/campus-library · main...review · ahead
1 ahead, 0 behind · merge base aaaaaaa
Files shown 2 · +1 -1 · Renames 1 · Likely tests 1
  src/  +0 -0
    renamed  src/loans.py -> src/returns.py  +0 -0
  tests/  +1 -1
    modified  test_loans.py  +1 -1 [likely test]
```

Try asking your MCP client “Compare main to review. Show the renamed file,
then preview the changed test at the head commit and explain its import.”
Use `--compare main main` for an identical pair or `--compare before-tests main`
to see the original test added alongside the bug fix.

### Prepare a stand-up

Run the first command for the last 48 hours. The second selects 4 March in
India time. The offline clock is fixed at noon UTC on 5 March 2026.

```powershell
.\.venv\Scripts\python.exe -m git_mcp.demo --standup
.\.venv\Scripts\python.exe -m git_mcp.demo --standup --since 2026-03-04T00:00:00+05:30 --until 2026-03-05T00:00:00+05:30
```

The first report shows the deadline test and the overdue-count fix. Only the
fix appears in the second window. Both reports show the two currently open
issues and two pending PRs, including draft #12. Add `--live` for real GitHub
links or `--ref review` to include the sample branch's rename in the default window.

In an MCP client that supports prompts, select **`standup`**. Leave the fields
blank for the default window or supply `since`, `until` and a branch or SHA in
`ref`. The server sends the writing instructions and the JSON evidence as
separate messages. The client's model writes up to six bullets, citing each
item and keeping open PRs pending. The command-line demo prints the evidence
directly and works without a model.

## Query GitHub

Add `--live` to the demo command to read **DSABARISH-D/git-mcp**. To choose
a different repository, set `GIT_MCP_REPO` before launching the process.

```powershell
$env:GIT_MCP_REPO = "DSABARISH-D/git-mcp"
.\.venv\Scripts\python.exe -m git_mcp.demo --live --preview git_mcp/server.py
```

For a repeatable live example, compare the first two milestones of this project.
The [GitHub comparison](https://github.com/DSABARISH-D/git-mcp/compare/6a9a2c534cc5c26faccbf6436dcfce25ab3f99a1...b7c226114eb55372d2235a4ca750c644743ee5e8)
covers 10 files, including two test files, with 376 lines added and 34 removed.

```powershell
$base = "6a9a2c534cc5c26faccbf6436dcfce25ab3f99a1"
$head = "b7c226114eb55372d2235a4ca750c644743ee5e8"
.\.venv\Scripts\python.exe -m git_mcp.demo --live --compare $base $head
```

For a live file preview on macOS or Linux, run the following command.

```sh
GIT_MCP_REPO=DSABARISH-D/git-mcp .venv/bin/python -m git_mcp.demo --live --preview git_mcp/server.py
```

Public queries work without a token, subject to GitHub's rate limits. For private
access, pass an optional fine-grained token via the server's `GIT_MCP_TOKEN`
environment variable. Scope it to the selected repository with read access to
Metadata and Contents for browsing and comparisons. For triage and stand-ups,
also grant read access to Issues and Pull requests. Keep the token out of chats,
source files and committed settings.
Only use a client you trust with the returned data.

## Available tools

The anonymous account view registers [`account_activity`](git_mcp/account.py)
for `DSABARISH-D`. Its views are `overview`, `repositories`, `languages`,
`stars`, `activity`, `commits`, `issues`, `pulls` and `profile`. The overview
combines three independent requests and labels missing sections. Repository
and event lists scan up to three pages of 100 items each. Search can return
up to 1,000 matches. Date filters include today, yesterday, this week
(starting Monday), this month and the last 7 or 30 days.

The command-line MCP server, offline demo and pinned local sessions use
the following repository tools only.

| Tool | Inputs | Result |
| --- | --- | --- |
| `repository_overview` | None | Default branch, visibility, language, description, stars, forks, last push and link |
| `project_answer` | Question, optional `ref` and `offset` | Project explanation, commit count, README text or matched passages with source links and coverage notes |
| `recent_commits` | Optional `ref` (branch or SHA), `limit` (1–20, default 5), `page` (default 1), `include_messages` (default false) | Subjects, authors, dates, full SHAs, links and `next_page`. With messages enabled, check `message_truncated` for previews over 2,000 characters. |
| `list_directory` | Optional `path` (root by default), `ref`, `limit` (1–100, default 30), `offset` (default 0) | Directories first, entry kinds, sizes, SHAs, directory link and `next_offset` |
| `preview_file` | Required `path`, optional `ref`, `max_chars` (1–8,000, default 2,000) | UTF-8 text, byte size, file SHA, commit SHA, permanent link and `truncated` |
| `list_open_issues` | Optional `limit` (1–20, default 5), `page` (default 1) | Open issue numbers, titles, labels, update times, links and `next_page` |
| `list_open_pull_requests` | Optional `limit` (1–20, default 5), `page` (default 1) | Open PR numbers, titles, labels, update times, links, `draft` (null if unknown) and `next_page` |
| `compare_refs` | Required `base` and `head` (branch names or commit SHAs) | Pinned comparison link, ahead/behind counts, directory groups, line changes, renames, likely tests and partial results |
| `project_briefing` | Optional `since`, `until`, `ref` and per-section `limit` (1–10, default 3) | Commit window in UTC, linked commits, current issues and PRs, status and notes for each source |

Each result identifies the repository and data source. Omitting `ref` uses the
default branch. Continue with the same `limit` and the returned `next_page`
until it is null. Commit subjects are limited to 200 characters. A subject
describes the author's intent. Inspect the linked diff before drawing conclusions
about the implementation.

### Browse a consistent snapshot

1. Call `list_directory` with `{"path":"git_mcp","ref":"main"}`.
2. Use the returned `commit_sha` as `ref` for follow-up calls, including
   `preview_file` with `path` set to `git_mcp/server.py`. A branch can move between calls.
3. Use `next_offset` to continue a directory listing. If `github_truncated` is true,
   GitHub supplied a partial tree. A missing entry in that tree is inconclusive.

`sha` identifies a directory tree or file blob. `commit_sha` identifies the revision
used in the source link. A preview with `truncated: true` shows only the first
characters. Follow the link to read the rest.

Use unencoded paths relative to the repository root, with forward slashes and
at most 16 components and 1,024 characters. The server rejects absolute paths,
dot segments, backslashes, encoded escapes and control characters. It lists
symlinks and submodules without following them. It only previews regular UTF-8
text files up to 256 KiB. It checks size before downloading the blob and checks
the entire file for binary content before returning any text.

### Read a change map

`compare_refs` resolves both revisions to commit IDs and uses GitHub's
[three-dot comparison](https://docs.github.com/en/pull-requests/reference/branches).
It shows what `head` introduced since the branches' common ancestor. When
`head` is behind `base`, the file list can be empty. Check `status`,
`ahead_by` and `behind_by` to distinguish this case from identical revisions.

- **Directories.** Each file belongs to its immediate parent folder. The root is
  `.`. A rename counts once under its destination and retains `previous_path`.
  Use `head_sha` to preview new content and `merge_base_sha` for the old path.
- **Likely tests.** The server checks the reported path. It matches folders named
  `test`, `tests`, `__tests__`, `spec` or `specs`, and filenames matching
  `test_*.*`, `*_test.*`, `*.test.*` or `*.spec.*`, ignoring case. It also
  recognizes Java and Kotlin files ending in `Test` or `Tests` before the extension,
  with that exact capitalization. Fixtures in test folders can match too.
- **Incomplete results.** GitHub's [comparison API](https://docs.github.com/en/rest/commits/commits#compare-two-commits)
  returns up to 300 files on the first page. The tool sets `partial` at exactly
  300 because additional files may exist. It also reports missing file lists,
  incomplete rename details, missing line counts and explicit truncation in
  `partial_reasons`. Totals cover the displayed files. An unknown line count
  produces a null sum for that metric, shown as `?` in the demo.

### Read a briefing

The server includes commits at or after `since` and strictly before `until`,
using the committer's timestamp. Supply whole seconds and a time zone, such
as `2026-03-04T00:00:00Z` or `2026-03-04T05:30:00+05:30` (1970–2099 UTC).
The end defaults to now and the start defaults to 48 hours before the end.
The branch and dates apply only to commits. Open work reflects the whole
repository at query time, sorted by latest update.

Each source has its own status. The server reads up to three pages of 20
rows per source, skipping duplicate links and PRs in the issue feed.

| Status | How to read it |
| --- | --- |
| `ok` | The section contains the matching items. |
| `empty` | The query succeeded and found no matches. |
| `partial` | Check the note for a limit, a missing commit date or a later page that failed. More items may exist. |
| `unavailable` | The first request failed. Other sections can still contain results. |

Try `--standup --since 2026-03-05T00:00:00Z` to see an empty commit window on
the sample default branch. Try `--standup --ref missing` to see an unavailable
commit source. The demo still prints the open work and exits with code 1
when a source is unavailable.

## Use it with VS Code

After installing the project, open this folder in VS Code and add the following
to `.vscode/mcp.json` for Windows. On macOS or Linux, use
`${workspaceFolder}/.venv/bin/python` as the command.

```json
{
  "servers": {
    "git-mcp": {
      "type": "stdio",
      "command": "${workspaceFolder}/.venv/Scripts/python.exe",
      "args": ["-m", "git_mcp"],
      "env": { "GIT_MCP_REPO": "DSABARISH-D/git-mcp" }
    }
  }
}
```

Start the server from the [VS Code MCP configuration](https://code.visualstudio.com/docs/agent-customization/mcp-servers)
and ask the question at the top of this page. Append `"--demo"` to `args` to
try the fictional repository. In other stdio clients, use the same interpreter
and arguments. Running `python -m git_mcp` on its own waits for MCP messages.
Use `python -m git_mcp.demo` for human-readable output.

## Project answers

The [conversation handler](git_mcp/conversation.py) matches the question
against current public repository names, allowing spaces, underscores
and hyphens. It also recognizes CivicConnect, the title used in that
project’s README. A selected project stays attached to later questions
until the visitor switches. Each request opens a fresh read-only MCP session.

The [answer tool](git_mcp/answers.py) reads the default or selected branch.
It asks GitHub for one commit per page and reads the last page number.
When GitHub provides only a next link, it scans up to three pages of 100
commits pinned to the same revision. The tool labels an uncertain total
as unavailable. A branch total counts commits reachable from that revision.
The account view uses GitHub’s author search, which has different coverage.

The tool reads GitHub’s preferred README at the resolved commit, including
supported names such as `README.rst` and locations such as `docs/`.
It searches up to 256 KiB of UTF-8 text and displays up to 5,000 characters
per page. A follow-up page keeps the same commit. The
[passage ranker](git_mcp/evidence.py) weights uncommon matching terms
and headings, then returns short excerpts. When the README has no matching passage,
it can check up to two small root documents such as `ARCHITECTURE.md` or `ROADMAP.md`.
For technology questions, the tool can also read
dependency names from regular root files named `pyproject.toml`,
`package.json` and `requirements.txt`. No project code runs on the server.

## Architecture

The web stack uses JavaScript, HTML and CSS in the browser. Python runs the Starlette web app and the MCP server. The server calls the GitHub REST API with HTTPX and validates its results with Pydantic. Vercel hosts the public site.

The CLI and editor clients use standard input and output. The browser
talks to a Python app that opens an in-memory MCP session for each question.
The browser and terminal share the same read-only repository tools.

```mermaid
flowchart TD
    Client["Demo CLI or MCP client"] <-->|"stdio"| Server["Python FastMCP server"]
    Chat["Browser chat"] <-->|"HTTP"| App["Hosted or local Python app"]
    App <-->|"In-memory MCP"| Server
    Server --> Tools["Project answers, browsing, triage and comparison"]
    Server --> Briefing["Project briefing and stand-up prompt"]
    Tools --> Adapter["GitHub client"]
    Briefing --> Adapter
    Adapter -->|"Live GET requests"| API["GitHub REST API"]
    Adapter -->|"Offline"| Fixtures["Fictional HTTP responses"]
```

- [Server](git_mcp/server.py) registers tools and the stand-up prompt with the Python MCP SDK and validates inputs.
- [Chat](git_mcp/chat.py) serves the [browser interface](git_mcp/web). The browser sends a question or file selection. Python chooses the tool and keeps credentials out of the page.
- [Public entry point](git_mcp/hosted.py) runs on Vercel. The [project configuration](pyproject.toml) points to the ASGI app. It accepts questions from the same HTTPS origin on assigned domains and ignores local credentials and Ollama settings.
- [GitHub client](git_mcp/github.py) makes GET requests to a fixed API host with a timeout. It does not follow redirects or send raw error bodies to the assistant.
- [Result models](git_mcp/models.py) define the fields clients can see. Tool callers cannot choose a new repository or supply credentials.
- [Repository browser](git_mcp/contents.py) resolves the ref once and follows Git tree IDs. Each nested directory takes one additional API request. A preview downloads the selected regular file blob.
- [Comparison](git_mcp/comparison.py) builds the change map from file metadata and omits patch text.
- [Briefing](git_mcp/briefing.py) reads three sources concurrently and preserves the results from each successful request.
- [Demo client](git_mcp/demo.py) uses the comparison's merge base and head commit for both previews in `--review`. It builds the test diff locally. [Fixtures](git_mcp/fixtures.py) supply the offline responses.

### Limitations

- A repository question reads one selected project. Account reports can span public projects. The tools cannot see uncommitted changes, modify repositories or execute code. Treat repository text as untrusted data.
- A branch can move between calls. Use the returned commit ID when following a link or previewing another file. File previews accept regular UTF-8 files up to 256 KiB and return at most 8,000 characters.
- [Change maps](#read-a-change-map) flag the 300-file boundary. A test-like path is a clue for review. The server has no test runner.
- [Briefings](#read-a-briefing) combine historical commits with current open work. Rate limits, missing permissions and bounded pages can leave gaps. Check each section's status before reporting that nothing happened.

## Automated checks

Git MCP is tested with Python’s unittest framework and Playwright in Chrome. GitHub Actions checks the installed package on Windows and Linux and reads the pushed revision through MCP.

Run the network-free suite with the virtual environment's Python interpreter.

```sh
python -m unittest discover -s tests -v
python -m git_mcp.demo
python -m git_mcp.demo --review
```

The [GitHub Actions workflow](.github/workflows/tests.yml) creates fresh virtual
environments on Linux (Python 3.11 and 3.12) and Windows (Python 3.12). It
installs the package, runs `pip check` and verifies the import comes from the
virtual environment. Tests and demo commands run outside the checkout.
On pushes to `main`, Linux also reads this repository, previews the server at the
pushed commit and checks triage, the briefing and the comparison with the
previous commit when available.

The [account tests](tests/test_account.py) cover multi-project reports,
public-only access, date filters, pagination and partial GitHub outages.
The [interview tests](tests/test_answers.py) check project matching, commit totals,
README retrieval, citations, missing data and bounded dependency parsing.
The [chat tests](tests/test_chat.py) cover the original eight tools, source selection,
input checks and model fallback. [Hosted tests](tests/test_hosted.py) check
origin restrictions, anonymous reads and commit message limits. A separate [Chrome check](tests/browser_chat.py)
uses fixtures to test account and project follow-ups in one conversation,
desktop and mobile layouts, navigation and errors.

The [HTTP tests](tests/test_github.py) cover request construction, pagination,
empty repositories, redaction and failures. The [browser tests](tests/test_contents.py)
cover path handling, revision consistency, partial listings and file limits.
The [triage tests](tests/test_triage.py) cover mixed pages, empty results,
draft status and invalid responses.
The [comparison tests](tests/test_comparison.py) cover identical revisions,
renames, test detection, line totals and incomplete responses.
The [briefing tests](tests/test_briefing.py) cover time zones, limits and source failures.
The [stdio tests](tests/test_stdio.py) exercise tool discovery, output schemas,
validation and recovery across processes. They also compare the stand-up prompt's
evidence with the tool result. The [demo tests](tests/test_demo.py) run the full
review and check that mismatched or incomplete previews stop the diff.

See the [five-day roadmap](ROADMAP.md) for milestones and acceptance checks.
