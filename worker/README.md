# Brace relayer Worker

Cloudflare Worker that posts Gemini "price X or above" ladders to the Brace program on Solana devnet every minute. The program, not this Worker, does the implied-vol fit.

Do not put keys, seeds or tokens in this folder. `RELAYER_SECRET` and `STREAMS_SINK_SECRET` are Worker secrets, never committed.

## Test (offline, uses captured Gemini fixtures)

```bash
cd worker
npm ci
npm test
npm run typecheck
```

Fixtures in `test/fixtures/` were fetched from the public Gemini API on 2026-11-17, 03:12 UTC.

## Deploy

This fork does not operate the hackathon deployment; the ids in `wrangler.toml` belong to it.
To run your own relayer, follow [docs/development.md](../docs/development.md#deploying-your-own-devnet-instance):

1. Create your own D1 database and replace `account_id`, `database_id` and `PROGRAM_ID` in `wrangler.toml`. Apply `schema.sql` to the database.
2. Set secrets with `npx wrangler secret put RELAYER_SECRET` (base58 64-byte devnet relayer key) and `STREAMS_SINK_SECRET`; optionally `QN_SECURITY_TOKEN`. See `.dev.vars.example`.
3. `npx wrangler deploy` with `CLOUDFLARE_API_TOKEN` in the environment. Deploys keep the D1 binding, the existing secrets and the minute cron from `wrangler.toml`.

`scripts/cf-deploy-relayer.mjs` documents the scripts-API upload used during the hackathon, before `wrangler deploy` was adopted.

RPC: `RPC_URL` plus optional comma-separated `RPC_URLS` (OnFinality first, then Tatum). The relayer retries 429s with backoff and fails over to the next URL. Official `api.devnet.solana.com` 403s Cloudflare IPs.

## Endpoints

- `GET /health` → `{ ok, lastRun, lastError, lastSigs, feeds }` persisted in D1 (survives isolate recycle). `feeds[asset].ageSecs` is age of the last Stream-ingested post (or last relayer signature if none).
- `GET /preview?asset=SOL` → selected ladder and encoded `post_quotes` bytes, no signing. Useful from a phone. Unknown asset → 400.
- `POST /streams` → QuickNode Streams webhook sink. Requires header `x-brace-secret` matching `STREAMS_SINK_SECRET`. If `QN_SECURITY_TOKEN` is set, also verifies `X-QN-Nonce` + `X-QN-Timestamp` + body against `X-QN-Signature` (HMAC-SHA256, decompressed JSON).
- `GET /history?asset=SOL&since=<unix>&limit=<n>` → accuracy-tracker contract (JSON array, oldest first; fields in [docs/api.md](../docs/api.md#get-history)). CORS `*`. `asset` is one of SOL, BTC, ETH, XRP, ZEC (any case) or omitted for all.
- `GET /actions?since=<unix>&limit=<n>` → blocked/allowed feed (kind, owner, amount, ltv, limit, ok, tx, error). CORS `*`.
- Both cap a response at 10,000 rows (`limit` 1 to 10000, default 10000). With `since`, you get the oldest rows from `since`; page forward by passing the last `ts` as the next `since` (dedupe on `tx` + `asset`). Without `since`, you get the newest rows. Unknown asset, bad `since` or bad `limit` → 400 with `{ "error": "..." }`.
- Gemini calls time out after 8 s and RPC calls after 10 s; an RPC timeout is retried on the next URL.

The Stream is not created in this repo (needs a QuickNode key). Filter to paste: `filters/brace-program.js`.

## Cron

`* * * * *`. One transaction per asset (SOL, BTC, ETH, XRP, ZEC). A failure on one asset does not stop the others. Logs only tickers and signatures.
