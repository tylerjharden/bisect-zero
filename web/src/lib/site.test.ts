import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import benchmark from "../data/benchmark.json";
import { FIXTURE_TAG, SCORE_ROWS, showsFixtureBadge } from "../data/fixture";
import { liveLedgerRows, readSite } from "./site";
import { handleRequest } from "../../../deploy/worker.mjs";

const root = dirname(fileURLToPath(import.meta.url));

describe("site document", () => {
  it("reads the live summary and builds the ledger from it", () => {
    const site = readSite(benchmark);
    expect(site.schema_version).toBe(1);
    expect(site.source).toBe("live");
    expect(site.arms.full).not.toBeNull();
    expect(site.arms.fair_rag).not.toBeNull();
    expect(showsFixtureBadge(site.source)).toBe(false);
    const rows = liveLedgerRows(site);
    expect(rows?.[0].metric).toBe("Culprit top-1");
    expect(rows?.[0].savant).toMatch(/^\d+\/\d+$/);
    expect(liveLedgerRows({ ...site, source: "fixture" })).toBeNull();
    expect(FIXTURE_TAG).toBe("[SAMPLE FIXTURE]");
    expect(SCORE_ROWS).toHaveLength(5);
  });

  it("rejects a document without the two arms", () => {
    expect(() => readSite({ schema_version: 1, arms: {} })).toThrow(/arms/);
  });
});

describe("scorecard grid", () => {
  it("locks the card columns", () => {
    const css = readFileSync(resolve(root, "../styles/base.css"), "utf8");
    expect(css).toContain("grid-template-columns: minmax(0, 1fr) 84px 84px");
    expect(css).toContain("justify-content: flex-end");
  });
});

describe("worker", () => {
  it("accepts an analyze post and serves assets otherwise", async () => {
    const accepted = await handleRequest(new Request("https://bisect.local/api/analyze", { method: "POST", body: JSON.stringify({ case_id: "BZ-01" }) }), {});
    expect(accepted.status).toBe(200);
    expect(await accepted.json()).toEqual({ schema_version: 1, case_id: "BZ-01", status: "accepted" });

    const missing = await handleRequest(new Request("https://bisect.local/api/analyze", { method: "POST", body: JSON.stringify({}) }), {});
    expect(missing.status).toBe(400);

    const wrong = await handleRequest(new Request("https://bisect.local/api/analyze"), {});
    expect(wrong.status).toBe(405);

    const slash = await handleRequest(new Request("https://bisect.local/api/analyze/", { method: "POST", body: JSON.stringify({ case_id: " BZ-01 " }) }), {});
    expect(slash.status).toBe(200);
    expect(await slash.json()).toEqual({ schema_version: 1, case_id: "BZ-01", status: "accepted" });

    const blank = await handleRequest(new Request("https://bisect.local/api/analyze", { method: "POST", body: JSON.stringify({ case_id: "   " }) }), {});
    expect(blank.status).toBe(400);

    let forwarded = false;
    const page = await handleRequest(new Request("https://bisect.local/"), {
      ASSETS: {
        fetch() {
          forwarded = true;
          return new Response("page", { status: 200 });
        },
      },
    });
    expect(forwarded).toBe(true);
    expect(await page.text()).toBe("page");
  });
});
