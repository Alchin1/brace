# Architecture

Brace turns Gemini prediction-market price ladders into an onchain implied-volatility oracle
and uses it to set loan-to-value (LTV) limits in a demo lending pool on Solana devnet.

This page describes the components, how data moves between them and where each trust
boundary sits. Endpoint and instruction details are in [api.md](api.md); the volatility maths
is in the [README](../README.md#how-the-volatility-oracle-works).

## Components

```mermaid
flowchart LR
  subgraph Offchain
    G[Gemini public API<br/>prediction-market ladders<br/>+ pubticker spot]
    W[Relayer Worker<br/>Cloudflare, cron every minute]
    D[(Cloudflare D1<br/>posts, actions, health)]
    T[Accuracy tracker<br/>Python]
  end
  subgraph Solana devnet
    P[Brace program<br/>Anchor / Rust]
    F[(Feed PDAs<br/>one per asset)]
    L[(Pool, Position,<br/>test USD mint)]
  end
  Q[QuickNode Streams<br/>Block dataset, filtered]
  A[Web app<br/>Next.js on Vercel]
  U[User wallet<br/>Phantom / Solflare]

  G -->|ladders, spot| W
  W -->|post_quotes tx<br/>raw bid/ask quotes| P
  P --> F
  P --> L
  U -->|deposit, borrow,<br/>repay, withdraw| P
  P -->|every tx, incl. failed| Q
  Q -->|webhook /streams| W
  W --> D
  D -->|/history, /actions| A
  D -->|/history| T
  F -->|getMultipleAccounts| A
  A -->|/api/ladder| G
```

| Component | Code | Runs on | Responsibility |
|---|---|---|---|
| Brace program | [`programs/brace`](../programs/brace) | Solana devnet | Fits the ladder onchain, stores per-asset feeds, enforces limits in the pool |
| Relayer Worker | [`worker`](../worker) | Cloudflare Workers | Selects ladders, posts raw quotes every minute, ingests Streams webhooks, serves `/history`, `/actions`, `/health` |
| Web app | [`app`](../app) | Vercel | Risk board, asset pages, borrow flow, history charts |
| Accuracy tracker | [`tracker`](../tracker) | Anywhere with Python | Collects `/history` and scores forecast coverage |
| Devnet setup | [`scripts/devnet-setup.mjs`](../scripts/devnet-setup.mjs) | Operator machine | One-shot deploy, `initialize`, `init_pool`, admin check |

## Posting a forecast

```mermaid
sequenceDiagram
  autonumber
  participant Cron as Worker cron (every minute)
  participant Gem as Gemini API
  participant RPC as Solana RPC (fallback list)
  participant Prog as Brace program
  Cron->>Gem: GET prediction-markets/events (crypto, active)
  Cron->>Cron: per asset: earliest "above" ladder 15 min – 72 h out<br/>with ≥ 4 two-sided quotes, up to 16 strikes
  Cron->>Gem: GET pubticker/{asset}usd
  Cron->>RPC: sendTransaction(post_quotes × assets, packed)
  RPC->>Prog: post_quotes(symbol, expiry, ticker, spot, quotes)
  Prog->>Prog: filter quotes, probit table, least squares,<br/>sigma, 24 h move, limit
  alt fit confident and spot within 3% of implied median
    Prog->>Prog: store sigma, limit, spot, last_valid_at
  else not confident
    Prog->>Prog: keep last limit and spot (stale decay applies)
  end
  Prog-->>RPC: logs "brace SOL conf=1 sigma_bps=… max_ltv=…"
  Cron->>RPC: next tick: getSignatureStatuses (lazy confirm)
```

The relayer never computes volatility. It only chooses which ladder to send and posts the raw
best bid and ask for each strike, so a compromised relayer cannot post an arbitrary sigma
directly. It can still choose or fabricate quotes and the spot price; see
[SECURITY.md](../SECURITY.md#trust-model).

## Borrowing against the live limit

```mermaid
sequenceDiagram
  autonumber
  participant User as Wallet
  participant App as Web app
  participant Prog as Brace program
  participant Feed as SOL Feed PDA
  App->>Feed: read feed + config (no wallet needed)
  App->>User: show live limit and max borrow
  User->>Prog: borrow(amount)
  Prog->>Feed: fresh spot? (confident post < 1 h old)
  alt spot stale or missing
    Prog-->>User: StalePrice (6009)
  else LTV after borrow > effective limit
    Prog-->>User: RiskTightened (6005), log "brace blocked ltv=… limit=…"
  else within limit
    Prog->>User: mint test USD, log "brace borrow … ltv=… limit=…"
  end
```

Withdrawals with outstanding debt use the same check. Liquidation ignores the odds-driven
limit entirely and uses only the fixed 80% threshold.

## History and the accuracy tracker

A rejected borrow changes no account, so it can never be read back from program state.
QuickNode Streams delivers whole blocks filtered to the program id
([`worker/filters/brace-program.js`](../worker/filters/brace-program.js)), including failed
transactions and their logs. The Worker's `/streams` endpoint authenticates the webhook,
decodes the program's Anchor events (`QuotesPosted`, `Deposited`, `Borrowed`, `Repaid`,
`Withdrawn`, `Liquidated`) and the `brace blocked ltv=… limit=…` log line of rejected borrows,
and stores them in D1. `/history` and `/actions` serve that table to the app and the tracker.

## Onchain accounts

```mermaid
erDiagram
  CONFIG ||--o{ FEED : "params apply to"
  CONFIG ||--|| POOL : "admin initialises"
  POOL ||--|| USD_MINT : "mint authority"
  POOL ||--o{ POSITION : "holds collateral for"
  CONFIG {
    Pubkey admin
    Pubkey relayer
    Params params
  }
  FEED {
    bytes8 symbol "seed: feed + symbol"
    u64 spot_e6
    u64 sigma_bps
    u16 max_ltv_bps
    bool confident
    i64 last_valid_at
  }
  POOL {
    Pubkey usd_mint "seed: pool"
    u64 total_debt
    u64 total_collateral
  }
  POSITION {
    Pubkey owner "seed: position + owner"
    u64 collateral_lamports
    u64 debt
  }
```

| PDA | Seeds | Created by |
|---|---|---|
| Config | `"config"` | `initialize` (admin) |
| Feed | `"feed"`, 8-byte zero-padded symbol | First `post_quotes` for that symbol (relayer pays) |
| Pool | `"pool"` | `init_pool` (admin) |
| Test USD mint | `"usd_mint"` | `init_pool`; mint authority is the Pool PDA |
| Position | `"position"`, owner | `open_position` (user) |

## Limit lifecycle

The effective limit a borrow is checked against depends on how fresh the last confident fit
is (`math::effective_limit_bps`):

```mermaid
stateDiagram-v2
  [*] --> NoData
  NoData: No confident post yet<br/>limit = stale floor (50%),<br/>borrowing refused (no price)
  Fresh: Fresh (≤ 5 min)<br/>limit = min(fitted limit, 75% cap)
  Stale: Stale (> 5 min)<br/>step down 2.5 points per 5 min,<br/>not below min(50%, fitted limit)
  Paused: Price older than 1 h<br/>borrow, debt withdrawals and<br/>liquidation refuse (StalePrice)
  NoData --> Fresh: confident post
  Fresh --> Stale: no confident post for 5 min
  Stale --> Fresh: confident post
  Stale --> Paused: no confident post for 1 h
  Paused --> Fresh: confident post
```

Limits can only fall when data is missing or poor; they never rise above the governance cap.

## Trust boundaries

| Boundary | Protection |
|---|---|
| Relayer → program | Only `config.relayer` may call `post_quotes`; math runs onchain; spot must sit within 3% of the ladder's implied median; non-confident posts cannot move the spot |
| Admin → program | `set_params` validates every parameter range and ordering; `initialize` is run in the same script as deploy |
| QuickNode → Worker | Shared secret header (constant-time compare) plus optional HMAC-SHA256 signature |
| Public → Worker | `/history`, `/actions`, `/health`, `/preview` are read-only; inputs are validated and responses capped at 10,000 rows |
| Browser → app | `/api/ladder` validates the ticker and proxies Gemini server-side with a timeout |

Known gaps and recommendations are listed in [SECURITY.md](../SECURITY.md).
