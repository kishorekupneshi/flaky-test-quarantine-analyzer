import argparse
import sys
from pathlib import Path
from typing import List, Optional

from flaky_analyzer.analyzer import evaluate_flakiness, render_quarantine_markdown


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flaky-quarantine",
        description="Analyze JUnit XML test history across runs and generate a quarantine report.",
    )
    parser.add_argument(
        "xml_files",
        nargs="+",
        type=Path,
        help="JUnit XML files ordered chronologically (oldest run first)",
    )
    parser.add_argument(
        "--min-runs",
        type=int,
        default=3,
        help="Minimum number of runs before flagging a test for quarantine (default: 3)",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.25,
        help="Minimum flip rate threshold for quarantine (default: 0.25)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional Markdown output path; prints to stdout when omitted",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        reports = evaluate_flakiness(
            xml_files=args.xml_files,
            min_runs=args.min_runs,
            flake_threshold=args.threshold,
        )
        markdown = render_quarantine_markdown(reports)
        if args.out:
            args.out.write_text(markdown, encoding="utf-8")
            print(f"Wrote quarantine report to {args.out}.")
        else:
            print(markdown, end="")
        return 0
    except (FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
