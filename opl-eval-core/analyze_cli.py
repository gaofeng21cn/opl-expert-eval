"""CLI tool `opl-eval-analyze` for offline research statistics, Krippendorff's alpha, and QC reporting."""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

from opl_eval_core.analytics import compute_project_analytics, format_analytics_markdown
from opl_eval_core.models import parse_and_validate_cases, parse_and_validate_rubric


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="opl-eval-analyze",
        description="Compute per-dimension/per-arm summaries, Krippendorff's alpha, and QC signals from L2 JSONL exports.",
    )
    parser.add_argument("--rubric", required=True, help="Path to rubric.yaml")
    parser.add_argument("--export", required=True, help="Path to opl_eval_export.v1 JSONL file")
    parser.add_argument("--cases", help="Optional path to cases.jsonl to preserve arm ordering")
    parser.add_argument("--format", choices=("md", "json"), default="md", help="Output format (default: md)")
    parser.add_argument("--min-duration-ms", type=int, default=None, help="Override fast-submission QC threshold (ms)")
    args = parser.parse_args(argv)

    rubric = parse_and_validate_rubric(pathlib.Path(args.rubric).read_text(encoding="utf-8"))
    cases = parse_and_validate_cases(pathlib.Path(args.cases).read_text(encoding="utf-8")) if args.cases else None
    raw_lines = [ln.strip() for ln in pathlib.Path(args.export).read_text(encoding="utf-8").splitlines() if ln.strip()]
    records = [json.loads(ln) for ln in raw_lines]

    summary = compute_project_analytics(
        rubric,
        cases,
        records,
        min_duration_ms=args.min_duration_ms,
    )
    if args.format == "json":
        sys.stdout.write(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    else:
        sys.stdout.write(format_analytics_markdown(summary) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
