import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { CASES, CONTEXT, contextNote, grouped, millions, scorecardRows } from "./live";

const webRoot = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const repoRoot = resolve(webRoot, "..");

const BANNED = [
  "MOCKUP FIXTURE",
  "WIRE TO LIVE BENCHMARK JSON",
  "SAMPLE FIXTURE",
  "sample fixture",
  "fixture/ledgerd",
  "fixture/httpx",
  "invoice rounding",
  "invoice_totals",
  "1043.10",
  "1043.09",
  "pass@3",
  "two hops",
  "9f3a2c1",
  "4b71d0e",
  "71be0f4",
  "v2.3.0",
  "HOP 1",
  "3.35M",
  "0.9M",
  "3.2M",
];

function filesUnder(dir: string): string[] {
  const out: string[] = [];
  for (const name of readdirSync(dir)) {
    if (name === "node_modules" || name === "out" || name === ".next") {
      continue;
    }
    const path = join(dir, name);
    if (statSync(path).isDirectory()) {
      out.push(...filesUnder(path));
    } else if (/\.(tsx?|css|md|json)$/.test(name) && name !== "benchmark.json") {
      out.push(path);
    }
  }
  return out;
}

describe("shipped page", () => {
  it("fails if fixture data or the mockup footer ships", () => {
    expect(existsSync(join(webRoot, "src/data/fixture.ts"))).toBe(false);
    expect(existsSync(join(webRoot, "src/data/tape.ts"))).toBe(false);
    const hits: string[] = [];
    for (const path of filesUnder(join(webRoot, "src"))) {
      if (path.endsWith("ship.test.ts")) {
        continue;
      }
      const text = readFileSync(path, "utf8");
      for (const phrase of BANNED) {
        if (text.includes(phrase)) {
          hits.push(`${path}: ${phrase}`);
        }
      }
    }
    expect(hits).toEqual([]);
  });

  it("shows the live scorecard and the measured context range", () => {
    const rows = scorecardRows();
    expect(rows[0]).toEqual({ metric: "Culprit top-1", savant: "26/36", fair: "3/36" });
    expect(rows.find((row) => row.metric === "Wilson 95% CI")).toMatchObject({ savant: "56.0–84.2", fair: "2.9–21.8" });
    expect(rows.find((row) => row.metric === "Context tokens / case")).toEqual({
      metric: "Context tokens / case",
      savant: "0.978–3.351",
      fair: "0",
      unit: "M",
    });
    expect(CONTEXT).toEqual({ min: 977995, max: 3350769, median: 2809828 });
    expect(grouped(CONTEXT.min)).toBe("977,995");
    expect(grouped(CONTEXT.median)).toBe("2,809,828");
    expect(grouped(CONTEXT.max)).toBe("3,350,769");
    expect(millions(CONTEXT.min)).toBe("0.978");
    expect(millions(CONTEXT.max)).toBe("3.351");
    expect(contextNote(CONTEXT)).toContain("977,995");
    expect(CASES).toHaveLength(12);
    expect(CASES.map((item) => item.id)).toContain("BZ-09");
    expect(CASES.every((item) => item.culprit.length === 40)).toBe(true);
    expect(CASES.every((item) => item.fullRuns.length === 3 && item.fairRuns.length === 3)).toBe(true);
  });

  it("recomputes min, max, and median from the benchmark call records", () => {
    const metrics = JSON.parse(readFileSync(resolve(repoRoot, "benchmark/results/run-metrics.json"), "utf8")) as {
      calls: Record<string, { usage: { prompt_tokens: number } }>;
    };
    const perCase = new Map<string, number>();
    for (const [key, rec] of Object.entries(metrics.calls)) {
      const caseId = key.split("|")[0];
      const seen = perCase.get(caseId);
      if (seen !== undefined && seen !== rec.usage.prompt_tokens) {
        throw new Error(`${caseId} prompt tokens differ across runs`);
      }
      perCase.set(caseId, rec.usage.prompt_tokens);
    }
    const values = [...perCase.values()].sort((a, b) => a - b);
    const mid = values.length / 2;
    const median = (values[mid - 1] + values[mid]) / 2;
    expect(values[0]).toBe(977995);
    expect(values[values.length - 1]).toBe(3350769);
    expect(median).toBe(2809828);
    const checked = JSON.parse(readFileSync(resolve(webRoot, "src/data/calls.json"), "utf8")) as { prompt_tokens: Record<string, number> };
    expect(checked.prompt_tokens).toEqual(Object.fromEntries(perCase));
    expect(CONTEXT).toEqual({ min: values[0], max: values[values.length - 1], median });
  });
});

describe("readme", () => {
  it("says Wilson and the measured token range", () => {
    const readme = readFileSync(resolve(repoRoot, "README.md"), "utf8");
    const description = readFileSync(resolve(webRoot, "src/app/layout.tsx"), "utf8");
    const dataset = readFileSync(resolve(repoRoot, "benchmark/datasets/bisectzero-dataset.md"), "utf8");
    for (const text of [readme, description, dataset]) {
      expect(text).not.toMatch(/Clopper/);
      expect(text).not.toContain("3.35M");
      expect(text).not.toContain("0.9M");
      expect(text).not.toContain("3.2M");
      expect(text).toContain("977,995");
      expect(text).toContain("2,809,828");
      expect(text).toContain("3,350,769");
    }
    expect(readme).toContain("Wilson");
    expect(readme).toContain("56.0–84.2");
    expect(readme).toContain("2.9–21.8");
    expect(readme).toContain("26/36");
    expect(readme).toContain("3/36");
    expect(description).toContain("56.0–84.2%");
    expect(description).toContain("2.9–21.8%");
  });
});
