"""Run the archived interrupted-turn review against a corrected source tree."""

import argparse
import importlib.util
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-script", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--views", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(root / ".venv-browser/browsers")
    definition = importlib.util.spec_from_file_location("archived_animation_review", args.review_script)
    review = importlib.util.module_from_spec(definition)
    definition.loader.exec_module(review)
    review.SNAPSHOT = args.snapshot
    review.COMMIT = args.commit
    review.VIEWS = args.views
    sys.argv = [str(args.review_script), "--out", str(args.out)]
    return review.main()


if __name__ == "__main__":
    raise SystemExit(main())
