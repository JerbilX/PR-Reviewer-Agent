# Ref: docs/adr/0001-arquitectura-skill-mas-cli-determinista.md
"""CLI entrypoint for PR-Reviewer-Agent."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pr_reviewer.collector import CollectorError, collect_pr_context, resolve_repo
from pr_reviewer.publisher import PublisherError, parse_review_json, publish_review


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pr-review",
        description="Deterministic PR context collector and review publisher for GitHub PRs.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    gather_p = subparsers.add_parser("gather", help="Collect PR context bundle as JSON.")
    gather_p.add_argument("repo_or_path", help="GitHub owner/repo slug or local repository path.")
    gather_p.add_argument("pr_number", type=int, help="Pull Request number.")
    gather_p.add_argument("--out", help="Optional output file path (defaults to stdout).")
    gather_p.add_argument(
        "--compact",
        action="store_true",
        help="Summarize governance_docs and trim verbose issue prose to reduce token payload.",
    )

    pub_p = subparsers.add_parser("publish", help="Validate verdict guardrail and publish PR review.")
    pub_p.add_argument("repo_or_path", help="GitHub owner/repo slug or local repository path.")
    pub_p.add_argument("pr_number", type=int, help="Pull Request number.")
    pub_p.add_argument(
        "--review-json",
        required=True,
        help="Path to review JSON file, or '-' to read from stdin.",
    )
    pub_p.add_argument("--pr-author", default="", help="Optional PR author login for self-review check.")
    pub_p.add_argument("--viewer-login", default=None, help="Optional gh viewer login.")
    pub_p.add_argument("--dry-run", action="store_true", help="Print formatted review without publishing.")

    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI main function."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "gather":
            bundle = collect_pr_context(args.repo_or_path, args.pr_number)
            payload = json.dumps(
                bundle.to_dict(compact=args.compact),
                indent=None if args.compact else 2,
                ensure_ascii=False,
            )
            if args.out:
                Path(args.out).write_text(payload + "\n", encoding="utf-8")
            else:
                print(payload)
            return 0

        if args.command == "publish":
            repo, _ = resolve_repo(args.repo_or_path)
            if args.review_json == "-":
                raw_json = sys.stdin.read()
            else:
                raw_json = Path(args.review_json).read_text(encoding="utf-8")
            review = parse_review_json(raw_json)
            safe_result, markdown = publish_review(
                repo=repo,
                pr_number=args.pr_number,
                result=review,
                pr_author=args.pr_author,
                viewer_login=args.viewer_login,
                dry_run=args.dry_run,
            )
            print(markdown)
            if not args.dry_run:
                print(f"Published review ({safe_result.verdict.value}) to {repo}#{args.pr_number}", file=sys.stderr)
            return 0

    except (CollectorError, PublisherError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
