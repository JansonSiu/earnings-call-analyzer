"""Command-line interface for scoring calls and checking saved reports."""

import argparse
import json
import os
from pathlib import Path
import sys

from .api import score
from .report import review


def read_transcript(path):
    text = path.read_text(encoding="utf-8-sig")
    if not text.strip():
        raise ValueError(f"Transcript is empty: {path}")
    return text


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("score", help="Score one call using the OpenAI API")
    check = commands.add_parser("check", help="Check a saved report against its transcripts offline")
    for command in (generate, check):
        command.add_argument("--call-id", required=True)
        command.add_argument("--current", type=Path, required=True, help="Current UTF-8 transcript")
        command.add_argument("--prior", type=Path, help="Optional prior-quarter UTF-8 transcript")
    generate.add_argument("--model", default=os.environ.get("OPENAI_MODEL", "gpt-4.1"))
    check.add_argument("--report", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if not args.call_id.strip():
            raise ValueError("A nonempty call ID is required.")
        current = read_transcript(args.current)
        prior = read_transcript(args.prior) if args.prior is not None else None
        if args.command == "score":
            report = score(args.call_id, current, prior, args.model)
        else:
            report = json.loads(args.report.read_text(encoding="utf-8-sig"))
            review(report, args.call_id, current, prior)
        print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))
    except (ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
