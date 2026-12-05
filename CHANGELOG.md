# Changelog

All notable changes to this fork. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). The original hackathon history
(November 2026) is in the git log and [docs/archive/hackathon](docs/archive/hackathon).

## [Unreleased] - 2026-12

Portfolio-fork maintenance by Alchin Daryabarijavad. No change to the deployed program,
relayer or website.

### Added

- Accuracy tracker merged into `main` from the `brace-tracker` branch, then reworked into the
  `brace_tracker` package: incremental `/history` collection with paging, retries and atomic
  writes; confident-only scoring; nearest-observation matching within a tolerance; 1-hour and
  24-hour horizons; Wilson intervals, exact binomial tests and z-score calibration; a
  non-overlapping subsample for inference; JSON, CSV, text and chart reports; a
  `python -m brace_tracker` CLI (the original scripts still work).
- 62 tracker tests, 9 new program unit tests (24 total), 24 relayer data-contract tests, 4
  QuickNode Streams filter tests and 9 `/api/ladder` tests.
- CI for the program (fmt, Clippy, unit tests, SBF build and LiteSVM suite), relayer (including
  a no-upload Wrangler bundle), app and tracker; CodeQL; npm and RustSec dependency audits;
  dependency review; Dependabot.
- Documentation: architecture (Mermaid), API reference, development and testing guides,
  tracker methodology, `SECURITY.md`, `CONTRIBUTING.md`, environment examples,
  `.editorconfig`, `.git-blame-ignore-revs`.

### Changed

- README restructured as a project overview with a contributions section.
- `rustfmt.toml` added and applied (formatting only).
- Hackathon coordination notes moved unmodified to `docs/archive/hackathon/`; `docs/spec.md`
  no longer names individuals.
- Worker README deploy steps, `Anchor.toml` wallet path and app `typecheck` script updated.

### Fixed

- Clippy `manual_range_contains` in `exp_small_e9` (same behaviour).
- CodeQL alerts #2–#5: relayer tests match RPC endpoints by parsed origin instead of a string
  prefix; the Streams filter's `main` is exported for tests; the invariants fuzz test no longer
  prints raw account data in failure messages.
- Tracker: non-confident posts (which repeat an old spot price) no longer bias hit rates;
  same-second posts are no longer merged by timestamp.
- `.env.example` files were ignored by the root `.env*` rule.
- `security.json` contained the unedited Anchor template (placeholder contacts and fictional
  auditors).

### Security

- App lockfile: cross-spawn 7.0.6 → 7.1.2 (critical, Windows-only command injection) and
  terser 5.51.2 → 5.51.4 (moderate).
- Worker dev tooling: Wrangler 4.163.0 → 4.171.0, fixing `ws` GHSA-37g9-w4hg-h9qr (high).
- `Cargo.lock`: `ctutils` 0.4.2 → 0.4.8 (RUSTSEC-2026-0385); yanked `pin-project-lite` 0.2.17
  → 0.2.19.
- Every GitHub Action pinned to a full commit SHA (CodeQL `actions/unpinned-tag`, alerts
  #6–#8); checkouts no longer persist credentials.
- The dependency audit now fails on any advisory not in the reviewed exception lists
  (`.github/npm-audit-allowlist.txt`, `.cargo/audit.toml`).
- Remaining advisories and hardening recommendations documented in `SECURITY.md`.
- Private vulnerability reporting and the dependency graph (Dependabot alerts) enabled for the
  repository.

### Removed

- `CLAUDE.md`, the coding-agent rules file used during the hackathon.
