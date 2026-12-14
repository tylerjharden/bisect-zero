export type ArmSummary = {
  aggregate: {
    trial_count: number;
    top1_hits: number;
    top1_rate: number;
    top3_rate: number;
    mrr: number;
    wilson_95: { low: number; high: number };
    cases_with_any_hit: number;
  };
  metrics: {
    latency_s?: { median: number; mean: number };
    prompt_tokens?: { mean: number; total: number };
    retries: number;
  };
};

export type Paired = { pairs: number; mcnemar_p: number; discordant_full_only: number; discordant_fair_rag_only: number };

export type SiteDocument = {
  schema_version: 1;
  dataset_id: string | null;
  source: "fixture" | "live";
  arms: { full: unknown; fair_rag: unknown };
  paired: unknown;
};

export function liveArms(site: SiteDocument): { full: ArmSummary; fair: ArmSummary } | null {
  if (!isArm(site.arms.full) || !isArm(site.arms.fair_rag)) {
    return null;
  }
  return { full: site.arms.full, fair: site.arms.fair_rag };
}

export function readSite(payload: unknown): SiteDocument {
  if (payload === null || typeof payload !== "object") {
    throw new Error("site document must be an object");
  }
  const record = payload as Record<string, unknown>;
  if (record.schema_version !== 1) {
    throw new Error("schema_version must be 1");
  }
  const arms = record.arms;
  if (arms === null || typeof arms !== "object") {
    throw new Error("arms must be an object");
  }
  const armRecord = arms as Record<string, unknown>;
  if (!("full" in armRecord) || !("fair_rag" in armRecord)) {
    throw new Error("arms must include full and fair_rag");
  }
  const dataset = record.dataset_id;
  if (dataset !== null && typeof dataset !== "string") {
    throw new Error("dataset_id must be a string or null");
  }
  const source = record.source === "live" ? "live" : "fixture";
  return {
    schema_version: 1,
    dataset_id: dataset ?? null,
    source,
    arms: { full: armRecord.full ?? null, fair_rag: armRecord.fair_rag ?? null },
    paired: record.paired ?? null,
  };
}

function isArm(value: unknown): value is ArmSummary {
  return value !== null && typeof value === "object" && "aggregate" in value && "metrics" in value;
}

const pct = (value: number) => (value * 100).toFixed(1);

function formatP(value: number): string {
  if (value !== 0 && Math.abs(value) < 0.001) {
    return value.toExponential(1);
  }
  return value.toFixed(3);
}

export type LedgerRow = { metric: string; savant: string; fair: string; unit?: string };

export function liveLedgerRows(site: SiteDocument): LedgerRow[] | null {
  const full = site.arms.full;
  const fair = site.arms.fair_rag;
  if (site.source !== "live" || !isArm(full) || !isArm(fair)) {
    return null;
  }
  const paired = site.paired as Paired | null;
  const rows: LedgerRow[] = [
    { metric: "Culprit top-1", savant: `${full.aggregate.top1_hits}/${full.aggregate.trial_count}`, fair: `${fair.aggregate.top1_hits}/${fair.aggregate.trial_count}` },
    {
      metric: "Wilson 95% CI",
      savant: `${pct(full.aggregate.wilson_95.low)}–${pct(full.aggregate.wilson_95.high)}`,
      fair: `${pct(fair.aggregate.wilson_95.low)}–${pct(fair.aggregate.wilson_95.high)}`,
      unit: "%",
    },
    { metric: "Top-3", savant: pct(full.aggregate.top3_rate), fair: pct(fair.aggregate.top3_rate), unit: "%" },
    { metric: "MRR", savant: full.aggregate.mrr.toFixed(3), fair: fair.aggregate.mrr.toFixed(3) },
    { metric: "Cases hit (of 12)", savant: String(full.aggregate.cases_with_any_hit), fair: String(fair.aggregate.cases_with_any_hit) },
  ];
  if (paired) {
    rows.push({ metric: "McNemar exact p", savant: formatP(paired.mcnemar_p), fair: `${paired.discordant_full_only}|${paired.discordant_fair_rag_only}` });
  }
  if (full.metrics.latency_s) {
    rows.push({ metric: "Median latency", savant: full.metrics.latency_s.median.toFixed(1), fair: fair.metrics.latency_s ? fair.metrics.latency_s.median.toFixed(1) : "—", unit: "s" });
  }
  return rows;
}
