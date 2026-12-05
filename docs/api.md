# API reference

Three interfaces: the relayer Worker's HTTP API, the web app's one server route, and the
Brace program's instructions, accounts, events and errors.

- [Relayer HTTP API](#relayer-http-api)
- [Web app route](#web-app-route)
- [Program instructions](#program-instructions)
- [Events and logs](#events-and-logs)
- [Error codes](#error-codes)

## Relayer HTTP API

Source: [`worker/src/index.ts`](../worker/src/index.ts). The hackathon deployment is at
`https://brace-relayer.ohjaye0.workers.dev` (operated by the original project, not this fork).

All read endpoints are unauthenticated, allow CORS from any origin (`GET, OPTIONS`) and return
JSON. Invalid input gets `400` with `{ "error": "<plain message>" }`.

### `GET /history`

Onchain oracle posts, oldest first. This is the accuracy tracker's input.

| Query | Type | Default | Rules |
|---|---|---|---|
| `asset` | string | all assets | `SOL`, `BTC`, `ETH`, `XRP` or `ZEC`, any case |
| `since` | unix seconds | none | Non-negative, up to 12 digits; decimals are truncated |
| `limit` | integer | `10000` | 1 to 10,000 |

With `since`, returns the oldest `limit` rows at or after `since`; page forward by passing the
last row's `ts` as the next `since` and de-duplicate on `tx` + `asset`. Without `since`,
returns the newest `limit` rows (still oldest first).

```json
[
  {
    "ts": 1794866304,
    "asset": "SOL",
    "spot": 71.965,
    "median": 71.750668,
    "sigma_annual": 0.6842,
    "horizon_secs": 86400,
    "k": 3.0,
    "max_ltv": 0.714,
    "effective_ltv": 0.714,
    "confident": true,
    "points": 8,
    "expiry_ts": 1794952800,
    "ticker": "SOL2611172200",
    "tx": "<transaction signature>"
  }
]
```

(Values from [`docs/sample-history.json`](sample-history.json), a sample computed from captured
ladders, not an onchain record.)

| Field | Meaning |
|---|---|
| `ts` | Block time of the post (unix seconds) |
| `spot` | Gemini spot price stored with the post. Only changes on confident posts |
| `median` | Ladder-implied median price at expiry |
| `sigma_annual` | Annualised implied volatility (ratio, `0.6842` = 68.42%) |
| `horizon_secs`, `k` | Limit horizon and sigma multiple (default 86,400 s and 3) |
| `max_ltv` | Limit from the last confident fit (ratio) |
| `effective_ltv` | Limit after the stale-data step-down at `ts` (ratio) |
| `confident` | Whether this post passed every confidence check |
| `points` | Quotes used by the fit |
| `expiry_ts`, `ticker` | The Gemini ladder that was fitted |
| `tx` | Transaction signature |

Response headers: `cache-control: public, max-age=30`, `x-brace-cache: <source>`, and
`x-brace-store-error` when the store had a problem but a cached copy was served.

### `GET /actions`

Pool activity, including borrows the program rejected. Same `since` and `limit` rules.

```json
[
  {
    "ts": 1794899041,
    "kind": "blocked",
    "owner": "<wallet>",
    "amount": null,
    "ltv": 7208,
    "limit": 6954,
    "ok": false,
    "tx": "<transaction signature>",
    "error": "RiskTightened"
  }
]
```

`kind` is one of `deposit`, `borrow`, `blocked`, `repay`, `withdraw`, `liquidate`. For `blocked`
rows `error` is `RiskTightened` or `StalePrice`, and `ltv`/`limit` come from the program log
when present. `ltv` and
`limit` are **basis points**. `amount` is lamports for deposits and withdrawals and test USD
base units (6 decimals) for borrows, repays and liquidations.

### `GET /health`

Relayer liveness, cached for 15 s.

```json
{
  "ok": true,
  "lastRun": 1794866340,
  "lastError": null,
  "lastSigs": { "SOL": "<sig>" },
  "feeds": {
    "SOL": { "lastSig": "<sig>", "lastPostTs": 1794866304, "ageSecs": 36, "lastError": null }
  },
  "storeError": null,
  "source": "d1"
}
```

If D1 is unavailable the endpoint still answers 200 with `source: "memory+onchain"`: feed ages
come from the Feed accounts' `posted_at` on devnet and `storeError` explains what failed.
`scripts/verify.sh --live` checks this endpoint.

### `GET /preview?asset=SOL`

The ladder the relayer would post now and the encoded `post_quotes` instruction data, without
signing or sending. Unknown asset: `400`. Gemini failure: `502`.

### `POST /streams`

QuickNode Streams webhook sink. Not for public use.

- Requires header `x-brace-secret` equal to the `STREAMS_SINK_SECRET` Worker secret
  (constant-time comparison), else `401`.
- If `QN_SECURITY_TOKEN` is set, also verifies `X-QN-Signature` =
  HMAC-SHA256(token, `X-QN-Nonce` + `X-QN-Timestamp` + body), else `401`.
- Accepts gzip-encoded bodies. Invalid JSON: `400`. Store failure: `503` with `retry-after: 60`
  so QuickNode redelivers.
- Success: `{ "ok": true, "posts": <n>, "actions": <n>, "txs": <n> }`.

### Cron trigger

`* * * * *`: one run per minute selects a ladder per asset, sends the `post_quotes`
transactions and confirms the previous run's signatures. A failure on one asset does not stop
the others; logs contain only tickers, signatures and short error text.

## Web app route

### `GET /api/ladder?ticker=<TICKER>`

Source: [`app/app/api/ladder/route.ts`](../app/app/api/ladder/route.ts). Server-side proxy for the
live Gemini quotes drawn on the board's chart, so the browser never depends on Gemini's CORS.

- `ticker` must match `^[A-Z0-9]{3,32}$`, else `400` with `reason: "not-found"`; Gemini is not
  called.
- Returns only two-sided `above` quotes with `0 < bid ≤ ask ≤ 1`, sorted by strike.
- Gemini error or timeout (8 s): `200` with `quotes: []` and `reason: "unavailable"`.
- Ladder not listed (expired): `reason: "not-found"`.
- Cached `public, max-age=15, s-maxage=30`.

```json
{ "ticker": "SOL2611172200", "quotes": [{ "strike": 70, "bid": 0.72, "ask": 0.76 }] }
```

## Program instructions

Program id (devnet): `Frv6CVJKADmkM2cnBSMKgBWPvtHsfYkfye5d4vB84WyC`. Source:
[`programs/brace/src`](../programs/brace/src). The full IDL is in
[`app/lib/idl.json`](../app/lib/idl.json).

| Instruction | Signer | Arguments | Effect |
|---|---|---|---|
| `initialize` | admin (payer) | `params: Params`, `relayer: Pubkey` | Creates Config. Rejects invalid params and the default relayer key |
| `set_params` | admin | `params: Params` | Replaces params after the same validation |
| `set_relayer` | admin | `relayer: Pubkey` | Rotates the relayer key (default key rejected) |
| `post_quotes` | relayer (payer) | `symbol: [u8; 8]`, `expiry_ts: i64`, `ticker: [u8; 32]`, `spot_e6: u64`, `quotes: Vec<QuoteArg>` (≤ 16) | Creates the Feed on first use, fits the ladder, updates the limit; emits `QuotesPosted` |
| `init_pool` | admin (payer) | none | Creates Pool and the test USD mint (also if the mint PDA was pre-funded) |
| `open_position` | owner (payer) | none | Creates the caller's Position |
| `deposit` | owner | `lamports: u64` (> 0) | Moves SOL into the pool |
| `borrow` | owner | `amount: u64` (> 0) | Mints test USD if the new LTV is within the effective limit and the price is fresh |
| `repay` | owner | `amount: u64` (0 < amount ≤ debt) | Burns test USD |
| `withdraw` | owner | `lamports: u64` | Returns SOL; with debt, the remaining position must stay within the limit |
| `liquidate` | anyone | none | If LTV > 80% (rounded in the borrower's favour): burns the full debt from the liquidator and pays collateral worth debt + 5% |

`QuoteArg` is `{ strike_e6: u64, bid_bps: u16, ask_bps: u16 }`: strike in millionths of a
dollar, bid and ask as probabilities in basis points.

### Default parameters

From [`constants.rs`](../programs/brace/src/constants.rs) (`DEFAULT_PARAMS`):

| Param | Value | Meaning |
|---|---|---|
| `gov_max_ltv_bps` | 7500 | Governance cap: limits never exceed 75% |
| `liq_threshold_bps` | 8000 | Liquidation threshold, 80% |
| `horizon_secs` | 86,400 | Move horizon for the limit |
| `k_x100` | 300 | Safety margin: 3 standard deviations |
| `abs_floor_ltv_bps` | 3000 | Lowest limit a confident fit can produce |
| `stale_secs` | 300 | Hold the last limit for 5 minutes |
| `stale_step_bps` | 250 | Then step down 2.5 points per period |
| `stale_floor_ltv_bps` | 5000 | Stale decay stops at 50% (or the last limit if lower) |
| `max_spread_bps` | 1500 | Ignore quotes with a spread over 15 cents |
| `min_points` | 3 | Minimum quotes for a confident fit |
| `min_expiry_secs` / `max_expiry_secs` | 900 / 259,200 | Ladder must expire in 15 min to 72 h |
| `max_spot_gap_bps` | 300 | Spot must be within 3% of the implied median |

## Events and logs

| Event | Fields |
|---|---|
| `QuotesPosted` | `symbol`, `confident`, `sigma_bps`, `max_ltv_bps`, `effective_ltv_bps`, `spot_e6`, `median_e6`, `points`, `expiry_ts`, `ticker`, `posted_at` |
| `Deposited` | `owner`, `lamports` |
| `Borrowed` | `owner`, `amount`, `ltv_bps`, `limit_bps` |
| `Repaid` | `owner`, `amount` |
| `Withdrawn` | `owner`, `lamports` |
| `Liquidated` | `owner`, `liquidator`, `debt`, `seized` |

Log lines (stable, parsed by the Worker and the app):

```
brace SOL conf=1 sigma_bps=8438 max_ltv=6939
brace blocked ltv=7208 limit=6954
brace borrow owner=<pubkey> amount=8300000 ltv=2303 limit=6952
brace stale price age=<secs> has_valid=<0|1>
```

## Error codes

| Code | Name | When |
|---|---|---|
| 6000 | `Unauthorized` | Wrong admin, relayer or position owner |
| 6001 | `InvalidParams` | Params out of range or default relayer key |
| 6002 | `TooManyQuotes` | More than 16 quotes |
| 6003 | `InvalidSymbol` | Symbol not 1–8 uppercase letters/digits, zero-padded |
| 6004 | `MathOverflow` | Checked arithmetic overflow |
| 6005 | `RiskTightened` | Borrow or withdrawal would exceed the effective limit |
| 6006 | `NotLiquidatable` | Position at or below the liquidation threshold |
| 6007 | `InsufficientCollateral` | Withdrawal larger than the collateral, or pool would drop below rent |
| 6008 | `InvalidAmount` | Zero amount, zero spot, or repay above the debt |
| 6009 | `StalePrice` | No confident price in the last hour |
