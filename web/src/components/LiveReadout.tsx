"use client";

import { Badge } from "@/components/ui/badge";
import { millions } from "@/lib/live";

export function LiveReadout({
  hit,
  fair,
  tokens,
  latencyS,
}: {
  hit: boolean | null;
  fair: boolean;
  tokens: number;
  latencyS: number | null;
}) {
  const label = fair ? "LOCAL" : hit ? "HIT" : "MISS";
  return (
    <div className="readout">
      <div className="live" data-status={hit ? "ready" : "error"}>
        <span className="pulse" aria-hidden="true" />
        <Badge variant="outline" className="st">{label}</Badge>
        <span className="kv"><b>{fair ? "0" : millions(tokens)}M</b> tok</span>
        <span className="kv"><b>{latencyS === null ? "local" : `${latencyS.toFixed(1)}s`}</b></span>
      </div>
    </div>
  );
}
