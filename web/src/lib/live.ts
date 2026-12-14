import benchmark from "@/data/benchmark.json";
import calls from "@/data/calls.json";
import { liveArms, liveLedgerRows, readSite, type LedgerRow } from "@/lib/site";

type ArmRun = { run_index: number; top1: boolean; ranked_shas: string[] };

type ArmCase = {
  case_id: string;
  repo: string;
  culprit_sha: string;
  boundary_sha: string;
  runs: ArmRun[];
};

type PerCase = {
  id: string;
  repo: string;
  culprit_sha: string;
  window_commits: number;
  input_tokens_cl100k: number;
  fair_culprit_rank: number;
  full: { top1_hits: number; runs: number };
  fair_rag: { top1_hits: number; runs: number };
};

export type RankedRun = { runIndex: number; top1: boolean; ranked: string[]; latencyS: number | null };

export type LiveCase = {
  id: string;
  repo: string;
  culprit: string;
  boundary: string;
  commits: number;
  cl100k: number;
  promptTokens: number;
  fairRank: number;
  fullHits: number;
  fairHits: number;
  trialRuns: number;
  fullRuns: RankedRun[];
  fairRuns: RankedRun[];
};

export type ContextStats = { min: number; max: number; median: number };

const promptTokens = calls.prompt_tokens as Record<string, number>;
const latencyS = calls.latency_s as Record<string, number[]>;

export function median(values: readonly number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  if (sorted.length % 2 === 0) {
    return (sorted[mid - 1] + sorted[mid]) / 2;
  }
  return sorted[mid];
}

export function contextStats(perCase: Record<string, number>): ContextStats {
  const values = Object.values(perCase);
  if (values.length === 0) {
    throw new Error("no per-case context tokens");
  }
  return { min: Math.min(...values), max: Math.max(...values), median: median(values) };
}

export function millions(tokens: number): string {
  return (tokens / 1_000_000).toFixed(3);
}

export function grouped(tokens: number): string {
  return Math.round(tokens).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}

function asArmCases(value: unknown): ArmCase[] {
  if (value === null || typeof value !== "object" || !("cases" in value)) {
    throw new Error("arm is missing cases");
  }
  const cases = (value as { cases: unknown }).cases;
  if (!Array.isArray(cases)) {
    throw new Error("arm cases must be a list");
  }
  return cases as ArmCase[];
}

function rankedRuns(runs: ArmRun[], latencies: number[] | undefined): RankedRun[] {
  return runs.map((run) => ({
    runIndex: run.run_index,
    top1: run.top1,
    ranked: run.ranked_shas,
    latencyS: latencies?.[run.run_index] ?? null,
  }));
}

export function liveCases(document: unknown, tokens: Record<string, number>, latencies: Record<string, number[]>): LiveCase[] {
  if (document === null || typeof document !== "object") {
    throw new Error("benchmark document must be an object");
  }
  const record = document as { arms?: { full?: unknown; fair_rag?: unknown }; per_case?: unknown };
  const full = asArmCases(record.arms?.full);
  const fair = asArmCases(record.arms?.fair_rag);
  const perCase = record.per_case;
  if (!Array.isArray(perCase)) {
    throw new Error("per_case must be a list");
  }
  const fullById = new Map(full.map((item) => [item.case_id, item]));
  const fairById = new Map(fair.map((item) => [item.case_id, item]));
  return (perCase as PerCase[]).map((item) => {
    const fullCase = fullById.get(item.id);
    const fairCase = fairById.get(item.id);
    const prompt = tokens[item.id];
    if (!fullCase || !fairCase || prompt === undefined) {
      throw new Error(`case ${item.id} is missing an arm or a prompt-token record`);
    }
    if (fullCase.culprit_sha !== item.culprit_sha || fairCase.culprit_sha !== item.culprit_sha) {
      throw new Error(`case ${item.id} culprit disagrees across arms`);
    }
    return {
      id: item.id,
      repo: item.repo,
      culprit: item.culprit_sha,
      boundary: fullCase.boundary_sha,
      commits: item.window_commits,
      cl100k: item.input_tokens_cl100k,
      promptTokens: prompt,
      fairRank: item.fair_culprit_rank,
      fullHits: item.full.top1_hits,
      fairHits: item.fair_rag.top1_hits,
      trialRuns: item.full.runs,
      fullRuns: rankedRuns(fullCase.runs, latencies[item.id]),
      fairRuns: rankedRuns(fairCase.runs, undefined),
    };
  });
}

const site = readSite(benchmark);
const loadedArms = liveArms(site);
if (!loadedArms) {
  throw new Error("benchmark summary is not a live scorecard");
}
const arms = loadedArms;

function requireRows(): LedgerRow[] {
  const next = liveLedgerRows(site);
  if (!next) {
    throw new Error("benchmark summary is not a live scorecard");
  }
  return next;
}

const rows = requireRows();

export const CASES = liveCases(benchmark, promptTokens, latencyS);
export const CONTEXT = contextStats(promptTokens);
export const FULL_HITS = arms.full.aggregate.top1_hits;
export const FAIR_HITS = arms.fair.aggregate.top1_hits;
export const TRIALS = arms.full.aggregate.trial_count;

export function contextNote(stats: ContextStats): string {
  return `${grouped(stats.min)} min, ${grouped(stats.median)} median, ${grouped(stats.max)} max prompt tokens. Fair RAG makes no model call.`;
}

export function scorecardRows(): LedgerRow[] {
  const tokenRow: LedgerRow = {
    metric: "Context tokens / case",
    savant: `${millions(CONTEXT.min)}–${millions(CONTEXT.max)}`,
    fair: "0",
    unit: "M",
  };
  return [rows[0], tokenRow, ...rows.slice(1)];
}

export function shortSha(sha: string): string {
  return sha.slice(0, 7);
}
