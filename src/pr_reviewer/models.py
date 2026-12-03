# Ref: docs/adr/0001-arquitectura-skill-mas-cli-determinista.md
"""Domain models for PR-Reviewer-Agent."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class Severity(StrEnum):
    """Severity levels for review findings."""

    BLOCKER = "BLOCKER"
    WARNING = "WARNING"
    SUGGESTION = "SUGGESTION"


class Verdict(StrEnum):
    """Final review verdict."""

    APPROVE = "APPROVE"
    REQUEST_CHANGES = "REQUEST_CHANGES"


@dataclass(slots=True)
class IssueContext:
    """Linked GitHub issue metadata and body."""

    number: int
    title: str
    body: str
    state: str
    url: str


@dataclass(slots=True)
class CheckStatus:
    """CI/status check result for a PR."""

    name: str
    state: str
    bucket: str
    link: str = ""

    @property
    def is_failing(self) -> bool:
        """Return True when the check failed or was cancelled."""
        return self.bucket.lower() in {"fail", "cancel"}


@dataclass(slots=True)
class ContextBundle:
    """Full deterministic context collected for a PR review."""

    repo: str
    pr_number: int
    pr_title: str
    pr_body: str
    pr_url: str
    pr_author: str
    base_ref: str
    head_ref: str
    diff: str
    changed_files: list[str] = field(default_factory=list)
    issues: list[IssueContext] = field(default_factory=list)
    checks: list[CheckStatus] = field(default_factory=list)
    governance_docs: dict[str, str] = field(default_factory=dict)
    viewer_login: str | None = None
    local_path: str | None = None

    def to_dict(self, compact: bool = False) -> dict[str, Any]:
        """Serialize bundle to a JSON-compatible dictionary."""
        data = asdict(self)
        if not compact:
            return data

        data["governance_docs"] = {
            path: _summarize_governance_doc(content)
            for path, content in self.governance_docs.items()
        }
        data["issues"] = [
            {**issue, "body": _compact_issue_body(issue.get("body", ""))}
            for issue in data["issues"]
        ]
        return data


def _summarize_governance_doc(content: str) -> str:
    """Return a compact one-line summary for a governance document."""
    status = ""
    title = ""
    lines = content.splitlines()
    idx = 0

    if lines and lines[0].strip() == "---":
        idx = 1
        while idx < len(lines) and lines[idx].strip() != "---":
            stripped = lines[idx].strip()
            if stripped.lower().startswith("status:"):
                status = stripped.split(":", 1)[1].strip()
            idx += 1
        idx += 1  # skip closing ---

    for line in lines[idx:]:
        stripped = line.strip()
        if stripped:
            title = stripped.lstrip("#").strip() if stripped.startswith("#") else stripped
            break

    title = (title[:100] + "...") if len(title) > 100 else (title or "Document")
    meta_parts = [f"status: {status}"] if status else []
    meta_parts.extend([f"{len(lines)} lines", f"{len(content)} chars", "omitted in --compact"])
    return f"{title} ({', '.join(meta_parts)})"


def _compact_issue_body(body: str, max_chars: int = 500) -> str:
    """Preserve issue metadata and acceptance criteria while trimming verbose prose."""
    if len(body) <= max_chars:
        return body

    lines = body.splitlines()
    kept: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("**Ceremony:**") or stripped.startswith("**Model:**"):
            kept.append(stripped)

    criteria_lines: list[str] = []
    in_criteria = False
    for line in lines:
        stripped = line.strip()
        lower = stripped.lower()
        if stripped.startswith("#") and ("criterios de aceptaci" in lower or "acceptance criteria" in lower):
            in_criteria = True
            criteria_lines.append(line)
            continue
        if in_criteria:
            if stripped.startswith("#"):
                break
            criteria_lines.append(line)

    if criteria_lines:
        sections = ["\n".join(kept), "\n".join(criteria_lines).strip()]
        return "\n\n".join(part for part in sections if part)

    prefix = body[:400].rstrip()
    return f"{prefix}\n... [truncated in --compact]"


@dataclass(slots=True)
class Finding:
    """Single actionable finding in a PR review."""

    severity: Severity
    file: str
    line: int | None
    explanation: str


@dataclass(slots=True)
class AcceptanceCriterionResult:
    """Evaluation status of a single acceptance criterion."""

    criterion: str
    met: bool
    evidence: str = ""


@dataclass(slots=True)
class ReviewResult:
    """Structured review output produced by the evaluator."""

    verdict: Verdict
    summary: str
    findings: list[Finding] = field(default_factory=list)
    acceptance_criteria: list[AcceptanceCriterionResult] = field(default_factory=list)
    tests_passed: bool = True
    checks_passed: bool = True
