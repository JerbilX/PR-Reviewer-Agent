# Ref: docs/adr/0001-arquitectura-skill-mas-cli-determinista.md
"""Deterministic PR context collector using `gh` CLI and `git`."""

from __future__ import annotations

import base64
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from pr_reviewer.models import CheckStatus, ContextBundle, IssueContext

_REMOTE_RE = re.compile(r"(?:github\.com[:/])([^/]+/[^/]+?)(?:\.git)?/?$")
_ISSUE_REF_RE = re.compile(
    r"(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?|refs?)\s+#(\d+)",
    re.IGNORECASE,
)
_BRANCH_ISSUE_RE = re.compile(r"(?:^|[/-])issue-(\d+)(?:$|[/-])|#(\d+)", re.IGNORECASE)
_REPO_SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class CollectorError(RuntimeError):
    """Raised when `gh` or `git` fails to collect required PR context."""


def _run_cmd(cmd: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Execute a subprocess command and return the completed process."""
    result = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        check=False,
    )
    if check and result.returncode != 0:
        stderr = result.stderr.strip() or result.stdout.strip()
        raise CollectorError(f"Command failed ({' '.join(cmd)}): {stderr}")
    return result


def parse_github_repo_from_remote(remote_url: str) -> str | None:
    """Extract `owner/repo` from a GitHub HTTPS or SSH remote URL."""
    match = _REMOTE_RE.search(remote_url.strip())
    return match.group(1) if match else None


def resolve_repo(repo_or_path: str) -> tuple[str, Path | None]:
    """Resolve an `owner/repo` slug and optional local repository path."""
    candidate = Path(repo_or_path).expanduser()
    if candidate.exists() and candidate.is_dir():
        local_path = candidate.resolve()
        remote_res = _run_cmd(["git", "remote", "get-url", "origin"], cwd=local_path, check=False)
        if remote_res.returncode == 0:
            parsed = parse_github_repo_from_remote(remote_res.stdout)
            if parsed:
                return parsed, local_path
        gh_res = _run_cmd(
            ["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"],
            cwd=local_path,
            check=False,
        )
        if gh_res.returncode == 0 and gh_res.stdout.strip():
            return gh_res.stdout.strip(), local_path
        raise CollectorError(f"Could not resolve GitHub repository from local path: {local_path}")

    slug = repo_or_path.strip()
    if not _REPO_SLUG_RE.match(slug):
        raise CollectorError(f"Invalid repository identifier (expected owner/repo or local path): {repo_or_path}")
    return slug, None


def extract_issue_numbers(pr_body: str, pr_title: str, head_ref: str) -> list[int]:
    """Extract unique linked GitHub issue numbers preserving discovery order."""
    found: list[int] = []
    seen: set[int] = set()

    for text in (pr_body or "", pr_title or ""):
        for match in _ISSUE_REF_RE.finditer(text):
            num = int(match.group(1))
            if num not in seen:
                seen.add(num)
                found.append(num)

    for match in _BRANCH_ISSUE_RE.finditer(head_ref or ""):
        raw = match.group(1) or match.group(2)
        if raw:
            num = int(raw)
            if num not in seen:
                seen.add(num)
                found.append(num)

    return found


def _should_include_adr(content: str) -> bool:
    """Include ADRs unless explicitly marked rejected or superseded in frontmatter."""
    if not content.startswith("---"):
        return True
    parts = content.split("---", 2)
    if len(parts) < 3:
        return True
    frontmatter = parts[1].lower()
    for line in frontmatter.splitlines():
        stripped = line.strip()
        if stripped.startswith("status:"):
            status_val = stripped.split(":", 1)[1].strip()
            if status_val.startswith("rejected") or status_val.startswith("superseded"):
                return False
    return True


def _read_remote_file_or_dir(repo: str, path: str, ref: str) -> dict[str, str]:
    """Fetch a file or markdown files in a directory from GitHub Contents API."""
    endpoint = f"repos/{repo}/contents/{path}?ref={ref}"
    res = _run_cmd(["gh", "api", endpoint], check=False)
    if res.returncode != 0:
        return {}

    try:
        payload: Any = json.loads(res.stdout)
    except json.JSONDecodeError:
        return {}

    docs: dict[str, str] = {}
    if isinstance(payload, dict) and payload.get("type") == "file" and payload.get("content"):
        decoded = base64.b64decode(payload["content"]).decode("utf-8", errors="replace")
        docs[path] = decoded
    elif isinstance(payload, list):
        for entry in sorted(payload, key=lambda item: item.get("name", "")):
            name = entry.get("name", "")
            entry_path = entry.get("path", "")
            if entry.get("type") == "file" and name.endswith(".md") and entry_path:
                docs.update(_read_remote_file_or_dir(repo, entry_path, ref))
    return docs


def collect_governance_docs(repo: str, local_path: Path | None, base_ref: str) -> dict[str, str]:
    """Collect `.agents/rules/`, `CONTRIBUTING.md`, and active `docs/adr/` documents."""
    docs: dict[str, str] = {}

    if local_path is not None:
        contributing = local_path / "CONTRIBUTING.md"
        if contributing.is_file():
            docs["CONTRIBUTING.md"] = contributing.read_text(encoding="utf-8", errors="replace")

        for rel_dir in (".agents/rules", "docs/adr"):
            target_dir = local_path / rel_dir
            if target_dir.is_dir():
                for md_file in sorted(target_dir.glob("*.md")):
                    content = md_file.read_text(encoding="utf-8", errors="replace")
                    if rel_dir == "docs/adr" and not _should_include_adr(content):
                        continue
                    docs[f"{rel_dir}/{md_file.name}"] = content
        return docs

    for target in ("CONTRIBUTING.md", ".agents/rules", "docs/adr"):
        fetched = _read_remote_file_or_dir(repo, target, base_ref)
        for doc_path, content in fetched.items():
            if doc_path.startswith("docs/adr/") and not _should_include_adr(content):
                continue
            docs[doc_path] = content

    return docs


def _collect_checks(repo: str, pr_number: int) -> list[CheckStatus]:
    """Collect PR status checks via `gh pr checks`, returning empty list if none exist."""
    res = _run_cmd(
        ["gh", "pr", "checks", str(pr_number), "--repo", repo, "--json", "name,state,bucket,link"],
        check=False,
    )
    if res.returncode != 0 or not res.stdout.strip():
        return []
    try:
        raw_checks = json.loads(res.stdout)
    except json.JSONDecodeError:
        return []
    return [
        CheckStatus(
            name=item.get("name", ""),
            state=item.get("state", ""),
            bucket=item.get("bucket", ""),
            link=item.get("link", ""),
        )
        for item in raw_checks
    ]


def _collect_issues(repo: str, issue_numbers: list[int]) -> list[IssueContext]:
    """Fetch each linked issue via `gh issue view`."""
    issues: list[IssueContext] = []
    for num in issue_numbers:
        res = _run_cmd(
            ["gh", "issue", "view", str(num), "--repo", repo, "--json", "number,title,body,state,url"],
            check=False,
        )
        if res.returncode != 0 or not res.stdout.strip():
            continue
        data = json.loads(res.stdout)
        issues.append(
            IssueContext(
                number=int(data["number"]),
                title=data.get("title", ""),
                body=data.get("body", ""),
                state=data.get("state", ""),
                url=data.get("url", ""),
            )
        )
    return issues


def _get_viewer_login() -> str | None:
    """Return the authenticated GitHub CLI username if available."""
    res = _run_cmd(["gh", "api", "user", "--jq", ".login"], check=False)
    if res.returncode == 0 and res.stdout.strip():
        return res.stdout.strip()
    return None


def collect_pr_context(repo_or_path: str, pr_number: int) -> ContextBundle:
    """Collect full PR metadata, diff, checks, linked issues, and governance rules."""
    repo, local_path = resolve_repo(repo_or_path)

    pr_view_res = _run_cmd(
        [
            "gh",
            "pr",
            "view",
            str(pr_number),
            "--repo",
            repo,
            "--json",
            "number,title,body,author,baseRefName,headRefName,url,files",
        ]
    )
    pr_data = json.loads(pr_view_res.stdout)
    diff_res = _run_cmd(["gh", "pr", "diff", str(pr_number), "--repo", repo])

    pr_body = pr_data.get("body", "") or ""
    pr_title = pr_data.get("title", "") or ""
    head_ref = pr_data.get("headRefName", "") or ""
    base_ref = pr_data.get("baseRefName", "dev") or "dev"

    issue_numbers = extract_issue_numbers(pr_body, pr_title, head_ref)
    issues = _collect_issues(repo, issue_numbers)
    checks = _collect_checks(repo, pr_number)
    governance_docs = collect_governance_docs(repo, local_path, base_ref)

    changed_files = [f.get("path", "") for f in pr_data.get("files", []) if f.get("path")]
    author_login = (pr_data.get("author") or {}).get("login", "")

    return ContextBundle(
        repo=repo,
        pr_number=int(pr_data["number"]),
        pr_title=pr_title,
        pr_body=pr_body,
        pr_url=pr_data.get("url", ""),
        pr_author=author_login,
        base_ref=base_ref,
        head_ref=head_ref,
        diff=diff_res.stdout,
        changed_files=changed_files,
        issues=issues,
        checks=checks,
        governance_docs=governance_docs,
        viewer_login=_get_viewer_login(),
        local_path=str(local_path) if local_path else None,
    )
