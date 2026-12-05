// Unit tests for the QuickNode Streams filter in filters/brace-program.js. The filter is pasted
// into QuickNode as a plain script, so it is loaded here from source rather than imported.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, test } from "vitest";

type Match = {
  signature: string | null;
  err: unknown;
  logMessages: string[];
  blockTime: number | null;
  signer: string | null;
};
type Filter = (stream: unknown) => Match[] | null;

const root = dirname(fileURLToPath(import.meta.url));
const source = readFileSync(join(root, "../filters/brace-program.js"), "utf8");

function loadFilter(): Filter {
  const mod: { exports: { main?: Filter } } = { exports: {} };
  new Function("module", source)(mod);
  if (!mod.exports.main) throw new Error("filter does not define main");
  return mod.exports.main;
}

const main = loadFilter();
const PROGRAM = "Frv6CVJKADmkM2cnBSMKgBWPvtHsfYkfye5d4vB84WyC";
const OTHER = "11111111111111111111111111111111";
const PAYER = "9xQeWvG816bUx9EPjHmaT23yvVM2ZWbrrpZb9PusVFin";

function tx(opts: {
  sig: string;
  keys?: unknown[];
  instructions?: unknown[];
  logs?: string[];
  err?: unknown;
  loaded?: { writable?: string[]; readonly?: string[] };
}) {
  return {
    transaction: {
      signatures: [opts.sig],
      message: { accountKeys: opts.keys ?? [PAYER, OTHER], instructions: opts.instructions ?? [] },
    },
    meta: { err: opts.err ?? null, logMessages: opts.logs ?? [], loadedAddresses: opts.loaded },
  };
}

describe("QuickNode Streams filter", () => {
  test("filters for the deployed program id", () => {
    const wrangler = readFileSync(join(root, "../wrangler.toml"), "utf8");
    expect(wrangler).toContain(`PROGRAM_ID = "${PROGRAM}"`);
    expect(source).toContain(`'${PROGRAM}'`);
  });

  test("returns null when no transaction touches the program", () => {
    expect(main({ data: [] })).toBeNull();
    expect(main({})).toBeNull();
    expect(main({ data: [{ blockTime: 1, transactions: [tx({ sig: "a" })] }] })).toBeNull();
  });

  test("keeps successful and failed transactions and maps their fields", () => {
    const failed = { InstructionError: [0, { Custom: 6005 }] };
    const out = main({
      data: [
        {
          blockTime: 1_800_000_000,
          transactions: [
            tx({ sig: "ok", keys: [PAYER, PROGRAM], logs: ["Program log: brace borrow"] }),
            tx({ sig: "skip" }),
            tx({ sig: "rejected", keys: [{ pubkey: PAYER }, { pubkey: PROGRAM }], err: failed }),
          ],
        },
        { transactions: [tx({ sig: "later", keys: [PAYER, PROGRAM] })] },
      ],
    });
    expect(out).toEqual([
      {
        signature: "ok",
        err: null,
        logMessages: ["Program log: brace borrow"],
        blockTime: 1_800_000_000,
        signer: PAYER,
      },
      { signature: "rejected", err: failed, logMessages: [], blockTime: 1_800_000_000, signer: PAYER },
      { signature: "later", err: null, logMessages: [], blockTime: null, signer: PAYER },
    ]);
  });

  test("detects the program through instructions, loaded addresses and logs", () => {
    const out = main({
      data: [
        {
          blockTime: 5,
          transactions: [
            tx({ sig: "by-program-id", instructions: [{ programId: PROGRAM }] }),
            tx({ sig: "by-index", keys: [PAYER, OTHER, PROGRAM], instructions: [{ programIdIndex: 2 }] }),
            tx({ sig: "by-lookup-table", loaded: { readonly: [PROGRAM] } }),
            tx({ sig: "by-log", logs: [`Program ${PROGRAM} invoke [1]`] }),
            tx({ sig: "unrelated", instructions: [{ programIdIndex: 1 }], logs: ["Program log: hi"] }),
          ],
        },
      ],
    });
    expect(out?.map((m) => m.signature)).toEqual(["by-program-id", "by-index", "by-lookup-table", "by-log"]);
  });
});
