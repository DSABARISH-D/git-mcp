"""Browse Git trees one level at a time and preview small, regular text blobs."""

import base64
import re
from dataclasses import dataclass
from urllib.parse import quote

from .github import GitHub, GitHubError, checked_sha
from .models import DirectoryEntry, DirectoryListing, FilePreview

MAX_FILE_BYTES = 256 * 1024
MAX_PATH_LENGTH = 1024
MAX_DEPTH = 16
MAX_ENTRIES = 100
MAX_CHARS = 8000

# Git represents both symlinks and regular files as blobs. Inspect the mode first.
KINDS = {
    ("tree", "040000"): "directory",
    ("blob", "100644"): "file",
    ("blob", "100755"): "file",
    ("blob", "120000"): "symlink",
    ("commit", "160000"): "submodule",
}


def _parts(path: str, *, root_allowed: bool) -> list[str]:
    if not path and root_allowed:
        return []
    parts = path.split("/")
    if (
        len(path) > MAX_PATH_LENGTH
        or len(parts) > MAX_DEPTH
        or not path.isprintable()
        or "\\" in path
        or re.match(r"^[a-zA-Z]:", path)
        or re.search(r"%[0-9a-fA-F]{2}", path)
        or any(p in {"", ".", ".."} for p in parts)
    ):
        raise GitHubError(
            "Use an unencoded repository-relative path with / separators, "
            "no dot segments and at most 16 components."
        )
    return parts


@dataclass
class _Tree:
    sha: str
    entries: dict[str, DirectoryEntry]
    truncated: bool

    def lookup(self, name: str) -> DirectoryEntry:
        if name in self.entries:
            return self.entries[name]
        if self.truncated:
            raise GitHubError("GitHub returned a partial tree. Cannot confirm the requested path.")
        raise GitHubError("Path not found at this ref. Check spelling and case.")


async def _read_tree(github: GitHub, sha: str, prefix: str) -> _Tree:
    data = await github.git_object("trees", sha)
    entries = {}
    try:
        if not isinstance(data["truncated"], bool) or not isinstance(data["tree"], list):
            raise ValueError
        for item in data["tree"]:
            name = item["path"]
            if (
                not isinstance(name, str) or "/" in name or name in {"", ".", ".."}
                or name in entries
            ):
                raise ValueError
            kind = KINDS[item["type"], item["mode"]]
            size = item.get("size")
            if kind == "file" and (type(size) is not int or size < 0):
                raise ValueError
            entries[name] = DirectoryEntry(
                path=prefix + name,
                kind=kind,
                sha=checked_sha(item["sha"]),
                size_bytes=size if kind == "file" else None,
            )
        return _Tree(sha, entries, data["truncated"])
    except (ValueError, TypeError, KeyError):
        raise GitHubError("GitHub returned invalid directory data.") from None


async def _directory(github: GitHub, parts: list[str], ref: str | None) -> tuple[str, _Tree]:
    commit, root = await github.resolve_ref(ref)
    tree = await _read_tree(github, root, "")
    for name in parts:
        entry = tree.lookup(name)
        if entry.kind != "directory":
            raise GitHubError("Expected a directory. Symlinks and submodules are not followed.")
        tree = await _read_tree(github, entry.sha, entry.path + "/")
    return commit, tree


async def list_directory(
    github: GitHub, path: str = "", ref: str | None = None, limit: int = 30, offset: int = 0
) -> DirectoryListing:
    if not 1 <= limit <= MAX_ENTRIES or offset < 0:
        raise GitHubError("Use a limit of 1–100 and a nonnegative offset.")
    parts = _parts(path, root_allowed=True)
    commit, tree = await _directory(github, parts, ref)
    ordered = sorted(tree.entries.values(), key=lambda e: (e.kind != "directory", e.path))
    end = offset + limit
    suffix = "/" + quote(path) if path else ""
    return DirectoryListing(
        source=github.source,
        repository=github.repository,
        ref=ref,
        commit_sha=commit,
        path=path,
        sha=tree.sha,
        url=f"https://github.com/{github.repository}/tree/{commit}{suffix}",
        entries=ordered[offset:end],
        truncated=tree.truncated or end < len(ordered),
        next_offset=end if end < len(ordered) else None,
        github_truncated=tree.truncated,
    )


def _decode(data: dict, size: int) -> str:
    try:
        if data["encoding"] != "base64" or data["size"] != size:
            raise ValueError
        encoded = data["content"].replace("\n", "").replace("\r", "")
        if len(encoded) != 4 * ((size + 2) // 3):
            raise ValueError
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) != size:
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        raise GitHubError("GitHub returned invalid file data.") from None

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise GitHubError("Binary or non-UTF-8 content cannot be previewed.") from None
    if re.search(r"[\x00-\x08\x0b\x0e-\x1f\x7f-\x9f]", text):
        raise GitHubError("Binary content cannot be previewed.")
    return text


async def preview_file(
    github: GitHub, path: str, ref: str | None = None, max_chars: int = 2000
) -> FilePreview:
    if not 1 <= max_chars <= MAX_CHARS:
        raise GitHubError("Use a preview length of 1–8000 characters.")
    parts = _parts(path, root_allowed=False)
    commit, parent = await _directory(github, parts[:-1], ref)
    entry = parent.lookup(parts[-1])
    if entry.kind != "file" or entry.size_bytes is None:
        raise GitHubError("Only regular files can be previewed. Check the entry kind.")
    if entry.size_bytes > MAX_FILE_BYTES:
        raise GitHubError("File exceeds the 256 KiB preview limit.")
    data = await github.git_object("blobs", entry.sha)
    text = _decode(data, entry.size_bytes)
    return FilePreview(
        source=github.source,
        repository=github.repository,
        ref=ref,
        commit_sha=commit,
        path=path,
        sha=entry.sha,
        url=f"https://github.com/{github.repository}/blob/{commit}/{quote(path)}",
        size_bytes=entry.size_bytes,
        text=text[:max_chars],
        truncated=len(text) > max_chars,
    )
