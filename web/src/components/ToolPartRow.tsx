"use client";

import type { ReactNode } from "react";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Spinner } from "@/components/ui/spinner";
import type { BisectMessage } from "@/data/tape";
import { toolState, type ToolState } from "@/motion";

type Part = BisectMessage["parts"][number];

function rowState(part: Part): ToolState | null {
  if (part.type === "text") {
    return part.state === "streaming" ? "input-streaming" : "output-available";
  }
  if (!("state" in part) || typeof part.state !== "string") {
    return null;
  }
  if (part.state === "input-streaming" || part.state === "input-available" || part.state === "output-available" || part.state === "output-error") {
    return part.state;
  }
  return null;
}

function summary(part: Part): ReactNode {
  switch (part.type) {
    case "tool-read_file":
      return <><code>invoice_totals.spec.ts:41</code> asserts <code>1043.10 != 1043.09</code></>;
    case "tool-grep":
      return <><code>{part.input?.pattern}</code> · {part.state === "output-available" ? `${part.output.hits} hits in 3 modules` : "searching"}</>;
    case "tool-hypothesis":
      return <>{part.input?.claim}</>;
    case "tool-run_tests":
      return <>at <code>{part.input?.sha}</code> · {part.state === "output-error" ? part.errorText : "spec"}</>;
    case "tool-revert":
      return <><code>{part.input?.sha}</code> on HEAD · spec green {part.state === "output-available" ? `${part.output.green}/${part.output.of}` : "…"}</>;
    case "tool-git_bisect":
      return <><code>{part.input?.cmd}</code> · cut {part.state === "output-available" ? part.output.cuts.length : 6}/6</>;
    case "text":
      return part.state === "streaming" ? <><span className="shimmer">{part.text}</span><span className="caret" aria-hidden="true" /></> : part.text;
    default:
      return null;
  }
}

function nameOf(part: Part): string {
  if (part.type === "text") {
    return "text";
  }
  if (part.type === "data-cut") {
    return "data-cut";
  }
  return part.type.slice("tool-".length);
}

export function ToolPartRow({ part }: { part: Part }) {
  const state = rowState(part);
  if (!state) {
    return null;
  }
  const visual = toolState[state];
  const iconClass = state === "output-available" ? "ok" : state === "output-error" ? "err" : state === "input-available" ? "run" : "str";
  const detail = part.type.startsWith("tool-") ? JSON.stringify({ input: "input" in part ? part.input : undefined, output: "output" in part ? part.output : undefined, errorText: "errorText" in part ? part.errorText : undefined }, null, 2) : null;
  return (
    <Collapsible>
      <CollapsibleTrigger className={state === "output-error" ? "part is-error" : "part"} aria-label={`${nameOf(part)} ${visual.label}`}>
        <span className={`ic ${iconClass}`} aria-hidden="true">
          {visual.icon === "check" ? "✓" : visual.icon === "x" ? "✕" : visual.icon === "spinner" ? <Spinner className="size-3" /> : null}
        </span>
        <span className="tn">{nameOf(part)}</span>
        <span className="tx">{summary(part)}</span>
        <span className={`sx ${iconClass}`}>{visual.label}</span>
      </CollapsibleTrigger>
      {detail ? <CollapsibleContent className="part-json">{detail}</CollapsibleContent> : null}
    </Collapsible>
  );
}

export function isTracePart(part: Part): boolean {
  return part.type !== "data-cut";
}
