import { afterEach, describe, expect, test, vi } from "vitest";
import { GET } from "../app/api/ladder/route";
import { LADDER_TIMEOUT_MS } from "./timeouts";

afterEach(() => vi.unstubAllGlobals());

describe("/api/ladder", () => {
  test("bad ticker is 400 with reason not-found", async () => {
    const res = await GET(new Request("http://x/api/ladder?ticker=bad!"));
    expect(res.status).toBe(400);
    expect(await res.json()).toMatchObject({ quotes: [], reason: "not-found" });
  });

  test("Gemini fetch carries a timeout signal", async () => {
    let signal: AbortSignal | undefined;
    vi.stubGlobal("fetch", async (_u: unknown, init?: RequestInit) => {
      signal = init?.signal ?? undefined;
      return Response.json({ data: [] });
    });
    const res = await GET(new Request("http://x/api/ladder?ticker=SOL2611172200"));
    expect(await res.json()).toMatchObject({ reason: "not-found" });
    expect(signal).toBeInstanceOf(AbortSignal);
    expect(LADDER_TIMEOUT_MS).toBeLessThanOrEqual(10_000);
  });

  test("Gemini down or timing out returns unavailable, not a crash", async () => {
    vi.stubGlobal("fetch", async () => {
      throw new DOMException("The operation was aborted due to timeout", "TimeoutError");
    });
    const res = await GET(new Request("http://x/api/ladder?ticker=SOL2611172200"));
    expect(res.status).toBe(200);
    expect(await res.json()).toMatchObject({ quotes: [], reason: "unavailable" });
  });
});

describe("/api/ladder quote filtering", () => {
  const TICKER = "SOL2611172200";
  const above = (value: string | undefined, bid: string | null, ask: string | null, type = "above") => ({
    strike: { type, value },
    prices: { bestBid: bid, bestAsk: ask },
  });

  test("keeps only two-sided 'above' quotes with prices in (0, 1], sorted by strike", async () => {
    vi.stubGlobal("fetch", async () =>
      Response.json({
        data: [
          { ticker: "BTC2611172200", contracts: [above("65000", "0.5", "0.6")] },
          {
            ticker: TICKER,
            contracts: [
              above("72", "0.44", "0.50"),
              above("70", "0.72", "0.76", "ABOVE"),
              above("71", "0.40", "0.50", "below"),
              above("73", null, "0.37"),
              above("74", "0.30", "0.20"),
              above("75", "0.90", "1.20"),
              above("abc", "0.20", "0.30"),
              above(undefined, "0.20", "0.30"),
              above("76", "0", "0.10"),
            ],
          },
        ],
      }),
    );
    const res = await GET(new Request(`http://x/api/ladder?ticker=${TICKER}`));
    expect(res.status).toBe(200);
    expect(res.headers.get("Cache-Control")).toContain("max-age=15");
    expect(await res.json()).toEqual({
      ticker: TICKER,
      quotes: [
        { strike: 70, bid: 0.72, ask: 0.76 },
        { strike: 72, bid: 0.44, ask: 0.5 },
      ],
    });
  });

  test("a Gemini HTTP error is reported as unavailable", async () => {
    vi.stubGlobal("fetch", async () => new Response("down", { status: 503 }));
    const res = await GET(new Request(`http://x/api/ladder?ticker=${TICKER}`));
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ ticker: TICKER, quotes: [], reason: "unavailable" });
  });

  test("an unexpected Gemini body shape is treated as no events", async () => {
    vi.stubGlobal("fetch", async () => Response.json({ data: "nope" }));
    const res = await GET(new Request(`http://x/api/ladder?ticker=${TICKER}`));
    expect(await res.json()).toEqual({ ticker: TICKER, quotes: [], reason: "not-found" });
  });

  test.each(["", "sol2611172200", "AB", "A".repeat(33), "SOL 26", "SOL%2F26"])(
    "rejects ticker %j without calling Gemini",
    async (ticker) => {
      const fetchSpy = vi.fn(async () => Response.json({ data: [] }));
      vi.stubGlobal("fetch", fetchSpy);
      const res = await GET(new Request(`http://x/api/ladder?ticker=${ticker}`));
      expect(res.status).toBe(400);
      expect(fetchSpy).not.toHaveBeenCalled();
    },
  );
});
