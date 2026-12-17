"""Compatibility command for the policy retrieval diagnostic."""

import sys

from scripts.evaluation.evaluate_quality import main as evaluate_quality
from scripts.evaluation.evaluate_quality import measure_retrieval as measure


def main():
    return evaluate_quality(["retrieval", *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
