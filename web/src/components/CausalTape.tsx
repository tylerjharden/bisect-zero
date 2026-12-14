"use client";

import { motion, useReducedMotion } from "motion/react";
import { Slider } from "@/components/ui/slider";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { shortSha } from "@/lib/live";
import { spring } from "@/motion";

const TAPE_WIDTH = 1384;
const TAPE_HEIGHT = 300;

function rankX(index: number, count: number): number {
  if (count <= 1) {
    return TAPE_WIDTH / 2;
  }
  return 48 + (index * (TAPE_WIDTH - 96)) / (count - 1);
}

export function CausalTape({
  commits,
  boundary,
  culprit,
  ranked,
  selected,
  onSelect,
}: {
  commits: number;
  boundary: string;
  culprit: string;
  ranked: string[];
  selected: number;
  onSelect: (index: number) => void;
}) {
  const reduce = useReducedMotion();
  const instant = Boolean(reduce);
  const count = ranked.length;
  const index = count === 0 ? 0 : Math.min(selected, count - 1);
  const active = ranked[index] ?? null;
  const playX = rankX(index, Math.max(count, 1));

  return (
    <div className="tapebox">
      <div className="ladder-cap">
        <span className="idx" style={{ fontSize: 10 }}>History window · {commits.toLocaleString("en-US")} commits</span>
        <span style={{ display: "flex", gap: 12 }}>
          <span className="kv"><b style={{ color: "var(--pass)" }}>●</b> culprit</span>
          <span className="kv"><b style={{ color: "var(--fail)" }}>●</b> miss</span>
          <span className="kv"><b style={{ color: "var(--text-1)" }}>┆</b> rank</span>
        </span>
      </div>
      <div className="tape-scroll">
        <div className="tape-sheet">
          <svg className="tape" viewBox={`0 0 ${TAPE_WIDTH} ${TAPE_HEIGHT}`} role="img" aria-labelledby="tape-title">
            <title id="tape-title">History window of {commits} commits. Culprit {shortSha(culprit)}. Head {shortSha(boundary)}.</title>
            <rect x={0} y={148} width={TAPE_WIDTH} height={98} fill="var(--ink)" stroke="var(--rule)" />
            {Array.from({ length: 93 }, (_, hole) => {
              const x = 24 + hole * 14.5;
              return (
                <g key={hole} aria-hidden="true">
                  <rect x={x} y={153} width={7} height={6} rx={1.5} fill="var(--surface-3)" />
                  <rect x={x} y={237} width={7} height={6} rx={1.5} fill="var(--surface-3)" />
                </g>
              );
            })}
            <line x1={48} y1={198} x2={TAPE_WIDTH - 48} y2={198} stroke="var(--line-3)" />
            {ranked.map((sha, rank) => {
              const x = rankX(rank, count);
              const hit = sha === culprit;
              return (
                <g key={`${rank}-${sha}`}>
                  <rect x={x - 10.5} y={166} width={21} height={64} rx={2} fill={hit ? "var(--accent)" : "var(--surface-2)"} stroke={hit ? "none" : "var(--line-3)"} />
                  <text transform={`translate(${x + 3} 198) rotate(-90)`} textAnchor="middle" fontFamily="var(--font-mono)" fontSize={8.5} fontWeight={hit ? 700 : 500} fill={hit ? "var(--accent-ink)" : "var(--text-2)"}>{shortSha(sha)}</text>
                </g>
              );
            })}
            <g fontFamily="var(--font-mono)" fontSize={10} fill="var(--text-3)">
              <text x={48} y={276}>oldest</text>
              <text x={TAPE_WIDTH / 2} y={276} textAnchor="middle">{commits.toLocaleString("en-US")} commits · ranking, not window order</text>
              <text x={TAPE_WIDTH - 48} y={276} textAnchor="end">head {shortSha(boundary)}</text>
              <text x={48} y={292} fill="var(--pass)" fontWeight={700}>CULPRIT {shortSha(culprit)}</text>
            </g>
            {active ? (
              <motion.g animate={{ x: playX }} transition={instant ? { duration: 0 } : spring.layout}>
                <line x1={0} y1={96} x2={0} y2={160} stroke="var(--text-1)" strokeWidth={1} strokeDasharray="2 3" opacity={0.7} />
                <rect x={-46} y={78} width={92} height={18} rx={4} fill={active === culprit ? "var(--accent)" : "var(--fail)"} />
                <text x={0} y={90.5} textAnchor="middle" fontFamily="var(--font-mono)" fontSize={10} fontWeight={700} fill="var(--accent-ink)">▲ {shortSha(active)}</text>
              </motion.g>
            ) : null}
          </svg>
          {ranked.map((sha, rank) => {
            const x = rankX(rank, count);
            return (
              <Tooltip key={`${rank}-${sha}`}>
                <TooltipTrigger asChild>
                  <button
                    type="button"
                    className="frame-hit"
                    style={{ left: `${((x - 10.5) / TAPE_WIDTH) * 100}%`, width: `${(21 / TAPE_WIDTH) * 100}%` }}
                    aria-label={`Rank ${rank + 1} ${sha}${sha === culprit ? ", culprit" : ""}`}
                    aria-pressed={rank === index}
                    onClick={() => onSelect(rank)}
                  />
                </TooltipTrigger>
                <TooltipContent>rank {rank + 1} · {sha}</TooltipContent>
              </Tooltip>
            );
          })}
        </div>
      </div>
      <Slider
        className="tape-slider"
        min={0}
        max={Math.max(count - 1, 0)}
        step={1}
        value={[index]}
        onValueChange={(value) => {
          const next = value[0];
          if (typeof next === "number") {
            onSelect(next);
          }
        }}
        aria-label="Scrub the model ranking"
        disabled={count === 0}
      />
      <div className="sr-only">
        <table>
          <caption>Model ranking for a window of {commits} commits. Culprit {culprit}. Head {boundary}.</caption>
          <thead><tr><th>Rank</th><th>SHA</th><th>Culprit</th></tr></thead>
          <tbody>
            {ranked.map((sha, rank) => (
              <tr key={`${rank}-${sha}`}>
                <td>{rank + 1}</td>
                <td>{sha}</td>
                <td>{sha === culprit ? "yes" : "no"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
