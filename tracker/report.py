"""Write the validation report to reports/ (kept for the original `python report.py` usage).

Equivalent to: python -m brace_tracker report
"""

from brace_tracker.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["report"]))
