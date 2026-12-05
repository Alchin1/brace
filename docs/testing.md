# Testing guide

Every component has an offline test suite. CI runs all of them on every push
([`.github/workflows/ci.yml`](../.github/workflows/ci.yml)); none of them need network access to
Solana, Cloudflare or QuickNode.

## Summary

Counts are from CI in December 2026 (Worker suite on commit `ae0f176`, the others on `da064bb`, unchanged since). Re-run the commands below for
current numbers.

| Suite | Command | Tests | What it covers |
|---|---|---:|---|
| Program unit tests | `cargo test -p brace --lib` | 24 | Probit table, ln/exp series, isqrt, ladder fit on captured Gemini SOL/BTC/ZEC ladders, sigma and horizon scaling, LTV and liquidation rounding, stale decay, params validation, symbol validation, 5,000-case property checks |
| Program oracle | `cargo test -p brace --test oracle` | 12 | `initialize` and `set_params` validation and access, relayer-only `post_quotes`, thin ladders, spot far from median, expiry window, 17 quotes, invalid symbols, staleness decay |
| Program pool | `cargo test -p brace --test pool` | 9 | Borrow under and over the limit, stale step-down, withdraw limits, repay, liquidation on a price drop, owner checks, admin-only pool init |
| Program adversarial | `cargo test -p brace --test adversarial` | 12 | Review-pass findings: pre-funded mint PDA, non-confident posts cannot move spot, zero spot, stale prices block borrow/withdraw/liquidate, degenerate and low-sigma ladders, dust at the threshold, compute units for 16 quotes, zero-debt exit without a feed |
| Program fuzz | `cargo test -p brace --test invariants` | 1 | 3,000 random actions checking pool invariants (about a minute) |
| Relayer encoding | `cargo test -p brace --test worker_ix` | 3 | Worker-encoded bytes equal Anchor's instruction data and are accepted by the program; program id matches |
| Relayer Worker | `cd worker && npx vitest run` | 123 | Ladder selection, encoding, packing, RPC fallback, lazy confirmation, Streams ingestion and auth, the QuickNode Streams filter, D1 SQL, degraded-store behaviour, `/history` contract |
| Web app | `cd app && npx vitest run` | 94 | Account decoding against the IDL, limit and chart math, position maths, error wording, history parsing, `/api/ladder` |
| Accuracy tracker | `cd tracker && pytest -q` | 62 | Record validation, collection and paging, band scoring, statistics, reports |

Type checks: `npx tsc --noEmit` in `worker/` and `app/`. The Worker is also bundled with
`npx wrangler deploy --dry-run --outdir <dir>`, which builds without uploading. Lint: `cargo fmt --check`,
`cargo clippy -p brace --lib -- -D warnings`, `ruff check` and `ruff format --check` in
`tracker/`.

## Running everything

```bash
scripts/verify.sh          # program build + all suites + app build, then live relayer checks
```

`verify.sh` ends with live checks against the original hackathon deployment
(`scripts/verify.sh --live` runs only those). That deployment is not operated by this fork, so
the live step can fail even when all code checks pass. Override the targets with `APP=` and
`RELAYER=` to check your own deployment.

Or step by step:

```bash
cargo build-sbf --manifest-path programs/brace/Cargo.toml && cargo test -p brace
(cd worker && npm ci && npx tsc --noEmit && npx vitest run)
(cd app && npm ci && npx tsc --noEmit && npx vitest run && npm run build)
(cd tracker && pip install -e ".[dev]" && pytest -q && ruff check . && ruff format --check .)
```

## Notes

- **Integration tests need the SBF build.** `programs/brace/tests/*.rs` embed
  `target/deploy/brace.so`, so run `cargo build-sbf` first. `cargo test -p brace --lib` works
  without it.
- **Fixtures are real captures.** Gemini ladders in `worker/test/fixtures/` and the Rust math
  tests were captured from the public Gemini API on 2026-11-17; `events-2026-11-17.json` is a
  captured Streams payload.
- **Tracker data is synthetic.** Every price series in `tracker/tests/` is generated in the test
  code. Tests check the method, not Brace's real accuracy.
- **`next build` downloads fonts.** `next/font/google` fetches Geist at build time; CI retries
  the build once because that download occasionally fails transiently.

## Continuous integration and security checks

| Workflow | Trigger | Checks |
|---|---|---|
| CI | Every push and pull request | Everything in the table above |
| CodeQL | Push/PR to `main`, weekly | Static analysis of TypeScript, Python, Rust and workflows |
| Dependency audit | Lockfile changes, PRs, weekly | `npm audit` (app, worker, scripts) and `cargo audit`; fails on any advisory not reviewed in `.github/npm-audit-allowlist.txt` or `.cargo/audit.toml` |
| Dependency review | Pull requests | Blocks newly added dependencies with high-severity advisories |

No workflow deploys anything or uses repository secrets. All actions are pinned to commit SHAs.
