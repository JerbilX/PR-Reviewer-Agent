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

    def to_dict(self) -> dict[str, Any]:
        """Serialize bundle to a JSON-compatible dictionary."""
        return asdict(self)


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
