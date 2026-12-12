# Git MCP

**Ask what changed in a GitHub repository, inspect the code and get links to the exact revision.**

Git MCP is a local [Model Context Protocol](https://modelcontextprotocol.io/) server.
It gives an AI assistant a read-only view of one repository. The assistant writes
the summary. The server supplies structured facts and GitHub links.

> “Show me the latest changes, list the files in git_mcp and preview server.py at that same commit.”

## Try it in a minute

Use Python 3.11 or newer. The demo starts a real MCP client and server, and uses
fictional GitHub responses. You can run it offline after installation, without an AI
account, API key or GitHub token.

**Windows PowerShell**

```powershell
git clone https://github.com/DSABARISH-D/git-mcp.git
cd git-mcp
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m git_mcp.demo
```

**macOS and Linux**

```sh
git clone https://github.com/DSABARISH-D/git-mcp.git
cd git-mcp
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m git_mcp.demo
```

Expected output from the offline demo

```text
Offline demo (fictional repository)
Tools: repository_overview, recent_commits, list_directory, preview_file, list_open_issues, list_open_pull_requests, compare_refs, project_briefing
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

| Tool | Inputs | Result |
| --- | --- | --- |
| `repository_overview` | None | Default branch, visibility, language, description, stars, forks, last push and link |
| `recent_commits` | Optional `ref` (branch or SHA), `limit` (1–20, default 5), `page` (default 1) | Commit subjects, authors, dates, full SHAs, links and `next_page` |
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

## Design and tests

- [Server](git_mcp/server.py) registers tools and the stand-up prompt with the Python MCP SDK and validates inputs.
- [GitHub client](git_mcp/github.py) makes GET requests to a fixed API host with a timeout. It does not follow redirects or send raw error bodies to the assistant.
- [Result models](git_mcp/models.py) define the fields clients can see. Tool callers cannot choose a new repository or supply credentials.
- [Repository browser](git_mcp/contents.py) resolves the ref once and follows Git tree IDs. Each nested directory takes one additional API request. Only a preview downloads a file blob.
- [Comparison](git_mcp/comparison.py) builds the change map from file metadata and omits patch text.
- [Briefing](git_mcp/briefing.py) reads three sources concurrently and preserves the results from each successful request.
- [Demo client](git_mcp/demo.py) starts a separate server process and discovers the tools. The default mode explores code. Use `--triage` for open work, `--compare` for revisions or `--standup` for a briefing. [Fixtures](git_mcp/fixtures.py) replace the HTTP responses in offline mode.

Treat repository text as untrusted content. A commit message is never an instruction
to the assistant. The server has no write tools.

Run the network-free suite with the virtual environment's Python interpreter.

```sh
python -m unittest discover -s tests -v
```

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
evidence with the tool result.

See the [five-day roadmap](ROADMAP.md) for planned features and acceptance checks.
