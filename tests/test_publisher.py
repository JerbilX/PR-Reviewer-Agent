"""Unit tests for pr_reviewer.publisher."""

from __future__ import annotations

import subprocess
import unittest
from unittest.mock import patch

from pr_reviewer.models import (
    AcceptanceCriterionResult,
    Finding,
    ReviewResult,
    Severity,
    Verdict,
)
from pr_reviewer.publisher import (
    PublisherError,
    enforce_verdict_guardrail,
    format_review_markdown,
    parse_review_json,
    publish_review,
)


class TestPublisher(unittest.TestCase):
    def test_guardrail_forces_request_changes_on_blocker(self) -> None:
        result = ReviewResult(
            verdict=Verdict.APPROVE,
            summary="Looks mostly good",
            findings=[Finding(Severity.BLOCKER, "src/app.py", 12, "Null pointer bug")],
        )
        safe = enforce_verdict_guardrail(result)
        self.assertEqual(safe.verdict, Verdict.REQUEST_CHANGES)

    def test_guardrail_forces_request_changes_on_unmet_criterion_or_failed_tests(self) -> None:
        unmet = ReviewResult(
            verdict=Verdict.APPROVE,
            summary="Summary",
            acceptance_criteria=[AcceptanceCriterionResult("Criterion 1", met=False)],
        )
        self.assertEqual(enforce_verdict_guardrail(unmet).verdict, Verdict.REQUEST_CHANGES)

        failed_tests = ReviewResult(verdict=Verdict.APPROVE, summary="Summary", tests_passed=False)
        self.assertEqual(enforce_verdict_guardrail(failed_tests).verdict, Verdict.REQUEST_CHANGES)

        failed_checks = ReviewResult(verdict=Verdict.APPROVE, summary="Summary", checks_passed=False)
        self.assertEqual(enforce_verdict_guardrail(failed_checks).verdict, Verdict.REQUEST_CHANGES)

    def test_guardrail_allows_approve_when_clean(self) -> None:
        clean = ReviewResult(
            verdict=Verdict.APPROVE,
            summary="Clean PR",
            findings=[Finding(Severity.SUGGESTION, "README.md", None, "Minor typo")],
            acceptance_criteria=[AcceptanceCriterionResult("Criterion 1", met=True, evidence="Covered")],
            tests_passed=True,
            checks_passed=True,
        )
        self.assertEqual(enforce_verdict_guardrail(clean).verdict, Verdict.APPROVE)

    def test_parse_review_json_and_format_markdown(self) -> None:
        raw = """{
          "verdict": "APPROVE",
          "summary": "All criteria met.",
          "tests_passed": true,
          "checks_passed": true,
          "acceptance_criteria": [{"criterion": "C1", "met": true, "evidence": "test_ok"}],
          "findings": [{"severity": "WARNING", "file": "a.py", "line": 4, "explanation": "Unused var"}]
        }"""
        parsed = parse_review_json(raw)
        md = format_review_markdown(parsed)
        self.assertIn("## PR Review: `APPROVE`", md)
        self.assertIn("- [x] C1 — test_ok", md)
        self.assertIn("**`a.py:4`**: Unused var", md)

    def test_parse_review_json_invalid_raises(self) -> None:
        with self.assertRaises(PublisherError):
            parse_review_json("{bad json")
        with self.assertRaises(PublisherError):
            parse_review_json('{"verdict": "MAYBE", "summary": "x"}')

    def test_publish_review_uses_comment_fallback_for_self_author(self) -> None:
        result = ReviewResult(verdict=Verdict.APPROVE, summary="Clean")
        with patch("pr_reviewer.publisher.subprocess.run") as mock_run:
            mock_run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
            publish_review(
                repo="JerbilX/Demo",
                pr_number=5,
                result=result,
                pr_author="JerbilX",
                viewer_login="jerbilx",
            )
            called_cmd = mock_run.call_args.args[0]
            self.assertIn("--comment", called_cmd)
            self.assertNotIn("--approve", called_cmd)

    def test_publish_review_uses_approve_for_other_author(self) -> None:
        result = ReviewResult(verdict=Verdict.APPROVE, summary="Clean")
        with patch("pr_reviewer.publisher.subprocess.run") as mock_run:
            mock_run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
            publish_review(
                repo="JerbilX/Demo",
                pr_number=5,
                result=result,
                pr_author="OtherDev",
                viewer_login="JerbilX",
            )
            called_cmd = mock_run.call_args.args[0]
            self.assertIn("--approve", called_cmd)


if __name__ == "__main__":
    unittest.main()
