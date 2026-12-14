"use strict";

const $ = id => document.getElementById(id);
const shortcuts = [
  ["overview", "Overview", "What is this repository about?"],
  ["folder", "Browse files", "List files"],
  ["commit", "Commits", "Show the latest commits"],
  ["issue", "Issues", "Show open issues"],
  ["pull", "Pull requests", "Show open pull requests"]
];
const suggestions = [
  ["clock", "What changed recently?", "blue"],
  ["pull", "Show open pull requests", "purple"],
  ["file", "Read the README", "green"],
  ["summary", "Give me a stand-up", "orange"]
];
const accountShortcuts = [
  ["overview", "All activity", "Show my GitHub activity"],
  ["book", "Repositories", "List all my repositories"],
  ["commit", "My commits", "Show my latest 5 commit messages"],
  ["clock", "Event timeline", "Show my recent events"],
  ["issue", "My issues", "Show my open issues"],
  ["pull", "My pull requests", "Show my open pull requests"]
];
const accountSuggestions = [
  ["summary", "Show my GitHub activity", "blue"],
  ["folder", "List all my repositories", "purple"],
  ["file", "Tell me about CivicConnect", "green"],
  ["clock", "How many commits does Git MCP have?", "orange"]
];
const mobile = matchMedia("(max-width: 800px)");
const chats = [];
let config, current, noticeTimer;

function element(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}

function icon(name, small = false) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  svg.setAttribute("class", small ? "icon small" : "icon");
  svg.setAttribute("aria-hidden", "true");
  use.setAttribute("href", "#i-" + name);
  svg.append(use);
  return svg;
}

function button(cls, label, click, symbol) {
  const btn = element("button", cls);
  btn.type = "button";
  if (symbol) btn.append(icon(symbol));
  btn.append(document.createTextNode(label));
  btn.onclick = click;
  return btn;
}

function iconButton(title, symbol, click) {
  const btn = button("icon-btn", "", click, symbol);
  btn.title = title;
  btn.setAttribute("aria-label", title);
  return btn;
}

function notice(text) {
  clearTimeout(noticeTimer);
  $("notice").textContent = text;
  $("notice").hidden = false;
  noticeTimer = setTimeout(() => { $("notice").hidden = true; }, 2800);
}

function sidebar(open) {
  document.body.classList.toggle("collapsed", !open);
  $("shade").hidden = !(open && mobile.matches);
  $("sidebar").inert = !open;
  document.querySelector("main").inert = open && mobile.matches;
}

function select(chat) {
  current = chat;
  if (mobile.matches) sidebar(false);
  $("question").value = chat.draft;
  draw();
  if (!mobile.matches && chat.turns.length) $("question").focus();
}

function newChat(repo = current.repository, demo = current.demo) {
  select({repository: repo, demo, ref: null, turns: [], draft: "", pending: null});
}

function forget(chat) {
  chat.pending?.abort();
  chats.splice(chats.indexOf(chat), 1);
  if (chat === current) newChat();
  else historyList();
}

function historyList() {
  $("history").replaceChildren();
  if (!chats.length) $("history").append(element("p", "", "No chats yet"));
  for (const chat of chats) {
    const row = element("div", "hist" + (chat === current ? " active" : ""));
    const title = chat.turns[0].label;
    const item = button("", "", () => select(chat), "chat");
    item.title = (chat.repository || config.account) + " · " + title;
    item.append(element("span", "", title));
    row.append(item, iconButton("Remove chat", "close", () => forget(chat)));
    $("history").append(row);
  }
}

function dialog(title) {
  $("dialog-title").textContent = title;
  $("dialog-body").replaceChildren();
  $("dialog").showModal();
  return $("dialog-body");
}

function setting(isRepo) {
  const body = dialog(isRepo ? "Choose a repository" : "Choose a branch or commit");
  body.append(element("p", "", isRepo ?
    "Enter a public GitHub URL or owner/repository. Keep exploring in this conversation." :
    "Use a branch name or commit ID for files and commits. Issues and pull requests cover the whole repository."));
  const form = element("form");
  const input = element("input");
  input.placeholder = isRepo ? "owner/repository" : "Branch name or commit ID";
  input.setAttribute("aria-label", input.placeholder);
  input.maxLength = 200;
  input.required = true;
  input.value = isRepo ? (current.repository || config.repository) : (current.ref || "");
  input.oninput = () => input.setCustomValidity("");
  const submit = element("button", "primary", isRepo ? "Open repository" : "Use revision");
  submit.type = "submit";
  form.onsubmit = event => {
    event.preventDefault();
    let value = input.value.trim();
    if (isRepo) {
      value = value.replace(/^https:\/\/github\.com\//i, "").replace(/\/$/, "").replace(/\.git$/, "");
      if (!/^[a-z\d][a-z\d-]{0,38}\/[a-z\d_.-]{1,100}$/i.test(value) || /\/\.{1,2}$/.test(value)) {
        input.setCustomValidity("Use a GitHub repository like DSABARISH-D/git-mcp.");
        input.reportValidity();
        return;
      }
    }
    if (!value) return;
    $("dialog").close();
    if (isRepo) {
      openProject(value);
    } else {
      current.ref = value;
      draw();
    }
  };
  form.append(input, submit);
  body.append(form);
  if (isRepo && config.account) body.append(button("alt", "All projects by " + config.account, () => {
    $("dialog").close();
    askAccount("List all my repositories");
  }));
  body.append(button("alt", isRepo ? "Try the offline sample" : "Use default branch", () => {
    $("dialog").close();
    if (isRepo) {
      if (current.turns.length) openProject(config.sample, true);
      else newChat(config.sample, true);
    }
    else { current.ref = null; draw(); }
  }));
  input.focus();
  input.select();
}

function help() {
  const body = dialog("Help & examples");
  body.append(element("p", "", "This is a read-only chat. It uses Git MCP tools to answer common questions. Chats stay in this tab until you reload it."));
  if (config.hosted) {
    body.append(element("p", "", "Questions go to the public Git MCP server. It reads public GitHub data without signing in. Never paste tokens or private information."));
  }
  body.append(element("p", "", current.demo ? "The campus library is a fictional example. No requests go to GitHub." :
    "Select a folder to browse it or a file to read it. Open the source links to check results on GitHub."));
  if (config.model && !current.demo) {
    body.append(element("p", "", "Ollama will receive the question and retrieved facts for a summary using " + config.model + "."));
  }
  const examples = current.repository ? ["Tell me about this repository", "How many commits does it have?",
    "Read the README", "Show the last 3 commit messages", "List files in " + (current.demo ? "src" : "tests"),
    "Show open issues", "Give me a stand-up"] :
    ["Tell me about Git MCP", "Read the README of CivicConnect", "How many commits does git-mcp have?",
      "What tech stack does Git MCP use?", "What languages do I use?", "List my Python projects",
      "Show my GitHub activity", "Show my latest commit messages"];
  if (!current.repository) body.append(element("p", "", "“My” means " + config.account + ". Type a project name or GitHub URL in your question. Ask follow-ups without repeating the name. All activity returns to the account."));
  else if (current.demo) examples.push("Compare main and review");
  else body.append(element("p", "", "For a comparison, type “Compare main and feature” with your branch names."));
  for (const example of examples) body.append(button("nav-link", example, () => {
    $("dialog").close();
    ask(example);
  }, "arrow"));
}

// Repository data is plain text. Only the configured repository can supply external links.
function link(url, data, cls = "chip") {
  const root = "https://github.com/" + data.repository;
  if (data.source !== "github" || !(url === root || url?.startsWith(root + "/"))) return null;
  const node = element("a", cls);
  node.href = url;
  node.target = "_blank";
  node.rel = "noopener noreferrer";
  return node;
}

function tag(text, cls = "") {
  return element("span", "tag " + cls, text);
}

function row(symbol, title, meta, options = {}) {
  const item = options.link || (options.click ? button("row", "", options.click) : element("div", "row"));
  const details = element("div");
  details.append(element("strong", "", title));
  if (options.body) details.append(element("div", "message-body", options.body));
  if (options.truncated) details.append(element("div", "meta", "Message shortened · Open the commit to read more"));
  if (meta) details.append(element("div", "meta", meta));
  item.append(icon(symbol), details);
  if (options.tag) item.append(options.tag);
  if (options.link) item.append(icon("arrow", true));
  return item;
}

function date(stamp) {
  return stamp ? new Date(stamp).toLocaleDateString(undefined, {day:"numeric",month:"short",year:"numeric"}) : "";
}

function showItems(parent, data, items, kind) {
  if (!items.length) return;
  const list = element("div", "result");
  for (const item of items) {
    const options = {link: link(item.url, data, "row")};
    if (kind === "commit") {
      const meta = [item.sha.slice(0,7), item.author, date(item.committed_at)].filter(Boolean).join(" · ");
      const [title, ...body] = (item.message ?? item.subject).split("\n");
      options.body = body.join("\n").trim();
      options.truncated = item.message_truncated;
      list.append(row(kind, title || "Untitled commit", meta, options));
    } else {
      const meta = ["#" + item.number, date(item.updated_at), ...item.labels].filter(Boolean).join(" · ");
      if (kind === "pull") options.tag = item.draft == null ? tag("Draft unknown") :
        item.draft ? tag("Draft", "draft") : tag("Open", "open");
      list.append(row(kind, item.title, meta, options));
    }
  }
  parent.append(list);
}

function plural(count, noun) {
  return count + " " + noun + (count === 1 ? "" : "s");
}

function askAccount(text) {
  ask(text, {repository: null, ref: null, demo: false});
}

function openProject(repository, demo = false) {
  ask("Open " + repository, {text: "What is this repository about?", repository, demo, ref: null});
}

const reportViews = {
  repositories: ["Repositories", "List my repositories", "book"],
  commits: ["Authored commits", "Show my latest 5 commit messages", "commit"],
  activity: ["Public events", "Show my recent events", "clock"],
  issues: ["Issues", "Show my open issues", "issue"],
  pulls: ["Pull requests", "Show my open pull requests", "pull"]
};

function renderAccount(parent, turn) {
  const data = turn.result.data;
  const say = (value, cls = "") => parent.append(element("p", cls, value));
  const actions = element("div", "links");
  const choice = (label, text) => actions.append(button("chip", label, () => askAccount(text)));
  const isOverview = data.view === "overview";
  if (isOverview) say(data.summary, "report-title");
  if (data.view === "repositories" && /\b(?:files|readme|code)\b/i.test(turn.query.text)) {
    say("Choose a project below, then ask me to read its files.");
  }
  if (data.note && isOverview) say(data.note, "note");
  const sections = isOverview ? data.sections : [data];
  for (const part of sections) {
    const view = reportViews[part.view] || reportViews.repositories;
    if (isOverview) parent.append(element("h3", "", view[0]));
    say(part.summary);
    const repos = ["repositories", "languages", "stars"].includes(part.view);
    const list = element("div", "result");
    for (const item of part.items) {
      const box = element("div", "account-row");
      const context = {source: "github", repository: item.repository};
      const source = link(item.url, context, repos ? "icon-btn" : "row");
      const meta = [!repos && item.repository, item.date && (repos ? "Last push " : "") + date(item.date)]
        .filter(Boolean).join(" · ");
      if (repos) {
        box.append(row("book", item.title, meta, {
          click: () => openProject(item.repository), body: item.detail
        }));
        if (source) {
          source.setAttribute("aria-label", "View " + item.repository + " on GitHub");
          source.append(icon("arrow", true));
          box.append(source);
        }
      } else {
        box.append(row(view[2], item.title, meta, {link: source, body: item.detail}));
        const open = button("project-link", "Explore", () => openProject(item.repository));
        open.title = "Explore " + item.repository + " in this conversation";
        box.append(open);
      }
      list.append(box);
    }
    if (list.childElementCount) parent.append(list);
    if (part.note) say(part.note, "note");
    if (isOverview && part.next_page) {
      const period = turn.query.text.match(/\b(today|yesterday|this week|this month|last 7 days|last 30 days)\b/i);
      parent.append(button("chip", "More " + view[0].toLowerCase(), () =>
        askAccount(view[1] + (period ? " " + period[0] : ""))));
    }
  }
  if (data.next_page) {
    turn.more = {...turn.query, page: data.next_page};
    actions.append(button("chip", "Next page", () => ask("Next page", turn.more)));
  }
  if (data.view !== "repositories") choice("All repositories", "List all my repositories");
  if (data.view !== "commits") choice("My commits", "Show my latest 5 commit messages");
  if (data.view !== "languages") choice("Languages", "What languages do I use?");
  if (data.view !== "overview") choice("All activity", "Show my GitHub activity");
  const profile = link("https://github.com/" + data.account, {source: "github", repository: data.account});
  profile.append("GitHub profile", icon("arrow", true));
  actions.append(profile);
  parent.append(actions);
}

function renderResult(parent, turn) {
  if (turn.result.tool === "choose_repository") {
    const {choices, prompt} = turn.result.data;
    parent.append(element("p", "", prompt));
    const choicesBox = element("div", "links");
    for (const repository of choices.slice(0, 6)) {
      const name = repository.split("/")[1];
      choicesBox.append(button("chip", name, () =>
        ask(name, {repository, ref: null, demo: false, text: turn.query.text}), "book"));
    }
    parent.append(choicesBox);
    return;
  }
  if (turn.result.tool === "account_activity") {
    renderAccount(parent, turn);
    return;
  }
  // An earlier reply remains tied to its repository after switching projects.
  const here = (label, options = {}) => ask(label, {
    repository: turn.query.repository, demo: turn.query.demo, ref: turn.query.ref, ...options
  });
  const {tool, data: d, summary} = turn.result;
  const links = element("div", "links");
  const say = (text, cls = "") => parent.append(element("p", cls, text));
  const follow = (label, query) => links.append(button("chip", label, () => here(query)));
  const source = link(d.url, d);
  if (source) {
    source.append("View on GitHub", icon("arrow", true));
    links.append(source);
  }
  if (summary) {
    say(summary);
    say("Summary by " + config.model + " · Check the sources below.", "note");
  } else if (summary === null) {
    say("Ollama could not summarize this question. Here are the retrieved results.", "note");
  }
  const ref = d.ref || "the default branch";
  const count = d.totals;
  switch (tool) {
    case "project_answer": {
      say(d.summary);
      if (d.note) say(d.note, "note");
      if (d.readme != null) {
        const list = element("div", "result");
        const head = element("div", "file-head");
        head.append(icon("file"), element("span", "clip", "README · " + d.commit_sha.slice(0, 7)));
        list.append(head, element("pre", "readme-text", d.readme || "(Empty README)"));
        parent.append(list);
        if (d.next_offset != null) {
          turn.more = {...turn.query, text: "Read the README", offset: d.next_offset, ref: d.commit_sha};
          links.prepend(button("chip", "Continue README", () => ask("Continue README", turn.more)));
        }
      }
      for (const item of d.sources) {
        const source = link(item.url, d, item.text ? "citation" : "chip");
        if (item.text) {
          const passage = element("blockquote", "passage");
          passage.append(element("p", "", item.text));
          const label = source || element("span", "citation");
          label.append(item.label);
          if (source) label.append(icon("arrow", true));
          passage.append(label);
          parent.append(passage);
        } else if (source) {
          source.append(item.label, icon("arrow", true));
          links.prepend(source);
        }
      }
      if (d.readme == null && d.commit_sha) follow("Read README", "Read the README");
      if (d.commit_sha) follow("Browse files", "List files");
      break;
    }
    case "repository_overview": {
      say(d.description || d.repository + " has no description on GitHub.");
      const list = element("div", "result");
      list.append(row("book", d.repository, d.visibility + " · " + (d.language || "No primary language") +
        " · " + plural(d.stars, "star") + " · " + plural(d.forks, "fork")));
      list.append(row("branch", d.default_branch, "Default branch" + (d.pushed_at ? " · Last push " + date(d.pushed_at) : "")));
      parent.append(list);
      follow("Read README", "Read README.md");
      follow("Browse files", "List files");
      break;
    }
    case "recent_commits":
    case "list_open_issues":
    case "list_open_pull_requests": {
      const commits = tool === "recent_commits";
      const issues = tool === "list_open_issues";
      const kind = commits ? "commit" : issues ? "issue" : "pull";
      const items = d.commits || d.issues || d.pull_requests;
      const noun = commits ? (items[0]?.message != null ? "commit message" : "commit") :
        issues ? "open issue" : "open pull request";
      if (items.length) {
        say("Showing " + plural(items.length, noun) + (commits ? " on " + ref : " by latest update") +
          (d.page > 1 ? " · Page " + d.page : "") + ".");
        showItems(parent, d, items, kind);
      } else if (d.next_page || d.page > 1) {
        say("No matching entries on this page." + (d.next_page ? " Try the next page." : ""));
      } else {
        say("I found no " + noun + "s" + (commits ? " on " + ref : "") + ".");
      }
      if (d.next_page) {
        turn.more = {...turn.query, page: d.next_page};
        links.append(button("chip", "Next page", () => here("Next page", turn.more)));
      }
      if (!commits) follow(issues ? "Pull requests" : "Open issues", issues ? "Open pull requests" : "Open issues");
      break;
    }
    case "list_directory": {
      const label = d.path ? d.path + "/" : "the repository root";
      say((d.entries.length ? "Here’s what’s in " : "No entries to show in ") + label + " at " + d.commit_sha.slice(0, 7) + ".");
      const browse = (path, kind) => here((kind === "directory" ? "List files in " : "Read ") + (path || "root"),
        {selection: {path, kind}, ref: d.commit_sha});
      const list = element("div", "result");
      for (const item of d.entries) {
        const folder = item.kind === "directory";
        const title = item.path.split("/").pop() + (folder ? "/" : "");
        const options = {};
        if (folder || item.kind === "file") options.click = () => browse(item.path, item.kind);
        if (!folder) options.tag = tag(item.kind === "file" ? item.size_bytes.toLocaleString() + " B" : item.kind);
        list.append(row(folder ? "folder" : "file", title, "", options));
      }
      if (d.entries.length) parent.append(list);
      if (d.github_truncated) say("GitHub returned an incomplete directory.", "note");
      if (d.path) links.append(button("chip", "Parent folder", () => browse(d.path.split("/").slice(0,-1).join("/"), "directory"), "back"));
      if (d.next_offset != null) {
        turn.more = {...turn.query, offset: d.next_offset, ref: d.commit_sha};
        links.append(button("chip", "More files", () => here("More files", turn.more)));
      }
      break;
    }
    case "preview_file": {
      say(d.path + " · " + d.size_bytes.toLocaleString() + " bytes at " + d.commit_sha.slice(0,7));
      const list = element("div", "result");
      const head = element("div", "file-head");
      head.append(icon("file"), element("span", "clip", d.path), iconButton("Copy preview", "copy", async () => {
        try { await navigator.clipboard.writeText(d.text); notice("Preview copied"); }
        catch { notice("Select the text and press Ctrl+C to copy."); }
      }));
      list.append(head, element("pre", "", d.text || "(Empty file)"));
      parent.append(list);
      if (d.truncated) say("Preview truncated to " + d.text.length.toLocaleString() + " characters.", "note");
      const path = d.path.split("/").slice(0,-1).join("/");
      links.append(button("chip", "Browse folder", () => here("List files in " + (path || "root"), {
        selection: {kind:"directory", path}, ref: d.commit_sha
      })));
      break;
    }
    case "compare_refs": {
      say(d.head + " is " + d.ahead_by + " ahead and " + d.behind_by + " behind " + d.base + ". " +
        plural(count.file_count, "file") + " shown · +" + (count.additions ?? "?") + " / −" + (count.deletions ?? "?") +
        " · " + plural(count.likely_tests, "likely test") + ".");
      for (const reason of d.partial_reasons) say(reason, "note");
      for (const group of d.directories) {
        parent.append(element("h3", "", group.directory + "/"));
        const list = element("div", "result");
        for (const file of group.files) {
          const path = file.path;
          const name = file.previous_path ? file.previous_path + " → " + path : path;
          const label = file.status + (file.likely_test ? " · Likely test" : "");
          list.append(row("file", name, label, {
            tag: tag("+" + (file.additions ?? "?") + " −" + (file.deletions ?? "?")),
            click: () => here("Read " + path, {selection: {kind:"file", path},
              ref: file.status === "removed" ? d.merge_base_sha : d.head_sha})
          }));
        }
        parent.append(list);
      }
      break;
    }
    case "project_briefing":
      say("Here’s the 48-hour stand-up for " + ref + ". Issues and pull requests reflect what’s open now.");
      say(d.since + " to " + d.until + " (UTC)", "note");
      for (const [section, title, kind] of [[d.commits, "Commits", "commit"], [d.issues, "Open issues", "issue"],
        [d.pull_requests, "Open pull requests", "pull"]]) {
        const flag = {empty: "None found", partial: "Partial", unavailable: "Unavailable"}[section.status];
        parent.append(element("h3", "", title + (flag ? " · " + flag : "")));
        if (section.note) say(section.note, "note");
        showItems(parent, d, section.items, kind);
      }
      break;
  }
  if (links.childNodes.length) parent.append(links);
}

function renderTurn(turn) {
  const view = element("article", "turn");
  const author = element("div", "byline");
  const brand = element("img");
  brand.src = "/mark.svg";
  brand.alt = "";
  author.append(brand, "Git MCP");
  if (config.account) author.append(element("span", "by-scope", turn.query.demo ?
    "Offline demo" : turn.query.repository || config.account + " · All projects"));
  const reply = element("div", "reply");
  if (turn.error) {
    reply.append(element("p", "", turn.error));
    const actions = element("div", "links");
    actions.append(button("chip", "Try again", () => ask(turn.label, turn.query)), button("chip", "Examples", help));
    if (config.account && turn.query.repository) {
      actions.append(button("chip", "All activity", () => askAccount("Show my GitHub activity")));
    }
    if (!config.fixed && !turn.query.demo) actions.append(button("chip", "Try sample", () => openProject(config.sample, true)));
    reply.append(actions);
  } else if (!turn.result) {
    reply.append(element("p", "wait", current.demo ? "Reading sample data…" :
      config.model ? "Retrieving GitHub data and preparing a summary…" : "Reading GitHub…"));
  } else {
    renderResult(reply, turn);
  }
  view.append(element("div", "user", turn.label), author, reply);
  return view;
}

function updateSend() {
  const busy = !!current.pending;
  $("send").disabled = !busy && !$("question").value.trim();
  $("send").replaceChildren(icon(busy ? "stop" : "send"));
  $("send").title = busy ? "Stop" : "Send message";
  $("send").setAttribute("aria-label", $("send").title);
  $("question").required = !busy;
}

function draw() {
  const start = !current.turns.length;
  const account = !current.repository;
  const [owner, repo] = account ? [config.account, "All projects"] : current.repository.split("/");
  drawChoices(account);
  $("intro").querySelector("h1").textContent = account ? "Ask about Sabarish’s GitHub" : "Ask your repository";
  $("intro").querySelector("p").textContent = account ?
    "Name a project or paste its GitHub link. Ask follow-ups in your own words." :
    "Ask what it does, how it works or how many commits it has.";
  $("repo-text").replaceChildren(element("span", "owner", owner + " / "), element("b", "", repo));
  $("repo").title = config.fixed ? current.repository : "Switch repository";
  $("repo-down").toggleAttribute("hidden", config.fixed);
  $("mode").textContent = current.demo ? "Offline demo" : "Live GitHub";
  $("mode").classList.toggle("demo", current.demo);
  $("ref-name").textContent = account ? "Choose a project" : current.ref || "Default branch";
  $("ref").title = account ? "Choose a repository" : "Choose a branch or commit";
  $("ref").disabled = !!current.pending;
  $("repo").disabled = !!current.pending || config.fixed;
  $("stage").classList.toggle("start", start);
  $("intro").hidden = !start;
  $("examples-label").hidden = !start;
  $("suggestions").hidden = !start;
  $("hint").hidden = start;
  $("thread").hidden = start;
  $("question").placeholder = start ? (account ? "What does Git MCP do?" : "What would you like to know about this project?") : "Ask a follow-up…";
  $("thread").replaceChildren(...current.turns.map(renderTurn));
  historyList();
  updateSend();
  const thread = $("thread");
  const last = thread.lastElementChild;
  if (last) thread.scrollTop = Math.min(thread.scrollHeight, last.offsetTop - thread.offsetTop - 16);
}

function contextFor(question, previous) {
  if (previous?.more && /^(next( page)?|more( files)?|show more|continue)[.!]?$/i.test(question)) {
    return previous.more;
  }
  if (!config.account) return {};
  if (/\b(?:all (?:my )?(?:projects|repos|repositories|activity)|my (?:github|account|repositories|projects)|across (?:my|all)|back to (?:the )?account)\b/i.test(question)) {
    return {repository: null, ref: null, demo: false};
  }
  if (current.demo) return {};
  if (current.repository && !/\b(?:how many|total|number of|count)\b/i.test(question)
      && !/\b(?:in|from|for|on) (?:this|the) (?:repo|project|repository)\b/i.test(question)
      && /\b(?:my (?:full |public |recent |latest |last |open |\d+ )*(?:activity|events?|profile|commits?|commit messages?|issues?|pull requests?|prs?|languages?|followers)|what did i (?:do|work on))\b/i.test(question)) {
    return {repository: null, ref: null, demo: false};
  }
  // Follow-ups only use validated repository identifiers, never message or file text.
  const report = previous?.result?.data;
  const items = report?.sections?.length ? report.sections.flatMap(section => section.items) : report?.view && report.items;
  const which = question.match(/\b(first|second|third|fourth|fifth|sixth|seventh|eighth)\b/i);
  const index = which ? ["first","second","third","fourth","fifth","sixth","seventh","eighth"].indexOf(which[1].toLowerCase()) : -1;
  if (previous?.result?.tool === "choose_repository") {
    const clean = text => text.toLowerCase().replace(/[^a-z0-9]/g, "");
    const exact = report.choices.filter(name => name === question || name.split("/")[1] === question);
    const named = exact.length ? exact : report.choices.filter(name => [clean(name), clean(name.split("/")[1])].includes(clean(question)));
    const repository = index >= 0 ? report.choices[index] : named.length === 1 ? named[0] : null;
    if (repository) return {repository, text: previous.query.text, ref: null};
    if (/^[\w.-]+$/.test(question)) return {text: previous.query.text + " " + question, ref: null};
  }
  if (items?.length && (index >= 0 || (items.length === 1 && /\b(?:this|that|its|it)\b/i.test(question)))) {
    const entry = items[Math.max(0, index)];
    if (entry) return {text: question.replace(/\b(?:the )?(?:first|second|third|fourth|fifth|sixth|seventh|eighth)(?: (?:one|project|repository|repo))?\b/i,
      "this repository"), repository: entry.repository, ref: null};
  }
  if (current.repository && previous?.result?.tool === "project_answer" && report.commit_count != null &&
      /^(?:(?:and|what about|how about) )?(?:today|yesterday|this week|this month|last 7 days|last 30 days)\??$/i.test(question)) {
    return {text: "How many commits " + question};
  }
  if (!current.repository && report?.view && /^(?:and |what about )?(today|yesterday|this week|this month|last 7 days|last 30 days)\??$/i.test(question)) {
    const view = reportViews[report.view];
    return {text: (view ? view[1] : "Show my GitHub activity") + " " + question};
  }
  return {};
}

async function ask(label, options = {}) {
  const chat = current;
  if (chat.pending || !label.trim()) return;
  const question = label.trim();
  const previous = chat.turns.at(-1);
  if (!Object.keys(options).length) options = contextFor(question, previous);
  // Follow-ups read the exact preview again. Repository text never becomes a command.
  if (previous?.result?.tool === "preview_file" && /\b(this file|that file|explain (it|this)|what does it do)\b/i.test(question) && !Object.keys(options).length) {
    const file = previous.result.data;
    options = {selection: {kind: "file", path: file.path}, ref: file.commit_sha};
  }
  const query = {text: question, ref: chat.ref, repository: chat.repository, demo: chat.demo, ...options};
  query.scope = query.repository ? "repository" : "account";
  const turn = {label: question, query};
  chat.turns.push(turn);
  const controller = new AbortController();
  chat.pending = controller;
  chat.draft = "";
  $("question").value = "";
  if (chats.includes(chat)) chats.splice(chats.indexOf(chat), 1);
  chats.unshift(chat);
  if (mobile.matches) sidebar(false);
  draw();
  if (!mobile.matches) $("question").focus();
  try {
    const response = await fetch("/ask", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(query),
      signal: controller.signal
    });
    const answer = await response.json();
    if (response.ok) {
      turn.result = answer;
      if (answer.tool === "choose_repository") return;
      // The server can resolve a named project in an account question or change
      // projects mid-thread. Persist that scope only after a successful reply.
      if (answer.data.repository && query.repository !== answer.data.repository) {
        query.repository = answer.data.repository;
        query.scope = "repository";
        query.ref = null;
      }
      if (chat.repository !== query.repository || chat.demo !== query.demo) {
        chat.repository = query.repository;
        chat.demo = query.demo;
        chat.ref = null;
      }
    }
    else turn.error = answer.error || "Could not retrieve that information.";
  } catch (error) {
    turn.error = error.name === "AbortError" ? "Request stopped." :
      config.hosted ? "Cannot reach the chat server. Please try again." :
        "Cannot reach the local chat server. Check the terminal and try again.";
  } finally {
    chat.pending = null;
    if (current === chat) draw();
  }
}

function drawChoices(account) {
  if ($("shortcuts").dataset.scope === String(account)) return;
  $("shortcuts").dataset.scope = String(account);
  $("shortcuts").replaceChildren();
  $("suggestions").replaceChildren();
  if (!account && config.account) {
    $("shortcuts").append(button("nav-link back-all", "All activity", () => askAccount("Show my GitHub activity"), "back"));
  }
  for (const [symbol, title, question] of (account ? accountShortcuts : shortcuts)) {
    $("shortcuts").append(button("nav-link", title, () => ask(question), symbol));
  }
  for (const [symbol, title, color] of (account ? accountSuggestions : suggestions)) {
    const item = button("suggestion", title, () => ask(title));
    const tile = element("span", "tile " + color);
    tile.append(icon(symbol));
    item.prepend(tile);
    item.append(icon("arrow", true));
    $("suggestions").append(item);
  }
}

async function init() {
  sidebar(!mobile.matches);
  mobile.addEventListener("change", () => sidebar(!mobile.matches));
  $("collapse").onclick = $("shade").onclick = () => sidebar(false);
  $("expand").onclick = () => sidebar(true);
  $("theme").onclick = () => {
    const dark = document.documentElement.classList.toggle("dark");
    $("theme").replaceChildren(icon(dark ? "sun" : "moon"));
  };
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && mobile.matches && !$("dialog").open) sidebar(false);
  });
  const response = await fetch("/config");
  if (!response.ok) throw new Error();
  config = await response.json();
  if (config.hosted) {
    $("source").hidden = false;
    suggestions[0] = ["commit", "Show the last 3 commit messages", "blue"];
    suggestions[1] = ["folder", "List files", "purple"];
  }
  $("repo").onclick = () => setting(true);
  $("ref").onclick = () => setting(!current.repository);
  $("new").onclick = () => { newChat(); $("question").focus(); };
  $("help").onclick = help;
  $("close").onclick = () => $("dialog").close();
  $("dialog").onclick = e => { if (e.target === $("dialog")) $("dialog").close(); };
  $("question").oninput = () => {
    current.draft = $("question").value;
    updateSend();
  };
  $("question").onkeydown = event => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      if (!current.pending) ask($("question").value);
    }
  };
  $("composer").onsubmit = event => {
    event.preventDefault();
    if (current.pending) current.pending.abort();
    else ask($("question").value);
  };
  newChat(config.account ? null : config.repository, config.demo);
}

init().catch(() => {
  $("intro").querySelector("p").textContent = "Unable to connect to Git MCP. Refresh this page to try again.";
});
