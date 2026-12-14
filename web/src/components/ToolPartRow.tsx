"use client";

import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { shortSha } from "@/lib/live";

export function RankRow({ rank, sha, culprit }: { rank: number; sha: string; culprit: string }) {
  const hit = sha === culprit;
  const topMiss = rank === 0 && !hit;
  return (
    <Collapsible>
      <CollapsibleTrigger className={topMiss ? "part is-error" : "part"} aria-label={`rank ${rank + 1} ${sha}`}>
        <span className={`ic ${hit ? "ok" : "err"}`} aria-hidden="true">{hit ? "✓" : "✕"}</span>
        <span className="tn">rank {rank + 1}</span>
        <span className="tx"><code>{shortSha(sha)}</code> {hit ? "is the culprit" : "is not the culprit"}</span>
        <span className={`sx ${hit ? "ok" : "err"}`}>{hit ? "hit" : "miss"}</span>
      </CollapsibleTrigger>
      <CollapsibleContent className="part-json">{sha}</CollapsibleContent>
    </Collapsible>
  );
}
