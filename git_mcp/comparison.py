"""Build a directory map from GitHub's three-dot comparison of two pinned commits."""

from collections import defaultdict

from .github import GitHub, GitHubError, checked_sha
from .models import ChangeMap, ChangeTotals, DirectoryChanges, FileChange

GITHUB_FILE_LIMIT = 300
TEST_DIRECTORIES = {"test", "tests", "__tests__", "spec", "specs"}


def likely_test(path: str) -> bool:
    """Apply the path conventions in the README without opening repository files."""
    *folders, name = path.split("/")
    if any(folder.casefold() in TEST_DIRECTORIES for folder in folders):
        return True
    if name.endswith(("Test.java", "Tests.java", "Test.kt", "Tests.kt")):
        return True
    stem, dot, extension = name.casefold().rpartition(".")
    return bool(dot and extension) and (
        stem.startswith("test_") or stem.endswith(("_test", ".test", ".spec"))
    )


def _totals(files: list[FileChange]) -> ChangeTotals:
    # A missing line count makes that sum unknown, even if other files have counts.
    additions = [file.additions for file in files if file.additions is not None]
    deletions = [file.deletions for file in files if file.deletions is not None]
    return ChangeTotals(
        file_count=len(files),
        additions=sum(additions) if len(additions) == len(files) else None,
        deletions=sum(deletions) if len(deletions) == len(files) else None,
        renames=sum(file.status == "renamed" for file in files),
        likely_tests=sum(file.likely_test for file in files),
    )


def _file_changes(data: dict) -> tuple[list[FileChange], list[str]]:
    reasons = []
    if data.get("truncated") or data.get("too_large"):
        reasons.append("GitHub marked this comparison as incomplete.")
    rows = data.get("files")
    if rows is None:
        return [], reasons + ["GitHub omitted the changed-file list."]
    if not isinstance(rows, list):
        raise ValueError
    if len(rows) >= GITHUB_FILE_LIMIT:
        reasons.append("GitHub's 300-file limit was reached. More files may have changed.")

    changes = []
    for row in rows[:GITHUB_FILE_LIMIT]:
        path = row["filename"]
        if not isinstance(path, str):
            raise ValueError
        changes.append(FileChange(
            path=path,
            previous_path=row.get("previous_filename"),
            status=row["status"],
            additions=row.get("additions"),
            deletions=row.get("deletions"),
            likely_test=likely_test(path),
        ))
    if any(f.additions is None or f.deletions is None for f in changes):
        reasons.append("GitHub omitted line counts for some files. Affected sums are unknown.")
    if any(f.status == "renamed" and not f.previous_path for f in changes):
        reasons.append("GitHub omitted the original path for at least one rename.")
    return changes, reasons


def _group(files: list[FileChange]) -> list[DirectoryChanges]:
    grouped = defaultdict(list)
    for file in sorted(files, key=lambda f: f.path):
        directory = file.path.rpartition("/")[0] or "."
        grouped[directory].append(file)
    return [
        DirectoryChanges(directory=directory, totals=_totals(entries), files=entries)
        for directory, entries in sorted(grouped.items())
    ]


async def compare_refs(github: GitHub, base: str, head: str) -> ChangeMap:
    """Resolve each ref once. Only validated commit IDs enter the comparison URL."""
    base_sha, _ = await github.resolve_ref(base)
    head_sha = base_sha if base == head else (await github.resolve_ref(head))[0]
    if head_sha == base_sha:
        data = {
            "status": "identical", "ahead_by": 0, "behind_by": 0,
            "merge_base_commit": {"sha": base_sha}, "files": [],
        }
    else:
        data = await github.compare_commits(base_sha, head_sha)

    try:
        files, reasons = _file_changes(data)
        return ChangeMap(
            repository=github.repository,
            source=github.source,
            base=base,
            head=head,
            base_sha=base_sha,
            head_sha=head_sha,
            merge_base_sha=checked_sha(data["merge_base_commit"]["sha"]),
            url=f"https://github.com/{github.repository}/compare/{base_sha}...{head_sha}",
            status=data["status"],
            ahead_by=data["ahead_by"],
            behind_by=data["behind_by"],
            partial=bool(reasons),
            partial_reasons=reasons,
            totals=_totals(files),
            directories=_group(files),
        )
    except (KeyError, TypeError, ValueError):
        raise GitHubError("GitHub returned invalid comparison data.") from None
