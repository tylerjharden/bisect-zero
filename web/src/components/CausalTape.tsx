"use client";

import { motion, useReducedMotion } from "motion/react";
import { Slider } from "@/components/ui/slider";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { FRAMES, TAPE_HEIGHT, TAPE_WIDTH, frameBySha, frameCenter, type CutData, type TapeFrame } from "@/data/tape";
import { bisectZero, reduced, spring } from "@/motion";

function frameFill(frame: TapeFrame): { fill: string; stroke: string; text: string; dash?: string; weight: number } {
  if (frame.role === "origin") {
    return { fill: "var(--bz-accent-2)", stroke: "none", text: "var(--accent-ink)", weight: 700 };
  }
  if (frame.role === "invariant_break" || frame.role === "regression") {
    return { fill: "var(--accent)", stroke: "none", text: "var(--accent-ink)", weight: 700 };
  }
  if (frame.fairPick) {
    return { fill: "var(--surface-2)", stroke: "var(--fair)", text: "var(--fair)", dash: "3 3", weight: 500 };
  }
  return { fill: "var(--surface-2)", stroke: "var(--line-3)", text: "var(--text-4)", weight: 500 };
}

export function CausalTape({
  cuts,
  selected,
  showThread,
  settled,
  onSelect,
}: {
  cuts: CutData[];
  selected: number;
  showThread: boolean;
  settled: boolean;
  onSelect: (index: number) => void;
}) {
  const reduce = useReducedMotion();
  const frameVariants = reduce ? reduced(bisectZero.tapeFrame) : bisectZero.tapeFrame;
  const listVariants = reduce ? reduced(bisectZero.tapeFrames) : bisectZero.tapeFrames;
  const selectedFrame = FRAMES[selected] ?? FRAMES[38];
  const instant = Boolean(reduce) || settled;
  const brush = cuts.length > 0 ? cuts[cuts.length - 1] : null;
  const brushLo = brush ? frameCenter(frameBySha(brush.lo).i) : 0;
  const brushHi = brush ? frameCenter(frameBySha(brush.hi).i) : 0;

  return (
    <div className="tapebox">
      <div className="ladder-cap">
        <span className="idx" style={{ fontSize: 10 }}>Bisect ladder · {cuts.length} cuts</span>
        <span style={{ display: "flex", gap: 12 }}>
          <span className="kv"><b style={{ color: "var(--pass)" }}>●</b> good</span>
          <span className="kv"><b style={{ color: "var(--fail)" }}>●</b> bad</span>
          <span className="kv"><b style={{ color: "var(--text-1)" }}>┆</b> playhead</span>
        </span>
      </div>
      <div className="tape-scroll">
        <div className="tape-sheet">
        <svg className="tape" viewBox={`0 0 ${TAPE_WIDTH} ${TAPE_HEIGHT}`} role="img" aria-labelledby="tape-title">
          <title id="tape-title">Causal tape of 46 commits with {cuts.length} bisect cuts</title>
          <defs>
            <linearGradient id="tape-fade" x1="0" x2="1">
              <stop offset="0" stopColor="var(--bg)" stopOpacity="1" />
              <stop offset="0.04" stopColor="var(--bg)" stopOpacity="0" />
              <stop offset="0.96" stopColor="var(--bg)" stopOpacity="0" />
              <stop offset="1" stopColor="var(--bg)" stopOpacity="1" />
            </linearGradient>
          </defs>
          {cuts.map((cut) => {
            const y = 14 + cut.k * 13;
            const x1 = frameCenter(frameBySha(cut.lo).i);
            const x2 = frameCenter(frameBySha(cut.hi).i);
            const tested = frameCenter(frameBySha(cut.tested).i);
            return (
              <g key={cut.k}>
                <text x={6} y={y + 3.5} fontFamily="var(--font-mono)" fontSize={9} fill="var(--text-4)">{cut.k + 1}</text>
                <motion.g
                  initial={instant ? false : { scaleX: 0 }}
                  animate={{ scaleX: 1 }}
                  style={{ transformOrigin: `${(x1 + x2) / 2}px ${y}px`, transformBox: "fill-box" }}
                  transition={instant ? { duration: 0 } : { duration: 0.32, ease: [0.16, 1, 0.3, 1] }}
                >
                  <line x1={x1} y1={y} x2={x2} y2={y} stroke="var(--line-3)" />
                  <line x1={x1} y1={y - 3} x2={x1} y2={y + 3} stroke="var(--pass)" />
                  <line x1={x2} y1={y - 3} x2={x2} y2={y + 3} stroke="var(--fail)" />
                </motion.g>
                <motion.circle
                  cx={tested}
                  cy={y}
                  r={3.2}
                  fill={cut.good ? "var(--pass)" : "var(--fail)"}
                  initial={instant ? false : { scale: 0 }}
                  animate={{ scale: 1 }}
                  style={{ transformOrigin: `${tested}px ${y}px`, transformBox: "fill-box" }}
                  transition={instant ? { duration: 0 } : spring.snappy}
                />
              </g>
            );
          })}
          {cuts.at(-1) && !cuts.at(-1)?.good ? (
            <text x={frameCenter(frameBySha(cuts.at(-1)!.tested).i) + 10} y={14 + (cuts.at(-1)!.k) * 13 + 3.5} fontFamily="var(--font-mono)" fontSize={9.5} fontWeight={700} fill="var(--fail)" letterSpacing="0.06em">FIRST BAD</text>
          ) : null}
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
          <motion.g variants={listVariants} initial={instant ? "show" : "hidden"} animate="show">
            {FRAMES.map((frame) => {
              const paint = frameFill(frame);
              const x = 20 + frame.i * 29;
              return (
                <motion.g key={frame.sha} variants={frameVariants} style={{ transformOrigin: `${x + 10.5}px 198px` }}>
                  <rect x={x} y={166} width={21} height={64} rx={2} fill={paint.fill} stroke={paint.stroke} strokeDasharray={paint.dash} />
                  <text transform={`translate(${x + 14} 198) rotate(-90)`} textAnchor="middle" fontFamily="var(--font-mono)" fontSize={8.5} fontWeight={paint.weight} fill={paint.text}>{frame.sha}</text>
                </motion.g>
              );
            })}
          </motion.g>
          {showThread ? (
            <g>
              <motion.path
                d="M291.5 166 C291.5 118, 639.5 118, 639.5 166 M639.5 166 C639.5 108, 1132.5 108, 1132.5 166"
                fill="none"
                stroke="var(--accent)"
                strokeWidth={2}
                initial={instant ? false : { pathLength: 0, opacity: 0 }}
                animate={{ pathLength: 1, opacity: 1 }}
                transition={instant ? { duration: 0 } : { duration: 0.9, ease: [0.16, 1, 0.3, 1] }}
              />
              <rect x={439.5} y={122} width={52} height={16} rx={8} fill="var(--ink)" stroke="var(--accent-line)" />
              <text x={465.5} y={133.5} textAnchor="middle" fontFamily="var(--font-mono)" fontSize={9} fontWeight={700} fill="var(--accent)" letterSpacing="0.08em">HOP 1</text>
              <rect x={860} y={114} width={52} height={16} rx={8} fill="var(--ink)" stroke="var(--accent-line)" />
              <text x={886} y={125.5} textAnchor="middle" fontFamily="var(--font-mono)" fontSize={9} fontWeight={700} fill="var(--accent)" letterSpacing="0.08em">HOP 2</text>
              <rect x={277} y={162} width={29} height={72} rx={4} fill="none" stroke="var(--bz-accent-2)" opacity={0.7} />
              <rect x={1118} y={162} width={29} height={72} rx={4} fill="none" stroke="var(--accent)" strokeWidth={1.5} />
            </g>
          ) : null}
          <rect x={0} y={148} width={TAPE_WIDTH} height={98} fill="url(#tape-fade)" pointerEvents="none" />
          {FRAMES.map((frame) => {
            const x = frameCenter(frame.i);
            const major = frame.i % 5 === 0;
            return <line key={frame.sha} x1={x} y1={252} x2={x} y2={major ? 260 : 256} stroke={major ? "var(--text-4)" : "var(--line-3)"} />;
          })}
          {brush ? (
            <g aria-hidden="true">
              <line x1={brushLo} y1={263} x2={brushHi} y2={263} stroke="var(--accent)" strokeWidth={2} />
              <line x1={brushLo} y1={259} x2={brushLo} y2={267} stroke="var(--pass)" strokeWidth={2} />
              <line x1={brushHi} y1={259} x2={brushHi} y2={267} stroke="var(--fail)" strokeWidth={2} />
            </g>
          ) : null}
          <g fontFamily="var(--font-mono)" fontSize={10} fill="var(--text-3)">
            <text x={24.5} y={276}><tspan fill="var(--pass)" fontWeight={700}>GOOD</tspan> v2.3.0 · 03-02</text>
            <text x={610.5} y={276} textAnchor="middle">v2.4.0-rc1 · 03-09</text>
            <text x={1341.5} y={276} textAnchor="end">03-15 · HEAD <tspan fill="var(--fail)" fontWeight={700}>BAD</tspan></text>
            <text x={291.5} y={292} textAnchor="middle" fill="var(--bz-accent-2)" fontWeight={700} letterSpacing="0.06em">ORIGIN</text>
            <text x={639.5} y={292} textAnchor="middle" fill="var(--accent)" fontWeight={700} letterSpacing="0.06em">INVARIANT BREAK</text>
            <text x={900.5} y={292} textAnchor="middle" fill="var(--fair)">Fair RAG pick ✕</text>
          </g>
          <motion.g animate={{ x: frameCenter(selected) }} transition={instant ? { duration: 0 } : spring.layout}>
            <line x1={0} y1={96} x2={0} y2={250} stroke="var(--text-1)" strokeWidth={1} strokeDasharray="2 3" opacity={0.7} />
            <rect x={-40} y={279} width={80} height={18} rx={4} fill="var(--accent)" />
            <text x={0} y={291.5} textAnchor="middle" fontFamily="var(--font-mono)" fontSize={10} fontWeight={700} fill="var(--accent-ink)">▲ {selectedFrame.sha}</text>
          </motion.g>
        </svg>
        {FRAMES.map((frame) => (
          <Tooltip key={frame.sha}>
            <TooltipTrigger asChild>
              <button
                type="button"
                className="frame-hit"
                style={{ left: `${((20 + frame.i * 29) / TAPE_WIDTH) * 100}%`, width: `${(21 / TAPE_WIDTH) * 100}%` }}
                aria-label={`Commit ${frame.sha}${frame.role ? `, ${frame.role.replaceAll("_", " ")}` : ""}`}
                aria-pressed={frame.i === selected}
                onClick={() => onSelect(frame.i)}
              />
            </TooltipTrigger>
            <TooltipContent>{frame.sha} · {frame.date}</TooltipContent>
          </Tooltip>
        ))}
        </div>
      </div>
      <Slider
        className="tape-slider"
        min={0}
        max={FRAMES.length - 1}
        step={1}
        value={[selected]}
        onValueChange={(value) => {
          const next = value[0];
          if (typeof next === "number") {
            onSelect(next);
          }
        }}
        aria-label="Scrub the causal tape"
      />
      <div className="sr-only">
      <table>
        <caption>Commits on the causal tape{brush ? `. Compare pair ${brush.lo} to ${brush.hi}` : ""}</caption>
        <thead><tr><th>Index</th><th>SHA</th><th>Role</th></tr></thead>
        <tbody>
          {FRAMES.map((frame) => (
            <tr key={frame.sha}>
              <td>{frame.i}</td>
              <td>{frame.sha}</td>
              <td>{frame.role ?? (frame.fairPick ? "fair pick" : "decoy")}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
    </div>
  );
}
