# Security policy

Brace is a **research and educational prototype on Solana devnet**. It handles only devnet SOL
and a test USD token with no value. It is not audited and must not be deployed to mainnet or
used with real funds.

## Reporting a vulnerability

Please report privately through GitHub:
**[Report a vulnerability](https://github.com/Alchin1/brace/security/advisories/new)**
(Security tab → Advisories → Report a vulnerability). Do not open a public issue for a
security problem.

Include the affected component (program, Worker, app, tracker, scripts or workflows), steps to
reproduce, and the impact you expect. You should get an acknowledgement within 7 days. As a
devnet prototype there is no bug bounty.

The hosted demo (website, relayer Worker, devnet program and QuickNode Stream) is operated by
the original hackathon project, not by this fork. Issues that only affect that infrastructure
should also go to the [upstream repository](https://github.com/ohjay-official/brace).

## Supported versions

Only the latest commit on `main` is maintained.

## Trust model

| Actor | Trusted for | Limits on that trust |
|---|---|---|
| Relayer key | Choosing the ladder, posting raw quotes and the spot price | Cannot post a volatility or limit directly: the program fits it from quotes. Spot must be within 3% of the ladder's implied median and only moves on confident posts. Limits never exceed the 75% governance cap, and stale data only lowers them |
| Admin key | `set_params`, `set_relayer`, `init_pool` | Every parameter is range- and order-checked (`Params::is_valid`); the default pubkey is rejected as relayer |
| QuickNode Streams | Delivering program transactions to `/streams` | Shared-secret header (constant-time compare) and optional HMAC signature; the feed is display/history only and never feeds back onchain |
| Gemini API | Market data | Thin or inconsistent ladders are marked not confident; the program enforces spread, mid-range, strike-span, expiry and minimum-sigma checks |

## Review history

The program was reviewed in five passes during the hackathon (functional correctness, access
control, financial logic, adversarial, independent final). No critical or high findings were
reported; each medium and low finding was fixed together with a regression test. The log is in
[docs/reviews.md](docs/reviews.md). These were internal reviews, **not an external audit**.

## Known limitations

- **Trusted relayer.** A compromised relayer key can post fabricated quotes within the checks
  above and so move limits between the floor and the cap. It cannot raise a limit above the cap
  or liquidate anyone (liquidation uses only the fixed 80% threshold).
- **`initialize` front-running.** Anyone can call `initialize` on a fresh deployment before the
  intended admin. `scripts/devnet-setup.mjs` deploys, initializes and checks the stored admin
  back to back to shrink that window.
- **Simplified lending.** 0% interest, full-debt liquidation only, a single collateral asset.

## Recommendations not yet implemented

These would change deployed behaviour, so they are documented rather than applied:

1. **Replay window for Streams webhooks.** When `QN_SECURITY_TOKEN` is set, also reject
   `X-QN-Timestamp` values older than a few minutes, so a captured signed request cannot be
   replayed. (Ingestion is idempotent per transaction, which limits the impact today.)
2. **Request body size limit on `/streams`.** Reject bodies above a fixed size before
   decompressing and parsing them.
3. **Generic error bodies.** `/health` and `/preview` include upstream error text in error
   responses; return a fixed message and keep details in logs.
4. **Rate limiting `/preview`.** It triggers Gemini requests on every call; cache it or put it
   behind Cloudflare rate limiting.
5. **Initialize guard.** Restrict `initialize` to the program's upgrade authority instead of
   relying on deploy-time sequencing.
6. **Reject asks above 100%.** `fit_ladder` relies on the spread and mid-range checks to drop
   quotes with `ask_bps > 10_000`; an explicit bound would make that independent of
   `max_spread_bps`.

## Known dependency advisories

Results from `npm audit` and `cargo audit` on the lockfiles in December 2026. The
[dependency audit workflow](.github/workflows/security-audit.yml) re-runs these weekly.

| Component | Advisory | Status |
|---|---|---|
| app | `cross-spawn` < 7.1 (critical, Windows-only command injection), `terser` (moderate) | **Fixed** by a lockfile patch to cross-spawn 7.1.2 and terser 5.51.4 |
| app | `postcss` via `next` 15 (high, source map / stringify issues at build time) | Needs Next.js 16 (breaking); not upgraded |
| app | `bigint-buffer` via `@solana/spl-token` (high, buffer overflow in `toBigIntLE`) | No non-breaking fix upstream |
| app, worker, scripts | `stream-json`, `uuid` via `jayson` in `@solana/web3.js` 1.x (moderate) | Requires `@solana/web3.js` 2.x / `@solana/kit` migration |
| worker (dev only) | `ws` 8.x via `wrangler` → `miniflare` (high, memory-exhaustion DoS) | Only affects the local `wrangler dev`/deploy tool, not the deployed Worker. The fix upgrades the whole Wrangler toolchain, so it is left to a tested Wrangler update |
| scripts | `toml` via `@anchor-lang/core` (high, parser DoS / prototype pollution) | Only parses the local `Anchor.toml` in a one-off operator script |
| program (Cargo.lock) | `curve25519-dalek` 4.1.3 (RUSTSEC-2026-0620), `crypto-bigint` 0.5.5 (RUSTSEC-2026-0387), `ctutils` 0.4.2 (RUSTSEC-2026-0385); several unmaintained crates | Transitive from the Solana/Anchor and LiteSVM crates; `Cargo.lock` pins the Rust 1.89-compatible graph. Revisit with the next Anchor/Agave upgrade |

Upgrading the wallet and web3 stack changes how the live app talks to wallets and must be tested
with real wallets on devnet before any deployment.

## Secrets

No keys, seeds, API tokens or `.env` files belong in this repository. Worker secrets are set
with `wrangler secret put`; example files (`app/.env.example`, `worker/.dev.vars.example`)
contain placeholders only. The Cloudflare account id and D1 database id in
`worker/wrangler.toml` are identifiers, not credentials.
