"""Unit tests for pr_reviewer.cli."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from pr_reviewer.cli import main
from pr_reviewer.models import ContextBundle, IssueContext


class TestCli(unittest.TestCase):
    def test_cli_gather_outputs_json(self) -> None:
        fake_bundle = ContextBundle(
            repo="JerbilX/Demo",
            pr_number=7,
            pr_title="feat: test",
            pr_body="Closes #1",
            pr_url="https://github.com/JerbilX/Demo/pull/7",
            pr_author="JerbilX",
            base_ref="dev",
            head_ref="feat/issue-1-test",
            diff="diff --git a/x b/x",
        )
        buf = io.StringIO()
        with patch("pr_reviewer.cli.collect_pr_context", return_value=fake_bundle):
            with redirect_stdout(buf):
                rc = main(["gather", "JerbilX/Demo", "7"])
        self.assertEqual(rc, 0)
        parsed = json.loads(buf.getvalue())
        self.assertEqual(parsed["pr_number"], 7)

    def test_cli_gather_compact_summarizes_governance_and_issue_prose(self) -> None:
        long_body = (
            "**Ceremony:** N1\n"
            "**Model:** fast (Gemini 4 Hydrogen Medium)\n\n"
            "## Contexto\n" + ("Texto narrativo largo. " * 40) + "\n\n"
            "## Criterios de Aceptación\n"
            "- [ ] Flag --compact implementado.\n"
            "- [ ] Tests pasando.\n"
        )
        fake_bundle = ContextBundle(
            repo="JerbilX/Demo",
            pr_number=11,
            pr_title="refactor: compact",
            pr_body="Closes #11",
            pr_url="https://github.com/JerbilX/Demo/pull/11",
            pr_author="JerbilX",
            base_ref="dev",
            head_ref="feat/issue-11-compact",
            diff="diff --git a/x b/x",
            issues=[
                IssueContext(
                    number=11,
                    title="Compact mode",
                    body=long_body,
                    state="OPEN",
                    url="https://github.com/JerbilX/Demo/issues/11",
                )
            ],
            governance_docs={
                "docs/adr/0001-arch.md": "---\nstatus: accepted\n---\n# ADR 1: Arquitectura\n" + ("Detalle.\n" * 20),
                "CONTRIBUTING.md": "# Contributing\nReglas.\n",
            },
        )
        buf = io.StringIO()
        with patch("pr_reviewer.cli.collect_pr_context", return_value=fake_bundle):
            with redirect_stdout(buf):
                rc = main(["gather", "JerbilX/Demo", "11", "--compact"])
        self.assertEqual(rc, 0)
        raw_out = buf.getvalue().strip()
        self.assertIn("\n", raw_out)
        parsed = json.loads(raw_out)
        adr_summary = parsed["governance_docs"]["docs/adr/0001-arch.md"]
        self.assertIn("ADR 1: Arquitectura", adr_summary)
        self.assertIn("status: accepted", adr_summary)
        self.assertIn("omitted in --compact", adr_summary)
        issue_body = parsed["issues"][0]["body"]
        self.assertIn("**Ceremony:** N1", issue_body)
        self.assertIn("Flag --compact implementado.", issue_body)
        self.assertNotIn("Texto narrativo largo.", issue_body)
        self.assertEqual(parsed["diff"], "diff --git a/x b/x")

    def test_cli_gather_compact_with_local_path_summarizes_diff(self) -> None:
        raw_diff = (
            "diff --git a/src/app.py b/src/app.py\n"
            "index 111..222 100644\n"
            "--- a/src/app.py\n"
            "+++ b/src/app.py\n"
            "@@ -1,3 +1,4 @@\n"
            " def ok():\n"
            "-    return False\n"
            "+    return True\n"
            "+    # done\n"
            "diff --git a/assets/logo.png b/assets/logo.png\n"
            "Binary files a/assets/logo.png and b/assets/logo.png differ\n"
        )
        fake_bundle = ContextBundle(
            repo="JerbilX/Demo",
            pr_number=20,
            pr_title="perf: compact diff",
            pr_body="Closes #20",
            pr_url="https://github.com/JerbilX/Demo/pull/20",
            pr_author="JerbilX",
            base_ref="dev",
            head_ref="perf/issue-20-compact",
            diff=raw_diff,
            changed_files=["src/app.py", "assets/logo.png"],
            local_path="/tmp/demo-repo",
        )
        buf = io.StringIO()
        with patch("pr_reviewer.cli.collect_pr_context", return_value=fake_bundle):
            with redirect_stdout(buf):
                rc = main(["gather", "/tmp/demo-repo", "20", "--compact"])
        self.assertEqual(rc, 0)
        raw_out = buf.getvalue().strip()
        self.assertIn("\n", raw_out)
        parsed = json.loads(raw_out)
        diff_summary = parsed["diff"]
        self.assertIn("/tmp/demo-repo", diff_summary)
        self.assertIn("src/app.py (+2/-1)", diff_summary)
        self.assertIn("assets/logo.png (binary)", diff_summary)
        self.assertNotIn("def ok():", diff_summary)

    def test_cli_publish_dry_run_enforces_guardrail(self) -> None:
        review_payload = {
            "verdict": "APPROVE",
            "summary": "Review summary",
            "tests_passed": False,
            "checks_passed": True,
            "findings": [],
            "acceptance_criteria": [],
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = Path(tmpdir) / "review.json"
            json_path.write_text(json.dumps(review_payload), encoding="utf-8")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["publish", "JerbilX/Demo", "7", "--review-json", str(json_path), "--dry-run"])
        self.assertEqual(rc, 0)
        self.assertIn("## PR Review: `REQUEST_CHANGES`", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
