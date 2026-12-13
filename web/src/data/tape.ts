import type { UIMessage } from "ai";

export const TAPE_WIDTH = 1384;
export const TAPE_HEIGHT = 300;

export type FrameRole = "origin" | "invariant_break" | "regression";

export type TapeFrame = {
  sha: string;
  i: number;
  role?: FrameRole;
  fairPick?: boolean;
  date: string;
};

export type CutData = {
  k: number;
  lo: string;
  hi: string;
  tested: string;
  good: boolean;
};

export type BisectMeta = {
  runId: string;
  run: 1 | 2 | 3;
  system: "savant" | "fair_rag_rr";
  step: number;
  steps: number;
  tokens: number;
  elapsedMs: number;
  source: "live" | "fixture";
};

export type BisectData = {
  cut: CutData;
};

export type BisectTools = {
  read_file: { input: { path: string; line?: number }; output: { excerpt: string } };
  grep: { input: { pattern: string; scope: string[] }; output: { hits: number } };
  hypothesis: { input: { claim: string; refs: string[] }; output: { confidence: number } };
  run_tests: { input: { sha: string; spec: string }; output: { passed: number; of: number } };
  revert: { input: { sha: string }; output: { green: number; of: number } };
  git_bisect: {
    input: { good: string; bad: string; cmd: string };
    output: { firstBad: string; cuts: CutData[] };
  };
};

export type BisectMessage = UIMessage<BisectMeta, BisectData, BisectTools>;

const DATES = ["03-02", "03-04", "03-06", "03-08", "03-09", "03-11", "03-13", "03-14", "03-15"] as const;

export const FRAMES: TapeFrame[] = [
  { sha: "a91c0e2", i: 0, date: DATES[0] },
  { sha: "3be7d10", i: 1, date: DATES[0] },
  { sha: "77f02aa", i: 2, date: DATES[1] },
  { sha: "c4d9e51", i: 3, date: DATES[1] },
  { sha: "0e3a8b7", i: 4, date: DATES[1] },
  { sha: "5f61c2d", i: 5, date: DATES[2] },
  { sha: "9ab0e43", i: 6, date: DATES[2] },
  { sha: "1c7d5f0", i: 7, date: DATES[2] },
  { sha: "e28b6a9", i: 8, date: DATES[3] },
  { sha: "4b71d0e", i: 9, role: "origin", date: DATES[0] },
  { sha: "6d0f1b3", i: 10, date: DATES[3] },
  { sha: "b3a9c72", i: 11, date: DATES[3] },
  { sha: "08e5d44", i: 12, date: DATES[4] },
  { sha: "f71a2c6", i: 13, date: DATES[4] },
  { sha: "2c9e0b8", i: 14, date: DATES[4] },
  { sha: "d5b8a31", i: 15, date: DATES[4] },
  { sha: "7e4f9c0", i: 16, date: DATES[4] },
  { sha: "a0c3e67", i: 17, date: DATES[5] },
  { sha: "39d1b85", i: 18, date: DATES[5] },
  { sha: "c6f2a04", i: 19, date: DATES[5] },
  { sha: "8b07e19", i: 20, date: DATES[5] },
  { sha: "c28e9a4", i: 21, role: "invariant_break", date: DATES[4] },
  { sha: "5a9d3f2", i: 22, date: DATES[5] },
  { sha: "e1c4b70", i: 23, date: DATES[5] },
  { sha: "70b2d8e", i: 24, date: DATES[6] },
  { sha: "96e0f3a", i: 25, date: DATES[6] },
  { sha: "2f8a1c5", i: 26, date: DATES[6] },
  { sha: "bd36e09", i: 27, date: DATES[6] },
  { sha: "4e7c2a1", i: 28, date: DATES[6] },
  { sha: "13f9b6d", i: 29, date: DATES[7] },
  { sha: "71be0f4", i: 30, fairPick: true, date: DATES[7] },
  { sha: "c8a5e32", i: 31, date: DATES[7] },
  { sha: "0d4f7b9", i: 32, date: DATES[7] },
  { sha: "a6e1c08", i: 33, date: DATES[7] },
  { sha: "5d9b2f3", i: 34, date: DATES[7] },
  { sha: "e3a70c6", i: 35, date: DATES[8] },
  { sha: "27c8d1e", i: 36, date: DATES[8] },
  { sha: "5d0c7aa", i: 37, date: DATES[7] },
  { sha: "9f3a2c1", i: 38, role: "regression", date: DATES[7] },
  { sha: "b0e6a45", i: 39, date: DATES[8] },
  { sha: "6c1f8d2", i: 40, date: DATES[8] },
  { sha: "f4d3b07", i: 41, date: DATES[8] },
  { sha: "83a9e5c", i: 42, date: DATES[8] },
  { sha: "1e5b0f6", i: 43, date: DATES[8] },
  { sha: "d7c2a98", i: 44, date: DATES[8] },
  { sha: "4a0f6e3", i: 45, date: DATES[8] },
];

export function frameCenter(index: number): number {
  return 30.5 + index * 29;
}

export function frameBySha(sha: string): TapeFrame {
  const frame = FRAMES.find((item) => item.sha === sha);
  if (!frame) {
    throw new Error(`unknown tape frame ${sha}`);
  }
  return frame;
}

export const SAVANT_CUTS: CutData[] = [
  { k: 0, lo: "a91c0e2", hi: "4a0f6e3", tested: "5a9d3f2", good: true },
  { k: 1, lo: "5a9d3f2", hi: "4a0f6e3", tested: "a6e1c08", good: true },
  { k: 2, lo: "a6e1c08", hi: "4a0f6e3", tested: "b0e6a45", good: false },
  { k: 3, lo: "a6e1c08", hi: "b0e6a45", tested: "27c8d1e", good: true },
  { k: 4, lo: "27c8d1e", hi: "b0e6a45", tested: "5d0c7aa", good: true },
  { k: 5, lo: "5d0c7aa", hi: "b0e6a45", tested: "9f3a2c1", good: false },
];

export const FAIR_CUTS: CutData[] = [
  { k: 0, lo: "a91c0e2", hi: "4a0f6e3", tested: "5a9d3f2", good: true },
  { k: 1, lo: "5a9d3f2", hi: "4a0f6e3", tested: "71be0f4", good: false },
];

function cutPart(cut: CutData): BisectMessage["parts"][number] {
  return { type: "data-cut", data: cut };
}

const readFile = {
  type: "tool-read_file" as const,
  toolCallId: "read-file",
  state: "output-available" as const,
  input: { path: "invoice_totals.spec.ts", line: 41 },
  output: { excerpt: "1043.10 != 1043.09" },
};

const grep = {
  type: "tool-grep" as const,
  toolCallId: "grep",
  state: "output-available" as const,
  input: { pattern: "roundHalfEven|scaleFor", scope: ["src/billing", "src/money", "test"] },
  output: { hits: 14 },
};

const hypothesis = {
  type: "tool-hypothesis" as const,
  toolCallId: "hypothesis",
  state: "output-available" as const,
  input: { claim: "Cache key omits currency, set by 4b71d0e", refs: ["4b71d0e"] },
  output: { confidence: 0.86 },
};

const runTestsError = {
  type: "tool-run_tests" as const,
  toolCallId: "run-tests",
  state: "output-error" as const,
  input: { sha: "5d0c7aa", spec: "invoice_totals.spec.ts" },
  errorText: "runner timeout, retried",
};

const revert = {
  type: "tool-revert" as const,
  toolCallId: "revert",
  state: "output-available" as const,
  input: { sha: "c28e9a4" },
  output: { green: 3, of: 3 },
};

const bisectRunning = {
  type: "tool-git_bisect" as const,
  toolCallId: "git-bisect",
  state: "input-available" as const,
  input: { good: "v2.3.0", bad: "HEAD", cmd: "bisect run npm test -- totals" },
};

const bisectDone = {
  type: "tool-git_bisect" as const,
  toolCallId: "git-bisect",
  state: "output-available" as const,
  input: { good: "v2.3.0", bad: "HEAD", cmd: "bisect run npm test -- totals" },
  output: { firstBad: "9f3a2c1", cuts: SAVANT_CUTS },
};

const streamingText = {
  type: "text" as const,
  text: "First bad: 9f3a2c1 reads the tenant scale",
  state: "streaming" as const,
};

const doneText = {
  type: "text" as const,
  text: "First bad: 9f3a2c1 reads the tenant scale",
  state: "done" as const,
};

export const RUNS = {
  "1": {
    id: "1",
    label: "RUN 1",
    status: "ready",
    playhead: "9f3a2c1",
    message: {
      id: "run-1",
      role: "assistant",
      metadata: {
        runId: "fixture-run-1",
        run: 1,
        system: "savant",
        step: 23,
        steps: 23,
        tokens: 40800,
        elapsedMs: 14200,
        source: "fixture",
      },
      parts: [readFile, grep, hypothesis, runTestsError, revert, ...SAVANT_CUTS.map(cutPart), bisectDone, doneText],
    },
  },
  "2": {
    id: "2",
    label: "RUN 2",
    status: "streaming",
    playhead: "9f3a2c1",
    message: {
      id: "run-2",
      role: "assistant",
      metadata: {
        runId: "fixture-run-2",
        run: 2,
        system: "savant",
        step: 17,
        steps: 23,
        tokens: 41200,
        elapsedMs: 11300,
        source: "fixture",
      },
      parts: [readFile, grep, hypothesis, runTestsError, revert, ...SAVANT_CUTS.map(cutPart), bisectRunning, streamingText],
    },
  },
  "3": {
    id: "3",
    label: "RUN 3",
    status: "ready",
    playhead: "9f3a2c1",
    message: {
      id: "run-3",
      role: "assistant",
      metadata: {
        runId: "fixture-run-3",
        run: 3,
        system: "savant",
        step: 23,
        steps: 23,
        tokens: 42100,
        elapsedMs: 15100,
        source: "fixture",
      },
      parts: [readFile, grep, hypothesis, runTestsError, revert, ...SAVANT_CUTS.map(cutPart), bisectDone, doneText],
    },
  },
  fair: {
    id: "fair",
    label: "FAIR RAG",
    status: "ready",
    playhead: "71be0f4",
    message: {
      id: "run-fair",
      role: "assistant",
      metadata: {
        runId: "fixture-fair",
        run: 1,
        system: "fair_rag_rr",
        step: 8,
        steps: 8,
        tokens: 6400,
        elapsedMs: 9800,
        source: "fixture",
      },
      parts: [
        grep,
        {
          type: "tool-hypothesis" as const,
          toolCallId: "fair-hypothesis",
          state: "output-available" as const,
          input: { claim: "Nearest chunk is 71be0f4", refs: ["71be0f4"] },
          output: { confidence: 0.41 },
        },
        ...FAIR_CUTS.map(cutPart),
        {
          type: "text" as const,
          text: "Fair RAG stops on 71be0f4",
          state: "done" as const,
        },
      ],
    },
  },
} as const satisfies Record<string, { id: string; label: string; status: "streaming" | "ready"; playhead: string; message: BisectMessage }>;

export type RunId = keyof typeof RUNS;

export const CASES = [
  { id: "01", repo: "fixture/httpx" },
  { id: "02", repo: "fixture/parser" },
  { id: "03", repo: "fixture/ledgerd" },
  { id: "04", repo: "fixture/queue" },
  { id: "05", repo: "fixture/auth" },
  { id: "06", repo: "fixture/cache" },
  { id: "07", repo: "fixture/mail" },
  { id: "08", repo: "fixture/jobs" },
  { id: "09", repo: "fixture/metrics" },
  { id: "10", repo: "fixture/search" },
  { id: "11", repo: "fixture/files" },
  { id: "12", repo: "fixture/hooks" },
] as const;

export function formatTokens(tokens: number): string {
  return `${(tokens / 1000).toFixed(1)}k`;
}

export function formatElapsed(elapsedMs: number): string {
  const total = elapsedMs / 1000;
  const minutes = Math.floor(total / 60);
  const seconds = (total - minutes * 60).toFixed(1).padStart(4, "0");
  return `${String(minutes).padStart(2, "0")}:${seconds}`;
}
