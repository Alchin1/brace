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

## Supply chain

- Every GitHub Action is pinned to a full commit SHA (with the release tag in a comment);
  Dependabot proposes updates. CodeQL checks workflows for unpinned actions.
- Workflows run with `contents: read`, use no repository secrets, check out without persisting
  credentials, and never deploy.
- Pull requests run dependency review, which blocks newly added dependencies with high-severity
  advisories.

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

The [dependency audit workflow](.github/workflows/security-audit.yml) runs `npm audit` and
`cargo audit` on every pull request, on lockfile changes to `main` and weekly. It **fails on any
advisory that has not been reviewed**. The advisories below have no non-breaking fix; each is
listed with its reason in [`.github/npm-audit-allowlist.txt`](.github/npm-audit-allowlist.txt)
or [`.cargo/audit.toml`](.cargo/audit.toml), and should be removed from there as soon as a fix
can be adopted.

Fixed in this fork (December 2026):

| Component | Advisory | Fix |
|---|---|---|
| app | `cross-spawn` < 7.1 (critical, Windows-only command injection), `terser` (moderate) | Lockfile update to cross-spawn 7.1.2 and terser 5.51.4 |
| worker (dev tooling) | `ws` 8.21.0 inside `wrangler` → `miniflare` (high, GHSA-37g9-w4hg-h9qr) | Wrangler 4.163.0 → 4.171.0 (same major); only dev dependencies changed |
| program tests | `ctutils` 0.4.2 (RUSTSEC-2026-0385), via LiteSVM | `ctutils` 0.4.8 |
| program tests | `pin-project-lite` 0.2.17 (yanked) | 0.2.19 |

Accepted until a breaking upgrade is done:

| Component | Advisory | Why it remains |
|---|---|---|
| app | `postcss` 8.4.31 nested in `next` 15 (GHSA-6g55-p6wh-862q, -r28c-9q8g-f849, -qx2v-qp2m-jg93, -fxqj-rqcc-2cmp) | Fixed only in Next.js 16. Build-time processing of the project's own CSS; upgrading changes the deployed site |
| app | `bigint-buffer` via `@solana/spl-token` (GHSA-3gc7-fjrx-p6mg) | npm's only "fix" is a downgrade to spl-token 0.1.8 |
| app, worker, scripts | `stream-json` (GHSA-528h-pc64-c93x, -hqr4-qq8f-hg3x, -mjw6-4jj6-33hc), `uuid` (GHSA-w5hq-g745-h8pq) via `jayson` in `@solana/web3.js` 1.x | Fixed only in `@solana/web3.js` 3.x, a different API used by the wallet adapter, Anchor client and relayer |
| app, scripts | `toml` 3.0.0 via Anchor's TypeScript client (six GHSAs) | Only parses the repository's own `Anchor.toml`; no fixed Anchor release |
| program (Cargo.lock) | `curve25519-dalek` 4.1.3 (RUSTSEC-2026-0620, AVX-512 backend), `crypto-bigint` 0.5.5 (RUSTSEC-2026-0387) | Patched only in 5.1 / 0.7.6, which the Solana 4.x and Anchor 1.2 crates do not accept. The AVX-512 backend is host-only and never used by SBF programs |
| program (Cargo.lock) | Unmaintained: `ansi_term`, `bincode`, `derivative`, `libsecp256k1`, `paste` | Informational warnings from Solana/Anchor dependencies |

Upgrading the wallet and web3 stack changes how the live app talks to wallets and must be tested
with real wallets on devnet before any deployment.

## Secrets

No keys, seeds, API tokens or `.env` files belong in this repository. Worker secrets are set
with `wrangler secret put`; example files (`app/.env.example`, `worker/.dev.vars.example`)
contain placeholders only. The Cloudflare account id and D1 database id in
`worker/wrangler.toml` are identifiers, not credentials.
