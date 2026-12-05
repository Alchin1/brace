"""Command line: ``python -m brace_tracker {collect,analyze,report}``."""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from .collect import collect_once, run_forever
from .config import ASSETS, DEFAULT_DATA_DIR, DEFAULT_REPORT_DIR, DEFAULT_TOLERANCE_SECS
from .report import build_report, render_text, write_reports


def _assets(value: str) -> list[str]:
    assets = [a.strip().upper() for a in value.split(",") if a.strip()]
    unknown = [a for a in assets if a not in ASSETS]
    if unknown or not assets:
        raise argparse.ArgumentTypeError(f"assets must be a comma list of {', '.join(ASSETS)}")
    return assets


def _positive_int(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="brace_tracker", description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--assets", type=_assets, default=list(ASSETS))
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    collect = sub.add_parser("collect", help="poll the relayer /history feed into data/")
    collect.add_argument("--once", action="store_true", help="poll once and exit")
    collect.add_argument("--interval", type=_positive_int, default=60, help="seconds between polls")
    collect.add_argument(
        "--base-url", help="relayer URL (default: BRACE_RELAYER_URL or the demo relayer)"
    )

    for name, help_text in (
        ("analyze", "print a coverage summary"),
        ("report", "write JSON, CSV and text reports (and charts with --plots)"),
    ):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("--tolerance", type=_positive_int, default=DEFAULT_TOLERANCE_SECS)
        cmd.add_argument(
            "--include-unconfident",
            action="store_true",
            help="also score non-confident posts (their spot repeats the last confident price)",
        )
        if name == "report":
            cmd.add_argument("--out", type=Path, default=DEFAULT_REPORT_DIR)
            cmd.add_argument("--plots", action="store_true", help="also write PNG charts")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    if args.command == "collect":
        if args.once:
            status = collect_once(args.data_dir, args.assets, base_url=args.base_url)
            return 0 if all(s.startswith("ok") for s in status.values()) else 1
        try:
            run_forever(
                args.data_dir, args.assets, interval_secs=args.interval, base_url=args.base_url
            )
        except KeyboardInterrupt:
            return 0
        return 0

    report = build_report(
        args.data_dir,
        args.assets,
        tolerance_secs=args.tolerance,
        confident_only=not args.include_unconfident,
    )
    if args.command == "analyze":
        sys.stdout.write(render_text(report))
        return 0

    paths = write_reports(report, args.out)
    if args.plots:
        from .plots import plot_coverage, plot_z_histogram

        for written in (
            plot_coverage(report, args.out / "coverage.png"),
            plot_z_histogram(report, args.out / "z_histogram.png"),
        ):
            if written:
                paths[written.stem] = written
    sys.stdout.write(render_text(report))
    for kind, path in paths.items():
        sys.stdout.write(f"wrote {kind}: {path}\n")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
