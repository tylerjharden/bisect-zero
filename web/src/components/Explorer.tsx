"use client";

import { useEffect, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useSearchParams } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { HoverCard, HoverCardContent, HoverCardTrigger } from "@/components/ui/hover-card";
import { Kbd } from "@/components/ui/kbd";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { CausalTape } from "@/components/CausalTape";
import { LiveReadout } from "@/components/LiveReadout";
import { RankRow } from "@/components/ToolPartRow";
import {
  CASES,
  CONTEXT,
  FAIR_HITS,
  FULL_HITS,
  TRIALS,
  contextNote,
  grouped,
  scorecardRows,
  shortSha,
  type LiveCase,
  type RankedRun,
} from "@/lib/live";
import { fadeUp, reduced } from "@/motion";

const RUNS = ["0", "1", "2", "fair"] as const;
type RunId = (typeof RUNS)[number];

function isRunId(value: string): value is RunId {
  return value === "0" || value === "1" || value === "2" || value === "fair";
}

function activeRun(item: LiveCase, run: RunId): RankedRun | null {
  if (run === "fair") {
    return item.fairRuns[0] ?? null;
  }
  return item.fullRuns.find((entry) => entry.runIndex === Number(run)) ?? null;
}

function useWide(): boolean {
  const [wide, setWide] = useState(true);
  useEffect(() => {
    const query = window.matchMedia("(min-width: 1280px)");
    const apply = () => setWide(query.matches);
    apply();
    query.addEventListener("change", apply);
    return () => query.removeEventListener("change", apply);
  }, []);
  return wide;
}

export function Explorer() {
  const params = useSearchParams();
  const hero = params.get("hero") === "1";
  const reduce = useReducedMotion();
  const wide = useWide();
  const [run, setRun] = useState<RunId>("2");
  const [selected, setSelected] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [paper, setPaper] = useState(false);
  const [caseId, setCaseId] = useState(CASES[0].id);
  const [caseOpen, setCaseOpen] = useState(false);
  const [fontsReady, setFontsReady] = useState(hero);
  const current = CASES.find((item) => item.id === caseId) ?? CASES[0];
  const shown = activeRun(current, run);
  const ranked = shown?.ranked ?? [];
  const rankCount = ranked.length;
  const index = rankCount === 0 ? 0 : Math.min(selected, rankCount - 1);
  const picked = ranked[index] ?? null;
  const ledgerRows = scorecardRows();
  const headline = reduce ? reduced(fadeUp) : fadeUp;

  useEffect(() => {
    document.documentElement.dataset.theme = paper ? "paper" : "";
    if (!paper) {
      delete document.documentElement.dataset.theme;
    }
  }, [paper]);

  useEffect(() => {
    if (hero) {
      return;
    }
    let cancel = false;
    void document.fonts.ready.then(() => {
      if (!cancel) {
        setFontsReady(true);
      }
    });
    return () => {
      cancel = true;
    };
  }, [hero]);

  useEffect(() => {
    if (!playing || reduce || rankCount === 0) {
      return;
    }
    const timer = window.setInterval(() => {
      setSelected((currentIndex) => (currentIndex + 1) % rankCount);
    }, 420);
    return () => window.clearInterval(timer);
  }, [playing, reduce, rankCount]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target;
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCaseOpen((open) => !open);
        return;
      }
      if (target instanceof HTMLElement && target.closest("input, textarea, [data-slot='command']")) {
        return;
      }
      if (rankCount === 0) {
        return;
      }
      if (event.key === "ArrowRight") {
        setPlaying(false);
        setSelected((currentIndex) => (currentIndex + 1) % rankCount);
      } else if (event.key === "ArrowLeft") {
        setPlaying(false);
        setSelected((currentIndex) => (currentIndex - 1 + rankCount) % rankCount);
      } else if (event.key === " " && !(target instanceof HTMLElement && target.closest("button, a"))) {
        event.preventDefault();
        setPlaying((value) => !value);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [rankCount]);

  function chooseRun(next: string) {
    if (!isRunId(next)) {
      return;
    }
    setPlaying(false);
    setRun(next);
    setSelected(0);
  }

  function chooseCase(next: string) {
    setPlaying(false);
    setSelected(0);
    setCaseId(next);
    setCaseOpen(false);
  }

  const trace = (
    <section>
      <div className="secth">
        <span className="idx"><i>02</i> Ranking</span>
        <div className="sp" />
        <span className="kv">{ranked.length} SHAs</span>
      </div>
      <div className="parts">
        {ranked.map((sha, rank) => (
          <RankRow key={`${rank}-${sha}`} rank={rank} sha={sha} culprit={current.culprit} />
        ))}
      </div>
    </section>
  );

  const inspector = (
    <Tabs defaultValue="case">
      <TabsList className="secth insp-tabs">
        <TabsTrigger value="case" className="idx"><i>03</i> {current.id}</TabsTrigger>
        <div className="sp" />
        {picked === current.culprit ? <span className="kv" style={{ color: "var(--pass)" }}>culprit</span> : null}
      </TabsList>
      <TabsContent value="case">
        <AnimatePresence mode="popLayout">
          <motion.div
            key={`${current.id}-${picked ?? "none"}`}
            initial={hero || reduce ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={hero || reduce ? { opacity: 0 } : { opacity: 0, y: -4 }}
            transition={reduce ? { duration: 0 } : { duration: 0.2 }}
          >
            <div className="fh"><b>{picked ? shortSha(picked) : "no rank"}</b><span className="kv">{run === "fair" ? "fair ranking" : `run ${Number(run) + 1}`}</span></div>
            <div className="subj">{current.repo} · {current.commits.toLocaleString("en-US")} commits</div>
            <div className="diff">
              <div className="fact"><b>culprit</b><span>{current.culprit}</span></div>
              <div className="fact"><b>head</b><span>{current.boundary}</span></div>
              <div className="fact"><b>prompt</b><span>{grouped(current.promptTokens)} tokens</span></div>
              <div className="fact"><b>cl100k</b><span>{grouped(current.cl100k)} window tokens</span></div>
              <div className="fact"><b>fair rank</b><span>{current.fairRank}</span></div>
              <div className="fact"><b>top-1</b><span>{current.fullHits}/{current.trialRuns} full · {current.fairHits}/{current.trialRuns} fair</span></div>
            </div>
            {picked === current.culprit ? (
              <Badge variant="outline" className="seal"><b>CULPRIT {current.culprit}</b></Badge>
            ) : null}
          </motion.div>
        </AnimatePresence>
      </TabsContent>
    </Tabs>
  );

  const ledger = (
    <section>
      <div className="secth">
        <span className="idx"><i>04</i> Head-to-head</span>
        <div className="sp" />
        <span className="sfx">live · 12 cases · 3 runs</span>
      </div>
      <Table className="ledger">
        <TableHeader>
          <TableRow>
            <TableHead className="lb">n=3 runs</TableHead>
            <TableHead><span className="who"><i style={{ background: "var(--accent)" }} />Savant</span></TableHead>
            <TableHead><span className="who" style={{ color: "var(--text-2)" }}><i style={{ background: "var(--fair)" }} />Fair RAG</span></TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {ledgerRows.map((row) => (
            <TableRow key={row.metric}>
              <TableCell className="lb">{row.metric}</TableCell>
              <TableCell>
                <HoverCard>
                  <HoverCardTrigger asChild>
                    <button type="button" className={row.savant.length > 7 ? "vs compact" : "vs"}>
                      {row.savant}{row.unit ? <small>{row.unit}</small> : null}
                    </button>
                  </HoverCardTrigger>
                  <HoverCardContent className="hover-note">
                    {row.metric === "Context tokens / case" ? contextNote(CONTEXT) : "Wilson 95% · 12 primary cases × 3 runs per arm"}
                  </HoverCardContent>
                </HoverCard>
              </TableCell>
              <TableCell><span className={row.fair.length > 7 ? "vf compact" : "vf"}>{row.fair}{row.unit ? <small>{row.unit}</small> : null}</span></TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </section>
  );

  const columns = wide ? (
    <div className="bot">{trace}{inspector}{ledger}</div>
  ) : (
    <div className="bot">
      {trace}
      <ResizablePanelGroup direction="vertical" className="bot-stack">
        <ResizablePanel defaultSize={58} minSize={28}>{inspector}</ResizablePanel>
        <ResizableHandle withHandle />
        <ResizablePanel defaultSize={42} minSize={24}>{ledger}</ResizablePanel>
      </ResizablePanelGroup>
    </div>
  );

  return (
    <div className="app" data-app="bz">
      <header className="top">
        <div className="mark">th</div>
        <span className="dom">tylerjharden.dev</span>
        <span className="slash">/</span>
        <span className="an">Bisect<b>Zero</b></span>
        <span className="kv">causal tape</span>
        <div className="sp" />
        <Popover open={caseOpen} onOpenChange={setCaseOpen}>
          <PopoverTrigger asChild>
            <button type="button" className="case-btn kv">case <b>{current.id}</b> · {current.repo}</button>
          </PopoverTrigger>
          <PopoverContent align="end">
            <Command>
              <CommandInput placeholder="Jump to a case" />
              <CommandList>
                <CommandEmpty>No case</CommandEmpty>
                <CommandGroup heading="Primary cases">
                  {CASES.map((item) => (
                    <CommandItem
                      key={item.id}
                      value={`${item.id} ${item.repo}`}
                      onSelect={() => chooseCase(item.id)}
                    >
                      {item.id} · {item.repo}
                    </CommandItem>
                  ))}
                </CommandGroup>
              </CommandList>
            </Command>
          </PopoverContent>
        </Popover>
        <Separator orientation="vertical" className="vr" />
        <span className="kv"><b>n=3</b> · Savant vs Fair RAG</span>
        <Separator orientation="vertical" className="vr" />
        <span className="kv"><b>@tylerjharden</b></span>
      </header>
      <main className="main">
        {fontsReady ? (
          <>
            <div className="hdr">
              <div>
                <div className="idx"><i>01</i> Full context hit {FULL_HITS} of {TRIALS}. Fair RAG hit {FAIR_HITS} of {TRIALS}.</div>
                <motion.h1 className="disp" style={{ marginTop: 8 }} variants={headline} initial={hero || reduce ? "show" : "hidden"} animate="show">
                  {grouped(CONTEXT.min)}–{grouped(CONTEXT.max)} <em>tokens</em>
                </motion.h1>
                <div className="idx" style={{ marginTop: 8 }}>median {grouped(CONTEXT.median)} · {current.commits.toLocaleString("en-US")} commits · {current.repo} · culprit {shortSha(current.culprit)}</div>
              </div>
              <div className="sp" />
              <div className="rt">
                <LiveReadout
                  hit={shown?.top1 ?? null}
                  fair={run === "fair"}
                  tokens={run === "fair" ? 0 : current.promptTokens}
                  latencyS={run === "fair" ? null : shown?.latencyS ?? null}
                />
                <ToggleGroup type="single" value={run} onValueChange={chooseRun} className="seg" spacing={0}>
                  <ToggleGroupItem value="0">RUN 1</ToggleGroupItem>
                  <ToggleGroupItem value="1">RUN 2</ToggleGroupItem>
                  <ToggleGroupItem value="2">RUN 3</ToggleGroupItem>
                  <ToggleGroupItem value="fair">FAIR RAG</ToggleGroupItem>
                </ToggleGroup>
              </div>
            </div>
            <CausalTape
              commits={current.commits}
              boundary={current.boundary}
              culprit={current.culprit}
              ranked={ranked}
              selected={index}
              onSelect={(next) => {
                setPlaying(false);
                setSelected(next);
              }}
            />
            {columns}
          </>
        ) : (
          <div className="load-skel" aria-busy="true" aria-label="Loading the tape">
            <Skeleton className="skel-hero" />
            <Skeleton className="skel-tape" />
            <div className="bot">
              <Skeleton className="skel-col" />
              <Skeleton className="skel-col" />
              <Skeleton className="skel-col" />
            </div>
          </div>
        )}
      </main>
      <footer className="foot">
        <span>tylerjharden.dev · @tylerjharden · SubQ Contextmaxxing · BisectZero v2</span>
        <div className="sp" />
        <Kbd>←</Kbd>
        <Kbd>→</Kbd>
        <Kbd>space</Kbd>
        <Kbd>⌘K</Kbd>
        <ButtonGroup>
          <Button type="button" variant="outline" className="theme-btn" onClick={() => setPaper((value) => !value)}>
            {paper ? "Dark" : "Paper"}
          </Button>
        </ButtonGroup>
      </footer>
    </div>
  );
}
