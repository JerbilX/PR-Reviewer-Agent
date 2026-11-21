# Ref: docs/adr/0001-arquitectura-skill-mas-cli-determinista.md
"""Verdict guardrail, Markdown formatter, and GitHub PR review publisher."""

from __future__ import annotations

import json
import subprocess
from dataclasses import replace
from typing import Any

from pr_reviewer.models import (
    AcceptanceCriterionResult,
    Finding,
    ReviewResult,
    Severity,
    Verdict,
)


class PublisherError(RuntimeError):
    """Raised when review JSON is invalid or `gh pr review` fails."""


def parse_review_json(raw: str) -> ReviewResult:
    """Parse a JSON string into a validated `ReviewResult`."""
    try:
        data: dict[str, Any] = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise PublisherError(f"Invalid review JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise PublisherError("Review JSON root must be an object.")

    try:
        verdict = Verdict(str(data["verdict"]).upper())
    except (KeyError, ValueError) as exc:
        raise PublisherError("Review JSON must include valid 'verdict' (APPROVE | REQUEST_CHANGES).") from exc

    summary = str(data.get("summary", "")).strip()
    if not summary:
        raise PublisherError("Review JSON must include non-empty 'summary'.")

    findings: list[Finding] = []
    for item in data.get("findings", []):
        try:
            severity = Severity(str(item["severity"]).upper())
            file_path = str(item["file"])
            line = int(item["line"]) if item.get("line") is not None else None
            explanation = str(item["explanation"]).strip()
        except (KeyError, TypeError, ValueError) as exc:
            raise PublisherError(f"Invalid finding entry: {item}") from exc
        findings.append(Finding(severity=severity, file=file_path, line=line, explanation=explanation))

    criteria: list[AcceptanceCriterionResult] = []
    for item in data.get("acceptance_criteria", []):
        if not isinstance(item, dict) or "criterion" not in item or "met" not in item:
            raise PublisherError(f"Invalid acceptance_criteria entry: {item}")
        criteria.append(
            AcceptanceCriterionResult(
                criterion=str(item["criterion"]),
                met=bool(item["met"]),
                evidence=str(item.get("evidence", "")),
            )
        )

    return ReviewResult(
        verdict=verdict,
        summary=summary,
        findings=findings,
        acceptance_criteria=criteria,
        tests_passed=bool(data.get("tests_passed", True)),
        checks_passed=bool(data.get("checks_passed", True)),
    )


def enforce_verdict_guardrail(result: ReviewResult) -> ReviewResult:
    """Force REQUEST_CHANGES if any blocker, failed test/check, or unmet criterion exists."""
    has_blocker = any(f.severity == Severity.BLOCKER for f in result.findings)
    has_unmet_criterion = any(not c.met for c in result.acceptance_criteria)
    if has_blocker or has_unmet_criterion or not result.tests_passed or not result.checks_passed:
        return replace(result, verdict=Verdict.REQUEST_CHANGES)
    return result


def format_review_markdown(result: ReviewResult) -> str:
    """Format a `ReviewResult` into a structured GitHub PR review comment."""
    lines: list[str] = [f"## PR Review: `{result.verdict.value}`", "", result.summary, ""]

    if result.acceptance_criteria:
        lines.append("### Criterios de Aceptación")
        for item in result.acceptance_criteria:
            mark = "x" if item.met else " "
            suffix = f" — {item.evidence}" if item.evidence else ""
            lines.append(f"- [{mark}] {item.criterion}{suffix}")
        lines.append("")

    lines.append("### Verificación Técnica")
    lines.append(f"- Tests locales: {'PASS' if result.tests_passed else 'FAIL'}")
    lines.append(f"- Checks CI: {'PASS' if result.checks_passed else 'FAIL'}")
    lines.append("")

    if result.findings:
        lines.append("### Hallazgos")
        for severity in (Severity.BLOCKER, Severity.WARNING, Severity.SUGGESTION):
            matching = [f for f in result.findings if f.severity == severity]
            if not matching:
                continue
            lines.append(f"#### {severity.value}")
            for finding in matching:
                loc = f"{finding.file}:{finding.line}" if finding.line is not None else finding.file
                lines.append(f"- **`{loc}`**: {finding.explanation}")
            lines.append("")
    else:
        lines.append("### Hallazgos")
        lines.append("Sin hallazgos bloqueantes ni advertencias.")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _select_review_flag(verdict: Verdict, pr_author: str, viewer_login: str | None) -> str:
    """Select `gh pr review` flag, falling back to `--comment` on self-authored PRs."""
    if viewer_login and pr_author and viewer_login.lower() == pr_author.lower():
        return "--comment"
    return "--approve" if verdict == Verdict.APPROVE else "--request-changes"


def publish_review(
    repo: str,
    pr_number: int,
    result: ReviewResult,
    pr_author: str = "",
    viewer_login: str | None = None,
    dry_run: bool = False,
) -> tuple[ReviewResult, str]:
    """Enforce verdict guardrail, format Markdown, and optionally publish via `gh pr review`."""
    safe_result = enforce_verdict_guardrail(result)
    markdown = format_review_markdown(safe_result)

    if dry_run:
        return safe_result, markdown

    flag = _select_review_flag(safe_result.verdict, pr_author, viewer_login)
    cmd = ["gh", "pr", "review", str(pr_number), "--repo", repo, flag, "--body-file", "-"]
    proc = subprocess.run(cmd, input=markdown, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        stderr = proc.stderr.strip() or proc.stdout.strip()
        raise PublisherError(f"Failed to publish review ({' '.join(cmd)}): {stderr}")

    return safe_result, markdown
