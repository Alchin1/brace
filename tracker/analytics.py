"""Print the forecast validation summary (kept for the original `python analytics.py` usage).

Equivalent to: python -m brace_tracker analyze
"""

from brace_tracker.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["analyze"]))
