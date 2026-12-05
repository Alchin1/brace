# Accuracy tracker: methodology

The accuracy tracker (`tracker/`) asks one question: **when Brace's oracle posted an implied
volatility, did the price that followed stay inside the band that volatility implies, as often
as it should?** It is a calibration check on the forecast, not a trading signal and not a
guarantee of accuracy.

Usage and installation are in [`tracker/README.md`](../tracker/README.md). This page explains
the method, the statistics and their limits.

> **No results are published here.** The repository contains no collected data and no reported
> hit rates. Any figure you see must come from running the tracker against real `/history`
> data; the test suite uses synthetic series only.

## Data

The tracker reads the relayer's `GET /history?asset=<SYMBOL>` feed (contract in
[`api.md`](api.md#get-history)). Each record is one onchain `post_quotes` event:

| Field | Used for |
|---|---|
| `ts` | Forecast time `t` (unix seconds, block time of the post) |
| `spot` | Gemini spot price stored with the post (`S_t`) |
| `sigma_annual` | Annualised implied volatility fitted onchain (`sigma`) |
| `confident` | Whether the onchain fit passed every confidence check |
| `tx` | Transaction signature, used to de-duplicate |

The collector stores raw records unchanged in `tracker/data/<ASSET>.json` (git-ignored),
asking only for rows newer than the last stored timestamp and paging through full pages.

### Validation and missing data

| Situation | Handling |
|---|---|
| `ts` missing, non-integer, boolean or ≤ 0 | Record counted as **invalid** and dropped |
| `spot` missing, non-numeric, non-finite or ≤ 0 | **invalid** |
| `sigma_annual` missing, non-numeric, non-finite or < 0 | **invalid** |
| `sigma_annual == 0` | Kept as an observation, excluded as a forecast (**excluded_zero_sigma**) |
| Same `tx` seen twice | Counted as a **duplicate**; the last copy wins |
| No `tx` | De-duplicated on `ts` instead |
| `confident` not exactly `true` | Treated as not confident |
| Target time later than the newest observation | **pending** (not yet scored) |
| No observation within the tolerance of the target | **skipped_gap** (never imputed) |

Every forecast is accounted for: `forecasts_considered = evaluated + pending + skipped_gap`.

## Confidence filtering

By default only **confident** posts are used, both as forecasts and as realised prices.

This matters because of how the program works (`programs/brace/src/instructions/post_quotes.rs`):
the stored spot price is updated *only* on confident posts. A non-confident post re-emits the
previous confident spot and sigma. Using it as a "realised price" would compare a price with an
older copy of itself and bias the hit rate upwards. `--include-unconfident` restores the old
behaviour for comparison only.

## Scoring a forecast

For a confident post at time `t` and a horizon `h` (1 hour and 24 hours by default):

1. **Horizon volatility.** `sigma_h = sigma * sqrt(h / 31,536,000)`, the square-root-of-time
   scaling the onchain program itself uses (365-day year, `math.rs`).
2. **Realised price.** The confident observation whose timestamp is **closest** to `t + h`,
   accepted only within ±600 s (`--tolerance`). Ties go to the later observation. Posts arrive
   about once a minute, so the tolerance only matters across outages.
3. **Standardised move.** `z = ln(S_{t+h} / S_t) / sigma_h`.
4. **Band hit.** The forecast hits the *k*-sigma band when `|z| ≤ k`, i.e. the realised price
   lies in `[S_t · e^{-k·sigma_h}, S_t · e^{k·sigma_h}]`. Bands are symmetric in log space
   and centred on spot (zero drift), which matches a lognormal model over short horizons.

A well-calibrated forecast hits the 1-sigma band about **68.27%** of the time and the 2-sigma
band about **95.45%** of the time.

## Statistics reported

For each asset and horizon (`report.json`, `summary.csv`):

| Statistic | Meaning |
|---|---|
| `hits / n`, `rate` | Band hit rate over all evaluated forecasts |
| `wilson95_low/high` | Wilson score 95% interval for the hit rate |
| `binomial_p_vs_nominal` | Exact two-sided binomial test of the hit rate against nominal coverage |
| `*_non_overlapping` | The same, on forecasts at least one horizon apart (see below) |
| `z_mean` | Average standardised move; far from 0 means a directional drift the band ignores |
| `z_std`, `z_rms` | Realised-to-implied volatility ratio; > 1 means moves were larger than implied (bands too narrow), < 1 means bands too wide |

`forecasts.csv` lists every scored forecast (forecast and realised time and price, `sigma_h`,
log return, `z`, hit flags) so any number in the summary can be recomputed by hand.

### Why a non-overlapping subsample

With a post every minute, consecutive 24-hour forecasts share 1439 of their 1440 minutes of
price path. Their outcomes are almost perfectly correlated, so treating 1440 forecasts a day as
1440 independent trials would make the confidence interval far too narrow. The tracker
therefore also scores a greedy subsample of forecasts spaced at least `h` apart, whose outcome
windows do not overlap. **Use the non-overlapping interval and p-value for inference**; the
all-forecast rate is still a useful, lower-variance point estimate.

The subsample is small: one week of data gives roughly 7 non-overlapping 24-hour forecasts per
asset and about 168 one-hour forecasts. A wide interval is the honest answer for short runs.

## Charts

`python -m brace_tracker report --plots` also writes:

* `coverage.png`: non-overlapping hit rates with Wilson intervals against nominal coverage.
* `z_histogram.png`: the distribution of `z` against the standard normal density. Fat tails or
  a shifted centre are visible here even when hit rates look acceptable.

## Limitations

* **Model assumptions.** Lognormal returns with zero drift and flat volatility term structure.
  The onchain fit uses the ladder expiring between 15 minutes and 72 hours out; scaling that
  volatility to a 1-hour or 24-hour horizon assumes the term structure is flat.
* **What is scored.** The tracker scores the volatility forecast against Gemini's spot price as
  stored onchain. It does not score the loan-to-value limit itself, which adds a fixed 3-sigma
  safety margin, a governance cap and stale-data step-downs.
* **Data source.** Results depend on the relayer, QuickNode Streams and Gemini liquidity during
  the collection window. Outages appear as `skipped_gap`; nothing is interpolated.
* **Thin markets.** Gemini prediction-market quotes are thin; confident posts can be sparse for
  some assets, which shrinks the sample.
* **Short history.** Calibration conclusions need many non-overlapping windows. A few days of
  data cannot establish that the 24-hour forecast is well calibrated.
