# Development guide

How to build and run each part of Brace locally. Testing is covered separately in
[testing.md](testing.md).

> Everything here targets **Solana devnet and test funds only**. Never use a mainnet wallet,
> and never commit keys, seeds, tokens or `.env` files.

## Prerequisites

| Tool | Version | Needed for |
|---|---|---|
| Rust | 1.89.0 (pinned in `rust-toolchain.toml`, installed automatically by rustup) | Program |
| Solana (Agave) CLI | Current stable, provides `cargo build-sbf` | Building the program for SBF and its integration tests |
| Anchor CLI | 1.2.2 (optional) | IDL generation and `anchor deploy` |
| Node.js | 20 or newer (CI uses 22) | App, Worker, setup scripts |
| Python | 3.10 or newer | Accuracy tracker |

```bash
# Solana / Agave CLI (Linux, macOS, WSL)
sh -c "$(curl -sSfL https://release.anza.xyz/stable/install)"
```

## Repository layout

```
programs/brace/      Anchor program (Rust): math.rs, state.rs, instructions/, tests/
worker/              Cloudflare Worker relayer + Streams sink + history API (TypeScript)
app/                 Next.js risk board, borrow flow and history page (TypeScript, React)
tracker/             Accuracy tracker (Python package brace_tracker)
scripts/             verify.sh, devnet-setup.mjs, relayer bundle helper, brand assets
docs/                Architecture, API, guides; docs/archive/ holds hackathon notes
.github/workflows/   CI, CodeQL, dependency audit, dependency review
```

## Program (Rust)

```bash
cargo build-sbf --manifest-path programs/brace/Cargo.toml   # -> target/deploy/brace.so
cargo test -p brace                                         # all suites (needs the .so)
cargo test -p brace --lib                                   # unit tests only, no SBF build needed
cargo fmt --all && cargo clippy -p brace --lib -- -D warnings
```

Use `cargo build-sbf`, not `anchor build`, in a fresh clone: `anchor build` generates a new
program keypair and rewrites `declare_id!`, and then the program-id test in
`tests/worker_ix.rs` fails on purpose.

The integration tests load `target/deploy/brace.so` into [LiteSVM](https://github.com/LiteSVM/litesvm)
and run real transactions in-process. No validator or RPC is needed.

`rustfmt.toml` sets a 120-column width. Formatting-only commits are listed in
`.git-blame-ignore-revs`; run `git config blame.ignoreRevsFile .git-blame-ignore-revs` once
so `git blame` skips them.

## Relayer Worker (TypeScript)

```bash
cd worker
npm ci
npx tsc --noEmit
npx vitest run
```

Tests use captured Gemini fixtures (`worker/test/fixtures/`) and an in-memory store, so they
run offline.

To run the Worker locally, copy [`worker/.dev.vars.example`](../worker/.dev.vars.example) to
`worker/.dev.vars` (git-ignored), fill in **devnet** values, and use `npx wrangler dev`. The
`[vars]` and D1 binding in `wrangler.toml` belong to the original hackathon deployment; use your
own Cloudflare account, D1 database and program id for anything you run.

| Name | Kind | Purpose |
|---|---|---|
| `PROGRAM_ID` | var | Brace program id |
| `RPC_URL`, `RPC_URLS` | var | Devnet RPC, plus a comma-separated fallback list |
| `RELAYER_SECRET` | secret | Base58 64-byte devnet relayer keypair that signs `post_quotes` |
| `STREAMS_SINK_SECRET` | secret | Shared header value QuickNode sends to `/streams` |
| `QN_SECURITY_TOKEN` | secret, optional | Enables HMAC verification of Streams webhooks |
| `DB` | D1 binding | Posts, actions, relayer health |

Secrets are set with `wrangler secret put`, never in `wrangler.toml`.

## Web app (Next.js)

```bash
cd app
npm ci
cp .env.example .env.local      # optional: choose a devnet RPC
npm run dev                     # http://localhost:3000
npx tsc --noEmit && npx vitest run
npm run build                   # local production build only
```

| Variable | Default | Purpose |
|---|---|---|
| `NEXT_PUBLIC_RPC_URL` | `https://api.devnet.solana.com` | Devnet RPC the browser reads Feed and Position accounts from |

`NEXT_PUBLIC_` variables are embedded in the browser bundle: never put a secret in one. The
relayer URL the history page reads is the constant `RELAYER_URL` in `app/lib/history.ts`.

`/dev-preview` renders the borrow screens with a sample position for screenshots; it returns
404 in production builds.

## Accuracy tracker (Python)

```bash
cd tracker
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m brace_tracker collect --once
python -m brace_tracker report --plots
pytest -q && ruff check . && ruff format --check .
```

`BRACE_RELAYER_URL` selects the relayer. Details: [tracker/README.md](../tracker/README.md).

## Deploying your own devnet instance

This fork does not operate the hackathon deployment (program, relayer, website). To run your
own copy on devnet:

1. Generate your own program keypair and replace the program id everywhere it appears
   (`git grep Frv6CVJKADmkM2cnBSMKgBWPvtHsfYkfye5d4vB84WyC`): `declare_id!` in
   `programs/brace/src/lib.rs`, `Anchor.toml`, `app/lib/brace.ts`, both `idl.json` copies,
   `worker/wrangler.toml`, `worker/filters/brace-program.js`, `scripts/devnet-setup.mjs` and the
   program-id test in `programs/brace/tests/worker_ix.rs`.
2. Build with `cargo build-sbf` and deploy with the Solana CLI or Anchor.
3. Run `scripts/devnet-setup.mjs` (dry run by default; `--execute` to send). It initializes the
   config, creates the pool and posts the first SOL ladder back to back so there is no window
   in which `initialize` can be front-run or users can deposit before a SOL feed exists. Keys
   are read from `DEPLOYER_KEY` and `RELAYER_KEY` paths (defaults `~/keys/deployer.json`,
   `~/keys/relayer.json`); `RPC_URL` selects the cluster.
4. Deploy the Worker to your own Cloudflare account with your own D1 database and secrets, and
   create a QuickNode Stream with `worker/filters/brace-program.js` pointing at `/streams`.
5. Deploy the app with `NEXT_PUBLIC_RPC_URL` and, if needed, your relayer URL.

None of the GitHub Actions workflows in this repository deploy anything.

## Conventions

- Integer fixed-point only in the program (`_e6`, `_e9`, `_bps` suffixes give the scale); no
  floats outside tests.
- Every arithmetic step that can overflow uses checked operations; math functions return
  `Option` and never panic.
- Fail safe: missing, thin or stale data may only lower a limit.
- Commit messages: imperative subject line, body explaining why.
