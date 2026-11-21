"""Unit tests for pr_reviewer.collector."""

from __future__ import annotations

import base64
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pr_reviewer.collector import (
    CollectorError,
    collect_governance_docs,
    collect_pr_context,
    extract_issue_numbers,
    parse_github_repo_from_remote,
    resolve_repo,
)


def _proc(stdout: str = "", stderr: str = "", returncode: int = 0) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


class TestCollectorHelpers(unittest.TestCase):
    def test_parse_github_repo_from_remote(self) -> None:
        self.assertEqual(
            parse_github_repo_from_remote("https://github.com/JerbilX/PR-Reviewer-Agent.git"),
            "JerbilX/PR-Reviewer-Agent",
        )
        self.assertEqual(
            parse_github_repo_from_remote("git@github.com:JerbilX/PR-Reviewer-Agent.git"),
            "JerbilX/PR-Reviewer-Agent",
        )
        self.assertIsNone(parse_github_repo_from_remote("https://gitlab.com/foo/bar.git"))

    def test_extract_issue_numbers_deduplicated_and_ordered(self) -> None:
        nums = extract_issue_numbers(
            pr_body="Implements feature.\nCloses #12\nRefs #5\nFixes #12",
            pr_title="feat: something (#99)",
            head_ref="feat/issue-7-extra",
        )
        self.assertEqual(nums, [12, 5, 7])

    def test_resolve_repo_slug_and_invalid(self) -> None:
        slug, local_path = resolve_repo("JerbilX/PR-Reviewer-Agent")
        self.assertEqual(slug, "JerbilX/PR-Reviewer-Agent")
        self.assertIsNone(local_path)

        with self.assertRaises(CollectorError):
            resolve_repo("not-a-valid-repo")

    def test_resolve_repo_from_local_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("pr_reviewer.collector._run_cmd") as mock_run:
                mock_run.return_value = _proc(stdout="git@github.com:JerbilX/Demo.git\n")
                slug, local_path = resolve_repo(tmpdir)
                self.assertEqual(slug, "JerbilX/Demo")
                self.assertEqual(local_path, Path(tmpdir).resolve())

    def test_collect_governance_docs_local_filters_rejected_and_superseded_adrs(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "CONTRIBUTING.md").write_text("Follow rules", encoding="utf-8")
            rules_dir = root / ".agents" / "rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "style.md").write_text("Use snake_case", encoding="utf-8")

            adr_dir = root / "docs" / "adr"
            adr_dir.mkdir(parents=True)
            (adr_dir / "0001-accepted.md").write_text("---\nstatus: accepted\n---\n# ADR 1", encoding="utf-8")
            (adr_dir / "0002-rejected.md").write_text("---\nstatus: rejected\n---\n# ADR 2", encoding="utf-8")
            (adr_dir / "0003-superseded.md").write_text(
                "---\nstatus: superseded by ADR-0004\n---\n# ADR 3",
                encoding="utf-8",
            )

            docs = collect_governance_docs("JerbilX/Demo", root, "dev")
            self.assertIn("CONTRIBUTING.md", docs)
            self.assertIn(".agents/rules/style.md", docs)
            self.assertIn("docs/adr/0001-accepted.md", docs)
            self.assertNotIn("docs/adr/0002-rejected.md", docs)
            self.assertNotIn("docs/adr/0003-superseded.md", docs)

    def test_collect_pr_context_end_to_end_mocked(self) -> None:
        pr_payload = {
            "number": 42,
            "title": "feat: add reviewer",
            "body": "Closes #10",
            "author": {"login": "JerbilX"},
            "baseRefName": "dev",
            "headRefName": "feat/issue-10-reviewer",
            "url": "https://github.com/JerbilX/Demo/pull/42",
            "files": [{"path": "src/app.py"}],
        }
        issue_payload = {
            "number": 10,
            "title": "Add reviewer",
            "body": "### Criterios de Aceptación\n- [ ] Funciona",
            "state": "OPEN",
            "url": "https://github.com/JerbilX/Demo/issues/10",
        }
        checks_payload = [{"name": "pytest", "state": "SUCCESS", "bucket": "pass", "link": ""}]
        contrib_b64 = base64.b64encode(b"Contrib guide").decode("ascii")

        def fake_run(cmd: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
            if cmd[:3] == ["gh", "pr", "view"]:
                return _proc(stdout=json.dumps(pr_payload))
            if cmd[:3] == ["gh", "pr", "diff"]:
                return _proc(stdout="diff --git a/src/app.py b/src/app.py\n+print('hi')\n")
            if cmd[:3] == ["gh", "issue", "view"]:
                return _proc(stdout=json.dumps(issue_payload))
            if cmd[:3] == ["gh", "pr", "checks"]:
                return _proc(stdout=json.dumps(checks_payload))
            if cmd[:3] == ["gh", "api", "repos/JerbilX/Demo/contents/CONTRIBUTING.md?ref=dev"]:
                return _proc(stdout=json.dumps({"type": "file", "content": contrib_b64}))
            if cmd[:2] == ["gh", "api"] and "contents/" in cmd[2]:
                return _proc(returncode=1, stderr="404 Not Found")
            if cmd == ["gh", "api", "user", "--jq", ".login"]:
                return _proc(stdout="JerbilX\n")
            raise AssertionError(f"Unexpected command: {cmd}")

        with patch("pr_reviewer.collector._run_cmd", side_effect=fake_run):
            bundle = collect_pr_context("JerbilX/Demo", 42)

        self.assertEqual(bundle.repo, "JerbilX/Demo")
        self.assertEqual(bundle.pr_number, 42)
        self.assertEqual(bundle.changed_files, ["src/app.py"])
        self.assertEqual(len(bundle.issues), 1)
        self.assertEqual(bundle.issues[0].number, 10)
        self.assertEqual(len(bundle.checks), 1)
        self.assertFalse(bundle.checks[0].is_failing)
        self.assertEqual(bundle.governance_docs, {"CONTRIBUTING.md": "Contrib guide"})
        self.assertEqual(bundle.viewer_login, "JerbilX")


if __name__ == "__main__":
    unittest.main()
