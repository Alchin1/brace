# Brace

**Prediction-market implied volatility as an onchain risk oracle for Solana lending.**

[![CI](https://github.com/Alchin1/brace/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Alchin1/brace/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Alchin1/brace/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/Alchin1/brace/actions/workflows/codeql.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Rust 1.89](https://img.shields.io/badge/Rust-1.89-orange?logo=rust)
![Anchor 1.2.2](https://img.shields.io/badge/Anchor-1.2.2-512da8)
![Solana devnet](https://img.shields.io/badge/Solana-devnet-9945ff?logo=solana)
![TypeScript](https://img.shields.io/badge/TypeScript-5.9-3178c6?logo=typescript&logoColor=white)
![Next.js 15](https://img.shields.io/badge/Next.js-15-black?logo=next.js)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776ab?logo=python&logoColor=white)

> **Portfolio fork maintained by Alchin Daryabarijavad.** Brace began as a team submission to
> the UBC 2026 hackathon. The original implementation and its full commit history are preserved
> here under the MIT license; the upstream project is
> [ohjay-official/brace](https://github.com/ohjay-official/brace). See
> [My contributions](#my-contributions) for what I built.

Lending markets set loan-to-value (LTV) limits by governance vote and rarely change them, so
limits are still the calm-week numbers when volatility arrives. Brace reads Gemini's live
"price X or above" prediction-market ladders, **computes implied volatility onchain** in a
Solana program, and tightens borrowing limits before the move. Limits never exceed a 75%
governance cap, stale data only ever lowers them, and odds never liquidate anyone.

**Status:** research and educational prototype on Solana devnet. Not audited, not a production
lending protocol, no real funds.

<p align="center">
  <img src="docs/images/board.png" width="260" alt="The Brace risk board on a phone: SOL's live borrow limit at 70.7% with implied volatility 73.8%, and the curve of the chance SOL ends above each strike, fitted from 8 live Gemini quotes.">
</p>

## Contents

- [Features](#features)
- [Live demo](#live-demo)
- [Architecture](#architecture)
- [How the volatility oracle works](#how-the-volatility-oracle-works)
- [Accuracy tracker](#accuracy-tracker)
- [Getting started](#getting-started)
- [Testing](#testing)
- [Security and limitations](#security-and-limitations)
- [My contributions](#my-contributions)
- [Project history and credits](#project-history-and-credits)
- [Documentation](#documentation)

## Features

- **Onchain volatility fit.** The relayer posts Gemini's raw bid/ask quotes; the Anchor program
  fits them with integer-only math (probit lookup table, least squares, integer square roots).
  The relayer cannot post a volatility number directly.
- **Live, enforced risk limits.** `borrow` and `withdraw` check the position against the
  current limit and reject over-limit transactions onchain with `RiskTightened` (6005).
- **Fail safe, not fail open.** Thin, stale or inconsistent data never loosens a limit: it
  holds for 5 minutes, then steps down 2.5 points every 5 minutes; after an hour without a
  confident price, borrowing and liquidation pause.
- **Odds never liquidate.** Liquidation uses only a fixed 80% threshold.
- **Complete history, including failures.** QuickNode Streams delivers every program
  transaction, including rejected borrows, to the relayer, which serves `/history` and
  `/actions`.
- **Forecast validation.** A Python tracker scores the implied-volatility forecasts against
  realised prices over 1-hour and 24-hour horizons.

## Live demo

The hosted demo is the original hackathon deployment. It is operated by the upstream project,
not by this fork, and may stop updating.

| What | Link | Needs |
|---|---|---|
| Risk board | [braced.vercel.app](https://braced.vercel.app) | Nothing |
| Borrow demo | [braced.vercel.app/borrow](https://braced.vercel.app/borrow) | Phantom with Testnet Mode on Solana Devnet |
| History | [braced.vercel.app/history](https://braced.vercel.app/history), [`/history` feed](https://brace-relayer.ohjaye0.workers.dev/history?asset=SOL) | Nothing |
| Program | [`Frv6CVJK…84WyC` on Explorer](https://explorer.solana.com/address/Frv6CVJKADmkM2cnBSMKgBWPvtHsfYkfye5d4vB84WyC?cluster=devnet) | Nothing |

**Try it:** open the board, tap **Try a borrow**, connect a devnet wallet, open a position,
deposit 0.5 SOL, then slide the amount past the live limit and submit. Phantom warns that the
simulation failed because the program refuses the borrow; confirming anyway lands a rejected
transaction onchain. Lower the amount under the limit and the borrow succeeds.

**Recorded evidence on devnet (Nov 17, 2026):**

- A packed `post_quotes` transaction logging `brace SOL conf=1 sigma_bps=8438 max_ltv=6939`,
  40,674 compute units for SOL:
  [Explorer](https://explorer.solana.com/tx/5cwQA5BzCHPZPJTDbs6bRiPX649mQr8v4vj8C2kXusPayhZk6pL5mmMC9nJtuKHqzw5ad2mhjHiFrgwNjRajcgNB?cluster=devnet)
- Open position:
  [Explorer](https://explorer.solana.com/tx/2khAyi6PQUAYJkByPZeYw3YP2EfTwmE1eq2GHVXd6oCoG3XTa83viTdiEMByHyTVXnP7Ppijw19qiyA7vtpJDBh4?cluster=devnet);
  deposit 0.5 SOL:
  [Explorer](https://explorer.solana.com/tx/3zSophyyijMXYDmNcQ4Bju39AyT8id8FLfGkSjZEf3yzfRd2Vix2yUb3fgZ2t68EUz2tY85thYkeVNvzc4dy4A1E?cluster=devnet)
- Over-limit borrow **rejected** with `RiskTightened`, log `brace blocked ltv=7208 limit=6954`:
  [Explorer](https://explorer.solana.com/tx/59uvMm48LV248sXSnvTV9wb8ZpVZmB8Q3ffiAsq3NU97wjU3wuSGD4EBSihWYpm1qZhrQNATA5rz5v1GWH6RVHnP?cluster=devnet)
- Borrow of 8.30 test USD **accepted**, log `brace borrow ... ltv=2303 limit=6952`:
  [Explorer](https://explorer.solana.com/tx/42EzMtDmmcengifcyTXjLY2BT3K1s8XCdVMEG3usorpbGiYEL5KgFHyBpWm9PyVi3Tymjg34PKqqmeCSQeJgehSf?cluster=devnet)

## Architecture

```mermaid
flowchart LR
  G[Gemini public API<br/>ladders + spot] -->|every minute| W[Relayer Worker<br/>Cloudflare]
  W -->|post_quotes: raw quotes| P[Brace program<br/>Solana devnet]
  U[User wallet] -->|deposit / borrow /<br/>repay / withdraw| P
  P -->|Feed accounts| A[Web app<br/>Next.js]
  P -->|every tx, incl. failed| Q[QuickNode Streams]
  Q -->|webhook| W
  W -->|/history, /actions| A
  W -->|/history| T[Accuracy tracker<br/>Python]
```

| Path | Component | Stack |
|---|---|---|
| [`programs/brace`](programs/brace) | Oracle, limits, demo lending pool, liquidation | Rust, Anchor 1.2.2, SPL Token; tests in LiteSVM |
| [`worker`](worker) | Relayer cron, Streams sink, `/history` API | TypeScript, Cloudflare Workers, D1 |
| [`app`](app) | Risk board, borrow flow, history charts | Next.js 15, React 19, Solana wallet adapter |
| [`tracker`](tracker) | Forecast validation and reports | Python 3.10+, standard library (matplotlib optional) |
| [`scripts`](scripts) | One-command verify, devnet setup | Bash, Node.js |

Sequence diagrams, the account model, the limit state machine and trust boundaries are in
[docs/architecture.md](docs/architecture.md).

## How the volatility oracle works

Each Gemini contract "price ≥ K at expiry" trades at a probability *P(K)*. If the price at
expiry *T* is lognormal with median *F* and total volatility *σ√T*:

```
P(K) = N( ln(F/K) / (σ√T) )   ⇒   probit(P) = ln(F/K_ref)/(σ√T) − ln(K/K_ref)/(σ√T)
```

so `z = probit(P)` is a straight line in `x = ln(K/K_ref)` with slope `−1/(σ√T)`. The program:

1. **Filters quotes.** Both sides present, spread ≤ 15 cents, mid between 3% and 97% (checked
   before snapping to the 0.5% probit grid), strikes within 15% of the median strike, at least
   3 points spanning ≥ 0.5%.
2. **Fits.** Ordinary least squares on (x, z) in i128 fixed point gives `σ√T` and the implied
   median *F*. `ln` and `exp` use short series valid on the filtered range; the probit is a
   199-entry table.
3. **Checks confidence.** Expiry 15 min–72 h away, spot within 3% of *F*, annualised σ ≥ 5%.
4. **Scales to a 24-hour move.** `s = σ√T · √(24h / T)`.
5. **Sets the limit.** `limit = 80% × (1 − 3s)`, clamped to [30%, 75%].
6. **Decays when stale.** The effective limit holds 5 minutes after the last confident post,
   then drops 2.5 points per 5 minutes down to min(50%, last limit). Borrowing, withdrawals
   with debt and liquidation require a confident price less than an hour old.

A captured Gemini SOL ladder in the unit tests fits to 82.7% annualised volatility and a 69.6%
limit, matching an independent floating-point reference
([`math.rs`](programs/brace/src/math.rs) tests).

<details>
<summary><strong>Economic design and assumptions</strong></summary>

- **Collateral and debt.** Users deposit devnet SOL and borrow a test USD token (6 decimals)
  minted by the pool. Collateral is valued at Gemini's SOL spot. Interest is 0%: this
  demonstrates the risk limit, not a full market.
- **Liquidation.** Fixed at 80% LTV, never driven by odds. A liquidator repays the full debt and
  receives collateral worth the debt plus 5%. LTV for this check is rounded in the borrower's
  favour.
- **Assumptions.** Price at expiry is roughly lognormal; three 24-hour standard deviations is
  the safety margin; the volatility term structure is flat when scaling to 24 hours.
- **When they fail.** Unconfident or stale data holds, then lowers, the limit and eventually
  pauses borrowing. Gemini quotes are thin, which is why confidence scoring exists.

</details>

<details>
<summary><strong>How Brace compares (sources checked Nov 17, 2026)</strong></summary>

| Product | Volatility input | Forward-looking | Where the maths runs |
|---|---|---|---|
| **Brace** | Gemini prediction-market ladders | Yes, implied from traded probabilities | Onchain in the Solana program |
| [Kamino](https://docs.kamino.com/curators/markets/risk-parameters) | Curator-set risk parameters | Not described as implied-vol driven | Parameters set by curators |
| [Jupiter Lend](https://docs.jup.ag/user-docs/earn/lend/borrow/introduction) | Per-vault LTV, Chainlink/Pyth prices | Not stated | Not stated |
| [Gauntlet](https://www.gauntlet.xyz/resources/gauntlets-parameter-recommendation-methodology) | Agent-based simulations | Scenario-based | Offchain simulations |
| [Chaos Labs](https://chaoslabs.xyz/posts/a-ux-framework-for-onchain-lending-products) | Risk Oracles within governance bounds | Not stated as implied vol | Not stated |
| [Chainlink rate and volatility feeds](https://docs.chain.link/data-feeds/rates-feeds) | Realized volatility | No (realized) | Offchain, published onchain |
| [Block Scholes](https://docs.blockscholes.com/) | Options implied-vol surfaces | Yes | Offchain API (API key) |
| [Pyth](https://docs.pyth.network/price-feeds/best-practices) | Price + confidence interval | No | Onchain read of price/confidence |

The production protocols above have deep liquidity, established oracles and long operating
records; Brace is a devnet prototype. Its distinguishing idea is public prediction-market
implied volatility, computed onchain and wired into a limit the program enforces. The full,
cited comparison from the hackathon is in the upstream README.

</details>

## Accuracy tracker

[`tracker/`](tracker) collects the oracle's posts from `/history` and asks whether realised
prices stayed inside the 1σ and 2σ bands the posted volatility implied, over **1-hour** and
**24-hour** horizons. It scores only confident posts, matches each forecast to the nearest
observation within 10 minutes, reports Wilson 95% intervals and exact binomial tests against
nominal coverage (68.27% / 95.45%), checks calibration with the z-score RMS, and computes
intervals on a **non-overlapping** subsample because minute-by-minute forecasts overlap.
Outputs are JSON, CSV, text and optional charts.

```bash
cd tracker && pip install -e ".[plot]"
python -m brace_tracker collect --once
python -m brace_tracker report --plots
```

No collected data or hit rates are published in this repository; reports come only from data
you collect. Method and limitations: [docs/accuracy-tracker.md](docs/accuracy-tracker.md).

## Getting started

Prerequisites: Rust 1.89 (pinned), the Solana/Agave CLI for `cargo build-sbf`, Node.js 20+,
Python 3.10+.

```bash
git clone https://github.com/Alchin1/brace.git && cd brace

# Program
cargo build-sbf --manifest-path programs/brace/Cargo.toml
cargo test -p brace

# Relayer Worker
(cd worker && npm ci && npx vitest run)

# Web app (http://localhost:3000, reads devnet)
(cd app && npm ci && cp .env.example .env.local && npm run dev)

# Accuracy tracker
(cd tracker && pip install -e ".[dev]" && pytest -q)
```

Use `cargo build-sbf`, not `anchor build`, in a fresh clone: `anchor build` generates a new
program keypair and the program-id test fails on purpose. Environment variables, local Worker
setup and running your own devnet instance are covered in
[docs/development.md](docs/development.md).

## Testing

| Suite | Tests |
|---|---:|
| Program (Rust): 24 unit, 12 oracle, 9 pool, 12 adversarial, 1 fuzz run of 3,000 random actions, 3 relayer-encoding | 61 |
| Relayer Worker and Streams filter (Vitest) | 123 |
| Web app (Vitest) | 94 |
| Accuracy tracker (pytest) | 62 |

Counts are from CI. Every push runs formatting, Clippy, type checks, all suites, the SBF build
and a local Next.js build; CodeQL and dependency audits run on `main`. Details:
[docs/testing.md](docs/testing.md). `scripts/verify.sh` runs everything locally and then
checks the live relayer.

## Security and limitations

- **Trusted relayer** for quotes and spot price, bounded by onchain checks: spot must sit within
  3% of the implied median, only confident posts move it, and limits stay under the cap.
- **`initialize` can be front-run** on a fresh deploy; the setup script deploys and initializes
  back to back and verifies the admin.
- **Simplified lending:** 0% interest, full-debt liquidation only, test USD with no value.
- **Thin markets:** Gemini quotes exist but trades are rare, hence confidence scoring and
  fail-safe staleness.
- **Phantom simulation:** Phantom simulates before signing, so an over-limit borrow shows
  "Failed to simulate"; the user must confirm past the warning for the rejection to land
  onchain.
- **Reviews, not an audit:** five internal review passes, each finding fixed with a test
  ([docs/reviews.md](docs/reviews.md)).

The trust model, hardening recommendations and current dependency advisories are in
[SECURITY.md](SECURITY.md). Report vulnerabilities privately through
[GitHub security advisories](https://github.com/Alchin1/brace/security/advisories/new).

## My contributions

I'm Alchin Daryabarijavad. On the original hackathon team I:

- **Built the accuracy tracker** that evaluates realised price movements against the oracle's
  predicted volatility bands over 1-hour and 24-hour horizons (the `brace-tracker` branch
  history, now merged into `main`).
- **Prepared and delivered the project demonstration** at the in-person judging in Austin.

In this portfolio fork I:

- Reworked the tracker into a tested Python package: incremental, fault-tolerant collection;
  confident-only scoring; nearest-observation matching; Wilson intervals and exact binomial
  tests; non-overlapping-window inference; JSON/CSV/chart reports; 62 unit tests.
- Added CI for all four components (including the SBF build and LiteSVM suite), CodeQL,
  dependency auditing and review, and Dependabot.
- Added program unit tests (15 → 24) and fixed the Clippy finding, applied a consistent
  rustfmt configuration, and added tests for the relayer's data contract and the app's
  `/api/ladder` route.
- Patched a critical and a moderate npm advisory, documented the remaining ones, and replaced
  placeholder security metadata.
- Wrote the architecture, API, development, testing, tracker and security documentation.

The program, relayer and web app were built by the original team; their commits are preserved
unchanged in this repository's history.

## Project history and credits

Brace was built during the UBC 2026 hackathon (Nov 12–21, 2026) for the DeFi & Onchain Apps,
Best Use of Solana, Gemini Prediction Markets and QuickNode Streams tracks. The first commit is
`a71e7ef` (2026-11-15). The original implementation was developed collaboratively, with
AI-assisted tooling, by the team behind
[ohjay-official/brace](https://github.com/ohjay-official/brace); authorship is preserved in the
git history. The team's planning notes from the event are archived in
[docs/archive/hackathon](docs/archive/hackathon).

Services used: Gemini Prediction Markets public API, Solana devnet, Cloudflare Workers and D1,
QuickNode Streams, Vercel.

## Documentation

| Document | Contents |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Components, data flow, accounts, limit lifecycle, trust boundaries |
| [docs/api.md](docs/api.md) | Relayer HTTP API, app route, program instructions, events, errors |
| [docs/development.md](docs/development.md) | Local setup, environment variables, own devnet deployment |
| [docs/testing.md](docs/testing.md) | Test suites, commands, CI |
| [docs/accuracy-tracker.md](docs/accuracy-tracker.md) | Forecast validation methodology |
| [docs/spec.md](docs/spec.md), [docs/reviews.md](docs/reviews.md) | Original design spec and review log |
| [SECURITY.md](SECURITY.md), [CONTRIBUTING.md](CONTRIBUTING.md), [CHANGELOG.md](CHANGELOG.md) | Policies and change history |

## License

[MIT](LICENSE). Copyright notices of the original authors are retained.
