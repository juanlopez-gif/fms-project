"""Rerun the archived Chromium clock review without overwriting its evidence."""

import argparse
import importlib.util
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-script", type=Path, required=True)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--views", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    definition = importlib.util.spec_from_file_location("archived_clock_review", args.review_script)
    review = importlib.util.module_from_spec(definition)
    definition.loader.exec_module(review)
    review.ARCHIVE = args.views
    review.REVIEW = args.out.parent
    sys.argv = [str(args.review_script), "--snapshot", args.snapshot, "--run-id", args.out.name]
    return review.main()


if __name__ == "__main__":
    raise SystemExit(main())
