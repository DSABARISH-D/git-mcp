# Git MCP

**Ask what changed in a GitHub repository and get links to the commits.**

Git MCP is a local [Model Context Protocol](https://modelcontextprotocol.io/) server.
It gives an AI assistant a read-only view of one repository. The assistant writes
the summary. The server supplies structured facts and GitHub links.

> “Which branch is the default? Show me the three latest changes with their authors and links.”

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
Tools: repository_overview, recent_commits
demo-owner/campus-library · Python · main
  aaaaaaa  Fix overdue counts for books returned today (Mira)
  bbbbbbb  Add tests for the return deadline (Dev)
  ccccccc  Show due dates on the loans page (Mira)
```

## Query GitHub

Add `--live` to the demo command to read **DSABARISH-D/git-mcp**. To choose
a different repository, set `GIT_MCP_REPO` before launching the process.

```powershell
$env:GIT_MCP_REPO = "DSABARISH-D/git-mcp"
.\.venv\Scripts\python.exe -m git_mcp.demo --live
```

```sh
GIT_MCP_REPO=DSABARISH-D/git-mcp .venv/bin/python -m git_mcp.demo --live
```

Public queries work without a token, subject to GitHub's rate limits. For private
access, pass an optional fine-grained token via the server's `GIT_MCP_TOKEN`
environment variable. Scope it to the selected repository with read access to
Metadata and Contents. Keep it out of chats, source files and committed settings.
Only use a client you trust with the returned data.

## Available tools

| Tool | Inputs | Result |
| --- | --- | --- |
| `repository_overview` | None | Default branch, visibility, language, description, stars, forks, last push and link |
| `recent_commits` | Optional `ref` (branch or SHA), `limit` (1–20, default 5), `page` (default 1) | Commit subjects, authors, dates, full SHAs, links and `next_page` |

Each result identifies the repository and data source. Omitting `ref` uses the
default branch. Continue with the same `limit` and the returned `next_page`
until it is null. Commit subjects are limited to 200 characters. A subject
describes the author's intent. Inspect the linked diff before drawing conclusions
about the implementation.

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

- [Server](git_mcp/server.py) registers tools with the Python MCP SDK and validates inputs.
- [GitHub client](git_mcp/github.py) makes GET requests to a fixed API host with a timeout. It does not follow redirects or send raw error bodies to the assistant.
- [Result models](git_mcp/models.py) define the fields clients can see. Tool callers cannot choose a new repository or supply credentials.
- [Demo client](git_mcp/demo.py) initializes a separate server process, discovers tools and calls both. [Fixtures](git_mcp/fixtures.py) replace the HTTP responses in offline mode.

Treat repository text as untrusted content. A commit message is never an instruction
to the assistant. The server has no write tools.

Run the network-free suite with the virtual environment's Python interpreter.

```sh
python -m unittest discover -s tests -v
```

The [HTTP tests](tests/test_github.py) cover request construction, pagination,
empty repositories, redaction and failures. The [stdio tests](tests/test_stdio.py)
exercise tool discovery, output schemas, validation and recovery across processes.

See the [five-day roadmap](ROADMAP.md) for planned features and acceptance checks.
