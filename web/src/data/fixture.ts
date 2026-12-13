export const FIXTURE_TAG = "[SAMPLE FIXTURE]";
export const FIXTURE_SOURCE = "fixture";

export type ScoreRow = {
  metric: string;
  savant: string;
  fair: string;
  unit?: string;
  check?: boolean;
};

export const SCORE_ROWS: ScoreRow[] = [
  { metric: "pass@3", savant: "3/3", fair: "1/3" },
  { metric: "Root-cause recall", savant: "94", fair: "41", unit: "%" },
  { metric: "Hop accuracy", savant: "3/3", fair: "1/3" },
  { metric: "Median latency", savant: "14.2", fair: "9.8", unit: "s" },
  { metric: "Bisect match", savant: "3/3", fair: "0/3", check: true },
];

export function showsFixtureBadge(source: string): boolean {
  return source !== "live";
}

export type HopId = "4b71d0e" | "c28e9a4" | "9f3a2c1" | "71be0f4";

export type Hop = {
  id: HopId;
  label: string;
  chip: string;
  gold: boolean;
  message: string;
  when: string;
  add: string;
  del: string;
  files: string;
  parent: string;
  path: string;
  hunk: string;
  traceIndex: number;
};

export const HOPS: Hop[] = [
  {
    id: "4b71d0e",
    label: "Rounding policy split",
    chip: "ORIGIN",
    gold: true,
    message: "refactor(money): extract rounding policy",
    when: "fixture-dev · 2026-03-02",
    add: "+64",
    del: "−18",
    files: "4 files",
    parent: "a91c0e2",
    path: "src/money/rounding.ts",
    hunk: "@@ -12,6 +12,11 @@",
    traceIndex: 2,
  },
  {
    id: "c28e9a4",
    label: "Cache drops currency",
    chip: "HOP 1",
    gold: false,
    message: "perf(billing): cache currency scale per tenant",
    when: "fixture-dev · 2026-03-09",
    add: "+22",
    del: "−9",
    files: "2 files",
    parent: "4b71d0e",
    path: "src/billing/scale-cache.ts",
    hunk: "@@ -10,4 +10,8 @@",
    traceIndex: 3,
  },
  {
    id: "9f3a2c1",
    label: "Stale scale read",
    chip: "HOP 2",
    gold: false,
    message: "feat(billing): batch invoice line totals",
    when: "fixture-dev · 2026-03-14",
    add: "+38",
    del: "−12",
    files: "3 files",
    parent: "5d0c7aa",
    path: "src/billing/totals.ts",
    hunk: "@@ -88,9 +88,12 @@",
    traceIndex: 5,
  },
];

export const FAIR_PICK: Hop = {
  id: "71be0f4",
  label: "Fair RAG pick",
  chip: "DECOY",
  gold: false,
  message: "feat(billing): batch helper for line sums",
  when: "fixture-dev · 2026-03-11",
  add: "+17",
  del: "−4",
  files: "1 file",
  parent: "88aa10c",
  path: "src/billing/batch.ts",
  hunk: "@@ -4,3 +4,9 @@",
  traceIndex: 1,
};

export const CAUSAL: HopId[] = ["4b71d0e", "c28e9a4", "9f3a2c1"];

export function hopById(id: HopId): Hop {
  return HOPS.find((hop) => hop.id === id) ?? FAIR_PICK;
}
