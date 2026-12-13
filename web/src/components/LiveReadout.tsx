"use client";

import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Spinner } from "@/components/ui/spinner";
import { formatElapsed, formatTokens } from "@/data/tape";

type Status = "streaming" | "ready" | "error";

export function LiveReadout({
  status,
  step,
  steps,
  tokens,
  elapsedMs,
  showProgress,
  sample,
}: {
  status: Status;
  step: number;
  steps: number;
  tokens: number;
  elapsedMs: number;
  showProgress: boolean;
  sample?: boolean;
}) {
  const label = status === "ready" ? "COMPLETE" : status === "error" ? "ERROR" : "STREAMING";
  return (
    <div className="readout">
      <div className="live" data-status={status}>
        {status === "error" ? <Spinner className="size-3.5" /> : <span className="pulse" aria-hidden="true" />}
        {sample ? <span className="sfx">sample fixture</span> : null}
        <Badge variant="outline" className="st">{label}</Badge>
        <span className="kv">step <b>{step}/{steps}</b></span>
        <span className="kv"><b>{formatTokens(tokens)}</b> tok</span>
        <span className="kv"><b>{formatElapsed(elapsedMs)}</b></span>
      </div>
      {showProgress ? <Progress value={(step / steps) * 100} className="live-progress" aria-label="Trace progress" /> : null}
    </div>
  );
}
