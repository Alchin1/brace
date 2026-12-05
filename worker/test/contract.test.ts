// The /history and /actions JSON contract (docs/api.md): integer-to-decimal scaling,
// query parsing and row windowing. These helpers had only indirect coverage before.
import { describe, expect, test } from "vitest";
import {
  MAX_ROWS,
  parseLimit,
  parseSince,
  parseSinceStrict,
  toActionRecord,
  toHistoryRecord,
  windowRows,
} from "../src/history.ts";
import { bpsToRatio, e6ToNumber, kToNumber, scaledToNumber } from "../src/scale.ts";
import type { ActionRow, PostRow } from "../src/store.ts";

describe("scaledToNumber", () => {
  test("converts onchain integers without float drift", () => {
    expect(bpsToRatio(8272)).toBe(0.8272);
    expect(bpsToRatio(6939)).toBe(0.6939);
    expect(e6ToNumber(71_965_000)).toBe(71.965);
    expect(e6ToNumber(65_261_219_801n)).toBe(65261.219801);
    expect(kToNumber(300)).toBe(3);
  });

  test("handles zero, negatives and whole numbers", () => {
    expect(scaledToNumber(0, 6)).toBe(0);
    expect(scaledToNumber(-1500, 4)).toBe(-0.15);
    expect(scaledToNumber(10_000, 4)).toBe(1);
    expect(scaledToNumber(5n, 0)).toBe(5);
  });
});

describe("parseSinceStrict", () => {
  test("absent or empty means no lower bound", () => {
    expect(parseSinceStrict(null)).toEqual({ ok: true, value: undefined });
    expect(parseSinceStrict("")).toEqual({ ok: true, value: undefined });
  });

  test("accepts unix seconds and truncates fractions", () => {
    expect(parseSinceStrict("1794866304")).toEqual({ ok: true, value: 1794866304 });
    expect(parseSinceStrict("1794866304.9")).toEqual({ ok: true, value: 1794866304 });
    expect(parseSinceStrict(" 12 ")).toEqual({ ok: true, value: 12 });
  });

  test.each(["-1", "abc", "1e9", "0x10", "1234567890123", "NaN", "Infinity"])("rejects %s", (raw) => {
    const r = parseSinceStrict(raw);
    expect(r.ok).toBe(false);
  });

  test("lenient parse drops bad input instead of failing", () => {
    expect(parseSince("oops")).toBeUndefined();
    expect(parseSince("60")).toBe(60);
  });
});

describe("parseLimit", () => {
  test("defaults to the row cap", () => {
    expect(parseLimit(null)).toEqual({ ok: true, value: MAX_ROWS });
    expect(parseLimit("")).toEqual({ ok: true, value: MAX_ROWS });
  });

  test("accepts 1 to MAX_ROWS", () => {
    expect(parseLimit("1")).toEqual({ ok: true, value: 1 });
    expect(parseLimit(String(MAX_ROWS))).toEqual({ ok: true, value: MAX_ROWS });
    expect(parseLimit(" 5 ")).toEqual({ ok: true, value: 5 });
  });

  test.each(["0", String(MAX_ROWS + 1), "1.5", "-3", "ten", "9999999"])("rejects %s", (raw) => {
    expect(parseLimit(raw).ok).toBe(false);
  });
});

describe("windowRows", () => {
  const rows = [1, 2, 3, 4, 5];

  test("returns everything when under the limit", () => {
    expect(windowRows(rows, undefined, 10)).toEqual(rows);
    expect(windowRows(rows, 0, 5)).toEqual(rows);
  });

  test("without since keeps the newest rows, with since the oldest (to page forward)", () => {
    expect(windowRows(rows, undefined, 2)).toEqual([4, 5]);
    expect(windowRows(rows, 1, 2)).toEqual([1, 2]);
  });
});

describe("row to record mapping", () => {
  test("history rows become the tracker contract", () => {
    const row: PostRow = {
      tx: "sig",
      asset: "SOL",
      ts: 1794866304,
      spot_e6: 71_965_000,
      median_e6: 71_750_668,
      sigma_bps: 6842,
      horizon_secs: 86_400,
      k_x100: 300,
      max_ltv_bps: 7140,
      effective_ltv_bps: 7140,
      confident: 1,
      points: 8,
      expiry_ts: 1794952800,
      ticker: "SOL2611172200",
    };
    expect(toHistoryRecord(row)).toEqual({
      ts: 1794866304,
      asset: "SOL",
      spot: 71.965,
      median: 71.750668,
      sigma_annual: 0.6842,
      horizon_secs: 86_400,
      k: 3,
      max_ltv: 0.714,
      effective_ltv: 0.714,
      confident: true,
      points: 8,
      expiry_ts: 1794952800,
      ticker: "SOL2611172200",
      tx: "sig",
    });
    expect(toHistoryRecord({ ...row, confident: 0 }).confident).toBe(false);
  });

  test("action rows keep bps and turn ok into a boolean", () => {
    const row: ActionRow = {
      tx: "sig",
      kind: "blocked",
      ts: 1794866400,
      owner: "owner",
      amount: 8_300_000,
      ltv: 7208,
      limit: 6954,
      ok: 0,
      error: "RiskTightened",
    };
    expect(toActionRecord(row)).toEqual({ ...row, ok: false });
    expect(toActionRecord({ ...row, ok: 1 }).ok).toBe(true);
  });
});
