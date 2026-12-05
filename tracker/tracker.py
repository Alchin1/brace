"""Collect Brace /history records every minute (kept for the original `python tracker.py` usage).

Equivalent to: python -m brace_tracker collect
"""

from brace_tracker.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["collect"]))
