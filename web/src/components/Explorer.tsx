"use client";

import { useEffect, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useSearchParams } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@/components/ui/empty";
import { HoverCard, HoverCardContent, HoverCardTrigger } from "@/components/ui/hover-card";
import { Kbd } from "@/components/ui/kbd";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { CausalTape } from "@/components/CausalTape";
import { LiveReadout } from "@/components/LiveReadout";
import { isTracePart, ToolPartRow } from "@/components/ToolPartRow";
import { FIXTURE_TAG, SCORE_ROWS, showsFixtureBadge, type ScoreRow } from "@/data/fixture";
import benchmark from "@/data/benchmark.json";
import { CASES, FRAMES, RUNS, frameBySha, type RunId } from "@/data/tape";
import { cutsFromMessage } from "@/lib/cuts";
import { liveLedgerRows, readSite } from "@/lib/site";
import { fadeUp, reduced } from "@/motion";

const site = readSite(benchmark);
const liveRows = liveLedgerRows(site);

const NOTES: Record<string, { subject: string; meta: string; lines?: { kind: string; n: string; g: string; text: string }[] }> = {
  "9f3a2c1": {
    subject: "feat(billing): batch invoice line totals",
    meta: "fixture-dev · 03-14 · +38 −12",
    lines: [
      { kind: "d", n: "89", g: "−", text: "  const scale = scaleFor(ctx.currency);" },
      { kind: "a f", n: "89", g: "+", text: "  const scale = scaleCache.get(ctx.tenantId);" },
      { kind: "", n: "90", g: " ", text: "  return sums.map(s => roundHalfEven(s, scale));" },
    ],
  },
  "4b71d0e": {
    subject: "refactor(money): extract rounding policy",
    meta: "fixture-dev · 03-02 · +64 −18",
  },
  "c28e9a4": {
    subject: "perf(billing): cache currency scale per tenant",
    meta: "fixture-dev · 03-09 · +22 −9",
  },
  "71be0f4": {
    subject: "Fair RAG nearest chunk",
    meta: "fixture-dev · 03-11 · retrieval miss",
  },
};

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
  const [selected, setSelected] = useState(frameBySha(RUNS["2"].playhead).i);
  const [playing, setPlaying] = useState(false);
  const [paper, setPaper] = useState(false);
  const [caseId, setCaseId] = useState("03");
  const [caseOpen, setCaseOpen] = useState(false);
  const [fontsReady, setFontsReady] = useState(hero);
  const active = RUNS[run];
  const cuts = cutsFromMessage(active.message);
  const frame = FRAMES[selected] ?? FRAMES[38];
  const note = NOTES[frame.sha];
  const meta = active.message.metadata;
  // The causal tape and case browser are layout fixtures; only the head-to-head ledger reads the live summary.
  const fixture = true;
  const ledgerRows: ScoreRow[] = liveRows ?? SCORE_ROWS;
  const ledgerFixture = showsFixtureBadge(site.source) || liveRows === null;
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
    if (!playing || reduce) {
      return;
    }
    const timer = window.setInterval(() => {
      setSelected((current) => (current + 1) % FRAMES.length);
    }, 420);
    return () => window.clearInterval(timer);
  }, [playing, reduce]);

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
      if (event.key === "ArrowRight") {
        setPlaying(false);
        setSelected((current) => (current + 1) % FRAMES.length);
      } else if (event.key === "ArrowLeft") {
        setPlaying(false);
        setSelected((current) => (current - 1 + FRAMES.length) % FRAMES.length);
      } else if (event.key === " " && !(target instanceof HTMLElement && target.closest("button, a"))) {
        event.preventDefault();
        setPlaying((value) => !value);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function chooseRun(next: string) {
    if (next !== "1" && next !== "2" && next !== "3" && next !== "fair") {
      return;
    }
    setPlaying(false);
    setRun(next);
    setSelected(frameBySha(RUNS[next].playhead).i);
  }

  const trace = (
    <section>
      <div className="secth">
        <span className="idx"><i>02</i> Agent trace</span>
        <div className="sp" />
        <span className="kv">useChat · tool parts</span>
      </div>
      <div className="parts">
        {active.message.parts.filter(isTracePart).map((part) => (
          <ToolPartRow key={"toolCallId" in part ? part.toolCallId : part.type} part={part} />
        ))}
      </div>
    </section>
  );

  const inspector = (
    <Tabs defaultValue="diff">
      <TabsList className="secth insp-tabs">
        <TabsTrigger value="diff" className="idx"><i>03</i> Frame {frame.i}</TabsTrigger>
        <div className="sp" />
        {frame.role === "regression" ? <span className="kv" style={{ color: "var(--fail)" }}>first bad</span> : null}
      </TabsList>
      <TabsContent value="diff">
        <AnimatePresence mode="popLayout">
          <motion.div
            key={frame.sha}
            initial={hero || reduce ? false : { opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={hero || reduce ? { opacity: 0 } : { opacity: 0, y: -4 }}
            transition={reduce ? { duration: 0 } : { duration: 0.2 }}
          >
            <div className="fh"><b>{frame.sha}</b><span className="kv">{note?.meta ?? `fixture-dev · ${frame.date}`}</span></div>
            <div className="subj">{note?.subject ?? "Decoy frame on the tape"}</div>
            {note?.lines ? (
              <ScrollArea>
                <div className="diff">
                  {note.lines.map((line) => (
                    <div className={`dl ${line.kind}`} key={`${line.n}-${line.g}`}>
                      <span className="n">{line.n}</span>
                      <span className="g">{line.g}</span>
                      <span>{line.text}</span>
                    </div>
                  ))}
                </div>
              </ScrollArea>
            ) : null}
            {frame.role === "regression" ? (
              <Badge variant="outline" className="seal"><b>VERIFIED BY GIT BISECT · SHA {frame.sha}</b><span>{cuts.length} cuts · {FRAMES.length} commits</span></Badge>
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
        {ledgerFixture ? <span className="sfx">{FIXTURE_TAG.toLowerCase()}</span> : <span className="sfx">live · 12 cases · 3 runs</span>}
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
                    <button type="button" className={row.check ? "ck ok" : "vs"}>
                      {row.check ? "✓ " : ""}{row.savant}{row.unit ? <small>{row.unit}</small> : null}
                    </button>
                  </HoverCardTrigger>
                  <HoverCardContent className="hover-note">{ledgerFixture ? "[sample fixture] · three scripted runs, not a live score" : "live benchmark · 12 primary cases × 3 runs per arm"}</HoverCardContent>
                </HoverCard>
              </TableCell>
              <TableCell><span className={row.check ? "ck no" : "vf"}>{row.check ? "✕ " : ""}{row.fair}{row.unit ? <small>{row.unit}</small> : null}</span></TableCell>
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

  const currentCase = CASES.find((item) => item.id === caseId) ?? CASES[2];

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
            <button type="button" className="case-btn kv">case <b>{caseId}/12</b> · {currentCase.repo}</button>
          </PopoverTrigger>
          <PopoverContent align="end">
            <Command>
              <CommandInput placeholder="Jump to a case" />
              <CommandList>
                <CommandEmpty>No case</CommandEmpty>
                <CommandGroup heading="Fixture cases">
                  {CASES.map((item) => (
                    <CommandItem
                      key={item.id}
                      value={`${item.id} ${item.repo}`}
                      onSelect={() => {
                        setCaseId(item.id);
                        setCaseOpen(false);
                      }}
                    >
                      {item.id}/12 · {item.repo}
                    </CommandItem>
                  ))}
                </CommandGroup>
              </CommandList>
            </Command>
          </PopoverContent>
        </Popover>
        <Separator orientation="vertical" className="vr" />
        <span className="kv">{ledgerFixture ? <><b>sample fixture</b> · n=3</> : <><b>n=3</b> · Savant vs Fair RAG+RR</>}</span>
        <Separator orientation="vertical" className="vr" />
        <span className="kv"><b>@tylerjharden</b></span>
      </header>
      <main className="main">
        {fontsReady ? (
          caseId === "03" ? (
            <>
              <div className="hdr">
                <div>
                  <div className="idx"><i>01</i> Causal tape · {fixture ? "sample fixture · " : ""}46 commits · invoice rounding regression</div>
                  <motion.h1 className="disp" style={{ marginTop: 12 }} variants={headline} initial={hero || reduce ? "show" : "hidden"} animate="show">
                    The regression began <em>two hops</em><br /><span className="dim">before the bug shipped.</span>
                  </motion.h1>
                </div>
                <div className="sp" />
                <div className="rt">
                  {meta ? (
                    <LiveReadout
                      status={active.status}
                      step={meta.step}
                      steps={meta.steps}
                      tokens={meta.tokens}
                      elapsedMs={meta.elapsedMs}
                      showProgress={!hero}
                      sample={fixture}
                    />
                  ) : null}
                  <ToggleGroup type="single" value={run} onValueChange={chooseRun} className="seg" spacing={0}>
                    <ToggleGroupItem value="1">RUN 1</ToggleGroupItem>
                    <ToggleGroupItem value="2">RUN 2</ToggleGroupItem>
                    <ToggleGroupItem value="3">RUN 3</ToggleGroupItem>
                    <ToggleGroupItem value="fair">FAIR RAG</ToggleGroupItem>
                  </ToggleGroup>
                </div>
              </div>
              <CausalTape
                cuts={cuts}
                selected={selected}
                showThread={run !== "fair"}
                settled={hero || Boolean(reduce)}
                onSelect={(index) => {
                  setPlaying(false);
                  setSelected(index);
                }}
              />
              {columns}
            </>
          ) : (
            <Empty className="empty-case">
              <EmptyHeader>
                <EmptyTitle>Pick a case</EmptyTitle>
                <EmptyDescription>Case {caseId} has no taped run. The ledger fixture is case 03, fixture/ledgerd.</EmptyDescription>
              </EmptyHeader>
              <div className="case-list">
                {CASES.map((item) => (
                  <button key={item.id} type="button" className="case-pick" onClick={() => setCaseId(item.id)}>
                    {item.id}/12 · {item.repo}
                  </button>
                ))}
              </div>
            </Empty>
          )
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
        {fixture ? <span className="fixture">MOCKUP FIXTURE · WIRE TO LIVE BENCHMARK JSON</span> : null}
      </footer>
    </div>
  );
}
