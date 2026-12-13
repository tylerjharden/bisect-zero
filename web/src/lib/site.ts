export type SiteDocument = {
  schema_version: 1;
  dataset_id: string | null;
  source: "fixture" | "live";
  arms: { full: unknown; fair_rag: unknown };
  paired: unknown;
};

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
