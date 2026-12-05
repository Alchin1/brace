# Brace

> **Portfolio fork maintained by Alchin Daryabarijavad.** This project originated as a collaborative UBC 2026 hackathon submission. The original implementation and contributor history are preserved under the MIT license.

## Project overview

Brace is a Solana devnet prototype that transforms prediction-market probabilities into forward-looking volatility estimates and adaptive borrowing limits. This fork highlights my work on Python-based forecast validation and the project demonstration.

**My contribution:** Built an accuracy tracker to evaluate realized price movements against predicted volatility bands over 1-hour and 24-hour horizons; prepared and delivered the project demonstration in Austin. The tracker evaluates coverage rather than claiming guaranteed prediction accuracy.

**Status:** Research and educational prototype, not a production lending protocol. The linked hosted demo and relayer are original project infrastructure, not independently operated by this fork.

**Try the original hackathon demo:** Open the [live risk board](https://braced.vercel.app) (no wallet). Then try a borrow above SOL's limit and watch Solana reject it. A verified over-limit attempt is [this rejected transaction](https://explorer.solana.com/tx/59uvMm48LV248sXSnvTV9wb8ZpVZmB8Q3ffiAsq3NU97wjU3wuSGD4EBSihWYpm1qZhrQNATA5rz5v1GWH6RVHnP?cluster=devnet). Steps are in [Try It](#try-it).

<p align="center">
  <img src="docs/images/board.png" width="260" alt="Brace on a phone: the live SOL borrow limit at 70.7% with implied volatility 73.8%, and the curve of the chance SOL ends above each strike with 8 live Gemini quotes on the fit stored onchain.">
</p>

**Gemini's prediction markets, turned into an onchain volatility oracle for Solana lending.**

Lending markets set loan-to-value limits by governance vote and rarely change them, so limits are still the calm-week numbers when volatility arrives. Brace reads Gemini's live "price X or above" ladders, computes implied volatility onchain on Solana, and tightens borrowing limits before the move. Limits never go above the 75% governance cap, stale data only ever lowers them, and odds never liquidate anyone.

| What | Time and what it needs |
|---|---|
| [Live board](https://braced.vercel.app) | About a minute. No wallet. |
| [Borrow demo](https://braced.vercel.app/borrow) | A few minutes. Phantom with Testnet Mode on Solana Devnet. |
| [History page](https://braced.vercel.app/history) and [live `/history` feed](https://brace-relayer.ohjaye0.workers.dev/history?asset=SOL) | Instant. No wallet. |
| One-command check | A few minutes (the fuzz test is about a minute). `scripts/verify.sh` builds the program, runs every test suite and the app build, then checks the live relayer. Rust 1.89, Solana CLI (`cargo build-sbf`) and Node 20+. |
| Film of the demo | Not included in this fork. |
| [Tracks](#tracks) | DeFi & Onchain Apps, Best use of Solana, Gemini Prediction Markets, QuickNode Streams. |

- [Try it](#try-it)
- [Proof it's real](#proof-its-real)
- [How it compares](#how-it-compares)
- [How Gemini, Solana and QuickNode are used](#how-the-sponsor-tech-is-used)
- [Built during UBC 2026](#built-during-ubc-2026)

## Try It

1. Open the [live board](https://braced.vercel.app). No wallet, no signup. You should see the heading **Lending limits that move before the market does**, SOL's live borrow limit beside Gemini's ladder curve (**chance it ends above**), and **Five limits, traced for 24 hours** for SOL, BTC, ETH, XRP and ZEC.
2. Tap **Try a borrow**. In Phantom, turn on Testnet Mode and select Solana Devnet. Tap **Connect wallet**, then **Open position**, then **Deposit** 0.5 SOL under the heading **Deposit SOL**.
3. Slide the borrow amount past the live limit until the page says **Over the live limit**, tap **Submit anyway**, read the panel **What Phantom shows next**, then tap **Continue in Phantom**. Phantom shows a red "Failed to simulate the results of this request" because the program refuses the borrow: tap **Confirm (unsafe)**, tick the box, then **Yes, confirm (unsafe)**. The program should reject the transaction onchain with `RiskTightened` (error 6005). A verified run at 10:23 Africa/Lagos on Nov 17, 2026 logged `brace blocked ltv=7208 limit=6954`: [rejected borrow](https://explorer.solana.com/tx/59uvMm48LV248sXSnvTV9wb8ZpVZmB8Q3ffiAsq3NU97wjU3wuSGD4EBSihWYpm1qZhrQNATA5rz5v1GWH6RVHnP?cluster=devnet).
4. Lower the amount under the limit and tap **Borrow**. A verified run at 10:24 Africa/Lagos borrowed 8.30 test USD and logged `brace borrow ... ltv=2303 limit=6952`: [accepted borrow](https://explorer.solana.com/tx/42EzMtDmmcengifcyTXjLY2BT3K1s8XCdVMEG3usorpbGiYEL5KgFHyBpWm9PyVi3Tymjg34PKqqmeCSQeJgehSf?cluster=devnet). Both attempts are already in the [Streams `/actions` feed](https://brace-relayer.ohjaye0.workers.dev/actions) and should appear on the [History](https://braced.vercel.app/history) page.

Check the code in these commands (Rust 1.89 and Anchor CLI 1.2.2 for the program):

```bash
scripts/verify.sh            # everything below, then the live checks
scripts/verify.sh --live     # only: app returns 200, relayer healthy, all five feeds posted in the last 2 minutes
```

Or step by step:

```bash
cargo build-sbf --manifest-path programs/brace/Cargo.toml && cargo test -p brace
(cd worker && npm ci && npx vitest run)
(cd app && npm ci && npx vitest run && npm run build)
```

Use `cargo build-sbf`, not `anchor build`, in a fresh clone: `anchor build` creates a new program keypair and rewrites `declare_id`, and then the program id test fails on purpose.

Expected, from a fresh run on Nov 19, 2026 (Africa/Lagos): 52 Rust tests pass (15 math, 12 adversarial, 1 fuzz run of 3,000 random actions in 48.26s, 12 oracle, 9 pool, 3 relayer-encoding); 85 app tests; 95 worker tests.

## Proof It's Real

- **Program on Solana devnet:** [`Frv6CVJKADmkM2cnBSMKgBWPvtHsfYkfye5d4vB84WyC`](https://explorer.solana.com/address/Frv6CVJKADmkM2cnBSMKgBWPvtHsfYkfye5d4vB84WyC?cluster=devnet).
- **Live posts:** a packed `post_quotes` transaction whose logs include `brace SOL conf=1 sigma_bps=8438 max_ltv=6939` (plus BTC, ETH and XRP in the same transaction): [Explorer](https://explorer.solana.com/tx/5cwQA5BzCHPZPJTDbs6bRiPX649mQr8v4vj8C2kXusPayhZk6pL5mmMC9nJtuKHqzw5ad2mhjHiFrgwNjRajcgNB?cluster=devnet). That SOL post used 40,674 compute units.
- **A borrow the program rejected**, and one it accepted, both on Nov 17, 2026 (Africa/Lagos):
  - Open position: [Explorer](https://explorer.solana.com/tx/2khAyi6PQUAYJkByPZeYw3YP2EfTwmE1eq2GHVXd6oCoG3XTa83viTdiEMByHyTVXnP7Ppijw19qiyA7vtpJDBh4?cluster=devnet) (10:22).
  - Deposit 0.5 SOL: [Explorer](https://explorer.solana.com/tx/3zSophyyijMXYDmNcQ4Bju39AyT8id8FLfGkSjZEf3yzfRd2Vix2yUb3fgZ2t68EUz2tY85thYkeVNvzc4dy4A1E?cluster=devnet) (10:23).
  - Rejected over-limit borrow, `RiskTightened` 6005, log `brace blocked ltv=7208 limit=6954`: [Explorer](https://explorer.solana.com/tx/59uvMm48LV248sXSnvTV9wb8ZpVZmB8Q3ffiAsq3NU97wjU3wuSGD4EBSihWYpm1qZhrQNATA5rz5v1GWH6RVHnP?cluster=devnet) (10:23).
  - Accepted borrow of 8.30 test USD, log `brace borrow ... ltv=2303 limit=6952`: [Explorer](https://explorer.solana.com/tx/42EzMtDmmcengifcyTXjLY2BT3K1s8XCdVMEG3usorpbGiYEL5KgFHyBpWm9PyVi3Tymjg34PKqqmeCSQeJgehSf?cluster=devnet) (10:24).
- **History from QuickNode Streams:** [https://brace-relayer.ohjaye0.workers.dev/history?asset=SOL](https://brace-relayer.ohjaye0.workers.dev/history?asset=SOL). The [History page](https://braced.vercel.app/history) charts the last 24 hours of SOL's effective limit and implied volatility from that feed, and lists blocked and allowed borrows from [`/actions`](https://brace-relayer.ohjaye0.workers.dev/actions).
- **The math works on real Gemini data.** A captured SOL ladder used as a test fixture fits onchain to 82.7% implied volatility and a 69.6% limit (`sigma_bps` 8272, `max_ltv_bps` 6960), matching an independent float reference ([`programs/brace/tests/oracle.rs`](programs/brace/tests/oracle.rs), [`src/math.rs`](programs/brace/src/math.rs) unit tests).
- **Reviewed five times** by separate reviewers, findings fixed with a test each ([`docs/reviews.md`](docs/reviews.md)).
- **Forecast validation:** The Python accuracy tracker evaluates 1-hour and 24-hour volatility-band coverage. Reproducible results and datasets are not included in this README.

## What's New Here

**Prediction markets used as risk infrastructure for the rest of DeFi, not as another betting app.**

Forward-looking volatility feeds today usually come from options markets. Gemini already lists daily and hourly price ladders on assets the live board posts, including ZEC.

- **The math runs onchain.** The relayer posts Gemini's raw bid and ask quotes; the program does the fit with integers only (probit lookup table, least squares, square roots). The relayer can't fake a volatility number.
- **Fail safe, not fail open.** Thin, stale or inconsistent data never loosens a limit: it holds, then steps down 2.5 points every 5 minutes. After an hour with no fresh data, borrowing and liquidation stop.
- **Odds never liquidate.** Liquidation uses only the fixed 80% threshold.
- **Real-time history.** QuickNode Streams delivers every program transaction, including failed borrows, to the history feed.

## How It Compares

Sources were fetched on Nov 17, 2026. Each competitor cell is as that vendor's cited page describes the product on that date. **Not stated** means the cited page does not say.

| Product | Data source | Forward-looking? | Assets covered | Update cadence | Where the math runs | Cost and sign-in | Open source |
|---|---|---|---|---|---|---|---|
| **Brace** (this project) | Gemini public "price X or above" ladders and pubticker spots, posted onchain. Live board: [braced.vercel.app](https://braced.vercel.app). | Yes. Implied volatility from traded probabilities of price at expiry. | The live demo posts SOL, BTC, ETH, XRP and ZEC. | Relayer cron every minute. | Onchain in the Solana program. | Public Gemini market data. The board needs no wallet or signup. Borrowing uses a Solana devnet wallet. | Yes, [MIT](LICENSE). |
| [Kamino](https://docs.kamino.com/curators/markets/risk-parameters) (curator-set LTVs) | Curator-chosen risk parameters, "tuned to each asset based on its volatility profile, liquidity, and the reliability of its price oracle." Not described as a live implied-vol oracle. | Not stated as using implied volatility. `loanToValuePct` is curator-set; the liquidation threshold is separate. | Described by market class (stables, majors such as SOL/BTC/ETH, LSTs, long-tail). A complete inventory is not stated on this page. The page uses 70-80% LTV as a reference for majors. | Not stated as automatic. Parameters are configured by curators. | Not stated as an onchain volatility fit. Parameters are set by curators and then enforced by the market. | Not stated on this page. | Not stated on this page. |
| [Jupiter Lend](https://docs.jup.ag/user-docs/earn/lend/borrow/introduction) | Each vault has its own LTV. Prices come from Chainlink and Pyth, or from an exchange rate for pegged and yield-bearing assets. | Not stated. | Examples on this page include SOL (75% LTV), mSOL, JitoSOL and stables. A complete inventory is not stated. | LTV is a per-vault parameter. Position health is described as updating in real time via oracles. The cadence of LTV changes is not stated. | Not stated. | The page says the protocol does not charge additional fees on top of interest. Sign-in requirements are not stated on this page. | Not stated on this page. |
| [Gauntlet](https://www.gauntlet.xyz/resources/gauntlets-parameter-recommendation-methodology) | Agent-based simulations using market, borrower and liquidity data, then parameter recommendations. | The page describes simulations as forward-looking "what if" scenarios. It does not describe a prediction-market or options implied-vol feed. | Not stated (the page refers to protocols they service). | "Thousands of simulation instances daily." Recommendations go through manual QA. The page says there is no stable setting and these parameters are managed dynamically. | Offchain simulations. Not stated as running the simulation onchain. | Not stated on this page. | Not stated on this page. |
| [Chaos Labs](https://chaoslabs.xyz/posts/a-ux-framework-for-onchain-lending-products) | Risk Oracles that "dynamically adjust these parameters (e.g., LTVs, caps, rate slopes)" within "governance-defined bounds." The page does not name a market-data vendor. | Not stated as implied volatility. Described as real-time, responsive risk-parameter adjustment. | Not stated on this page. | "Dynamically adjust." The exact interval is not stated. | Not stated on this page. | Not stated on this page. | Not stated on this page. |
| [Chainlink Rate and Volatility Feeds](https://docs.chain.link/data-feeds/rates-feeds) | Realized volatility from the same data providers used in Chainlink price feeds, with prices sampled every 10 minutes. The docs page states that realized volatility is not implied volatility. A [June 12, 2023 Chainlink blog](https://chain.link/blog/volatility-oracles) describes implied volatility via Chainlink Functions from a provider API, not as an aggregated Data Feed. | Realized volatility feeds: no (historical price movement). Implied volatility via Functions: yes, as that 2023 blog describes it, but not as a standard aggregated feed on the current Rate and Volatility Feeds page. | Not stated on the overview. Inventory is on the [feed addresses](https://docs.chain.link/data-feeds/rates-feeds/addresses) page, which does not inline the list in its documentation index. | "onchain values are updated when the feed heartbeat or deviation threshold is met." Sampling is every 10 minutes. Per-feed heartbeat and deviation are on the addresses page. | Offchain computation, then written onchain as a Data Feed. | Not stated on the overview page. | Not stated on this page. |
| [Block Scholes](https://docs.blockscholes.com/) | Options-derived implied volatility surfaces (IV by strike, delta and moneyness, a BSIV index, calibrated SVI parameters) plus broader market data, via the [REST API](https://docs.blockscholes.com/data-access/rest-api). | Yes. Implied volatility. | "Digital asset data." A specific coin list is not stated on the getting-started or REST API overview pages. | REST for historical and recent data; WebSocket for real-time streaming. An exact interval is not stated on these pages. | Offchain analytics API. The getting-started page also describes on-chain oracle delivery through push and pull models. | REST requests require an `X-API-Key`. Self-service plans and a free trial API key are offered at console.blockscholes.com. | Not stated on these pages. |
| [Pyth price feeds](https://docs.pyth.network/price-feeds/best-practices) | Aggregated price plus a confidence interval (the page's example is $50000 ± $10). | No. Confidence is about current price uncertainty, not implied volatility. | Not stated on this best-practices page. | Not stated as a fixed interval on this page. Freshness and staleness are described as integrator-enforced. | Onchain read of a price and confidence interval. This is not a volatility fit. | Not stated on this page. | Not stated on this page. |

**Where Brace stands out**

- The volatility number is computed onchain from raw Gemini quotes, so the relayer cannot post a made-up sigma.
- Limits move from forward-looking implied vol, including on assets the live board already posts such as ZEC, not only from a governance vote or from backward-looking realized vol.
- Thin or stale data never loosens a limit. After an hour without a fresh post, borrowing pauses.
- Odds never liquidate anyone. Liquidation uses only the fixed 80% threshold. QuickNode Streams records rejected borrows as well as accepted ones (see the rejected transaction above).

**Where others are stronger.** Kamino and Jupiter Lend are production lending markets with deep liquidity and established oracles. Gauntlet and Chaos Labs have long-running parameter-management practice and, in Chaos's description, Risk Oracles that can move LTVs inside governance bounds. Chainlink already ships onchain realized-volatility feeds, and Block Scholes already sells institutional implied-volatility surfaces (an API key is required). Brace is a devnet demo. Its edge is public prediction-market implied vol, computed onchain, and wired into a borrow limit the program actually enforces.

## Tracks

| Track | What fits | Where to check |
|---|---|---|
| DeFi & Onchain Apps | A lending risk primitive plus a working pool that enforces it | [`instructions/borrow.rs`](programs/brace/src/instructions/borrow.rs), Try It steps 3 and 4 |
| Best use of Solana | Volatility math onchain in an Anchor program on devnet; a verified SOL `post_quotes` used 40,674 compute units | [`src/math.rs`](programs/brace/src/math.rs), [`instructions/post_quotes.rs`](programs/brace/src/instructions/post_quotes.rs), [the packed post](https://explorer.solana.com/tx/5cwQA5BzCHPZPJTDbs6bRiPX649mQr8v4vj8C2kXusPayhZk6pL5mmMC9nJtuKHqzw5ad2mhjHiFrgwNjRajcgNB?cluster=devnet) |
| Gemini Prediction Markets | Gemini's live ladders are the only input to the oracle | [`worker/src/`](worker/src), [How Gemini is used](#how-the-sponsor-tech-is-used) |
| QuickNode Streams | Stream `brace-program` on Solana devnet, filtered to the program id, delivers every successful and failed Brace transaction to the Worker `/streams` webhook. That feed powers `/history`, `/actions` and the History page, and provides input for forecast-validation tooling. | [`worker/filters/brace-program.js`](worker/filters/brace-program.js), [live `/history`](https://brace-relayer.ohjaye0.workers.dev/history?asset=SOL) |

## What Works Today

| Piece | State |
|---|---|
| Brace program (oracle, limits, pool, liquidation) | Live on Solana devnet at the address above. 52/52 Rust tests passed on Nov 19, 2026. |
| Relayer Worker (Cloudflare, every minute) | Live at [brace-relayer.ohjaye0.workers.dev](https://brace-relayer.ohjaye0.workers.dev/health). 95/95 worker tests passed on Nov 19, 2026. |
| Streams sink and `/history` API | Live. `/history?asset=SOL` is oldest-first. `/actions` has recorded the verified deposit, blocked borrow and accepted borrow. Bad input gets a 400 with a plain error; responses are capped at 10,000 rows (page forward with `since`). |
| Web app (risk board, borrow flow, history) | Live at [braced.vercel.app](https://braced.vercel.app). 85/85 app tests passed on Nov 19, 2026. |
| Accuracy tracker (Python) | Developed by Alchin Daryabarijavad; reproducible results are not published in this README. |

## How the Sponsor Tech Is Used

**Gemini Prediction Markets API**
- `GET /v1/prediction-markets/events?status=active&category=crypto`: the Worker picks, per asset, the earliest-expiring "above" ladder between 15 minutes and 72 hours out with at least 4 two-sided quotes, and sends up to 16 strikes with bid and ask in basis points.
- `GET /v1/pubticker/{solusd,…}`: spot price, checked onchain against the ladder's implied median (must be within 3%).
- Trading is US-only, so Brace uses public market data only.

**Solana**
- Anchor 1.2.2 program, PDAs for config, per-asset feeds, pool, positions and a test USD mint; SPL Token for the test USD.
- `post_quotes` fits the ladder onchain; `borrow` and `withdraw` check the live limit; failed borrows log `brace blocked ltv=… limit=…`.

**QuickNode Streams**
- Stream name `brace-program`, Solana devnet, **Block** dataset, filtered to program `Frv6CVJKADmkM2cnBSMKgBWPvtHsfYkfye5d4vB84WyC`.
- The filter in [`worker/filters/brace-program.js`](worker/filters/brace-program.js) keeps successful and failed transactions that touch the program, and skips empty blocks.
- Destination: the relayer Worker webhook at `/streams`. The Worker stores rows in D1 and serves `GET /history?asset=SOL` (oldest-first; `sigma_annual` and `effective_ltv` are 0-1 ratios) and `GET /actions` (`ltv` and `limit` are basis points; `ok` is a boolean).
- Why Streams: a rejected borrow changes no account, so reading program state can never show it. The Block dataset includes failed transactions with their logs, so the `brace blocked ltv=… limit=…` line is captured as it happens, without polling an RPC.

## How It Works

```mermaid
flowchart LR
  G[Gemini public API] -->|ladders, spot| W[Relayer Worker\nCloudflare cron, every minute]
  W -->|post_quotes tx| P[Brace program\nSolana devnet]
  P -->|Feed accounts| A[Web app\nrisk board, borrow]
  U[User wallet] -->|deposit, borrow| P
  P -->|all txs incl. failed| Q[QuickNode Streams]
  Q -->|webhook| H[History API]
  H --> A
  H --> T[Accuracy tracker]
```

<details><summary><strong>The math, in short</strong></summary>

Each Gemini contract "price ≥ K at expiry" trades at a probability. Under a lognormal model, z = probit(P) is linear in x = ln(K/K_ref) with slope −1/(σ√T).

1. Keep quotes with both sides, spread ≤ 15 cents, mid between 3% and 97%; skip strikes more than 15% from the middle strike.
2. Least-squares fit gives σ√T and the implied median. The strikes must span at least 0.5%, and σ must be at least 5%.
3. Move over 24 hours: s = σ√T·√(24h/T). Limit = 80% × (1 − 3s), clamped between 30% and the 75% governance cap.
4. Stale data: hold the last limit for 5 minutes, then step down 2.5 points every 5 minutes, never below 50% (or the last limit if lower). After an hour, borrowing and liquidation pause.

</details>

### Economic design and risk assumptions

- **Collateral and debt.** Users deposit devnet SOL and borrow a test USD token (6 decimals) minted by the pool. Collateral is valued at Gemini's SOL spot price. Interest is 0%: this demonstrates the risk limit, not a full market.
- **Borrow limit.** `limit = 80% x (1 - 3 x s)`, where `s` is the 24-hour move implied by Gemini's ladder. It is clamped between 30% and a 75% governance cap, so the market can only tighten a limit, never loosen it past what governance set.
- **Liquidation.** Fixed at 80% LTV, never driven by odds. A liquidator repays the full debt and receives the collateral plus a 5% bonus.
- **Assumptions.** Price at expiry is roughly lognormal, so the ladder's probabilities fit a straight line after a probit transform. Three 24-hour standard deviations is the safety margin. Gemini quotes are thin, so a post counts only with at least 3 two-sided quotes, spreads of 15 cents or less, expiry between 15 minutes and 72 hours, and spot within 3% of the ladder's implied median.
- **When the assumptions fail.** Unconfident or stale data holds the last limit for 5 minutes, then steps it down 2.5 points every 5 minutes to a 50% floor (or the last limit, if lower), and pauses borrowing and liquidation after an hour. The relayer is trusted to post real quotes (see Known Limitations).

## Security

Reviewed in five separate passes (correctness, access control, financial logic, adversarial cases, independent final). No critical or high findings. Every medium and low finding was fixed with a test that reproduces it. Full log: [`docs/reviews.md`](docs/reviews.md).

### Known Limitations

- **The relayer is trusted** for quotes and the spot price. Mitigations: spot only moves on confident posts, must sit within 3% of the ladder's implied median, and goes stale after an hour.
- **`initialize` can be front-run** between deploy and setup. Deploy, initialize and pool setup run back to back from one script, and the stored admin is checked afterwards.
- **Liquidation repays the full debt** only. Test USD has no value.
- **Interest is 0%.** This is a risk-limit demo, not a full lending market.
- **Devnet only.** Gemini liquidity is thin: quotes exist, trades are rare, which is why confidence scoring and fail-safe staleness exist.
- **Phantom simulation of an over-limit borrow.** Phantom simulates before it signs, and the program refuses an over-limit borrow, so Phantom shows "Failed to simulate the results of this request". The user has to confirm past that warning for the rejected transaction to land onchain; the borrow page explains each tap first. Phantom also shows a new-domain notice for any site it has not reviewed yet.

<details><summary><strong>Repository</strong></summary>

| Path | What |
|---|---|
| `programs/brace/src/` | Anchor program: math, state, instructions |
| `programs/brace/tests/` | LiteSVM tests: oracle, pool, adversarial, fuzz invariants, relayer encoding |
| `worker/` | Cloudflare relayer Worker (TypeScript), Streams sink, and tests |
| `app/` | Next.js risk board, borrow flow, and history page |
| `scripts/devnet-setup.mjs` | Deploy-time setup: initialize, pool, admin check |
| `scripts/verify.sh` | One-command check: build, every test suite, app build, live relayer health |
| `docs/` | Spec, plan, reviews, research, event rules, progress log |

</details>

## Built During UBC 2026

**A new project, written entirely inside the hackathon window (hacking opened Thu Nov 12, 6:00 PM CST).**

- First commit: `a71e7ef`, 2026-11-15 23:14 Lagos (16:14 CST). No earlier code, template or boilerplate beyond `anchor init`. Check: `git log --reverse --format='%h %ad %s' --date=iso | head -3`.
- The original hackathon implementation was developed collaboratively with AI-assisted tooling; original authorship and commit history remain intact.
- Runtime: Anchor 1.2.2 (`anchor-lang`, `anchor-spl` with SPL Token), `@solana/web3.js` 1.99.0, Next.js 15.5.29, React 19.3.1.
- Development: LiteSVM 0.15.0, Vitest 5.1.0 (app and worker), TypeScript 5.9.3, Wrangler 4.163.0.
- Services: Gemini Prediction Markets public API, Solana devnet, Cloudflare Workers, QuickNode Streams, Vercel.
- Original team credits and development history remain available in the upstream repository and Git history. This portfolio fork is maintained by Alchin Daryabarijavad.

## License

[MIT](LICENSE).
