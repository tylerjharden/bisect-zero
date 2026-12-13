"use client";

import { useEffect, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import {
  CAUSAL,
  FAIR_PICK,
  FIXTURE_TAG,
  HOPS,
  SCORE_ROWS,
  hopById,
  showsFixtureBadge,
  type HopId,
} from "../data/fixture";
import benchmark from "../data/benchmark.json";
import { readSite } from "../lib/site";

const site = readSite(benchmark);

export function Explorer() {
  const [selected, setSelected] = useState<HopId>("9f3a2c1");
  const [playing, setPlaying] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [paper, setPaper] = useState(false);
  const hop = hopById(selected);
  const causalIndex = CAUSAL.indexOf(selected);
  const fixture = showsFixtureBadge(site.source);

  useEffect(() => {
    document.documentElement.dataset.theme = paper ? "paper" : "";
    if (!paper) {
      delete document.documentElement.dataset.theme;
    }
  }, [paper]);

  useEffect(() => {
    if (!playing) {
      return;
    }
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return;
    }
    const timer = window.setInterval(() => {
      setSelected((current) => {
        const index = CAUSAL.indexOf(current);
        const next = index < 0 ? 0 : (index + 1) % CAUSAL.length;
        return CAUSAL[next] ?? "9f3a2c1";
      });
    }, 420);
    return () => window.clearInterval(timer);
  }, [playing]);

  useEffect(() => {
    const onKey = (event: globalThis.KeyboardEvent) => {
      const target = event.target;
      if (target instanceof HTMLElement && target.closest("input, textarea")) {
        return;
      }
      if (event.key === "ArrowRight") {
        step(1);
      } else if (event.key === "ArrowLeft") {
        step(-1);
      } else if (event.key === " ") {
        event.preventDefault();
        setPlaying((value) => !value);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function step(direction: 1 | -1) {
    setPlaying(false);
    setSelected((current) => {
      const index = CAUSAL.indexOf(current);
      const start = index < 0 ? 0 : index;
      const next = (start + direction + CAUSAL.length) % CAUSAL.length;
      return CAUSAL[next] ?? "9f3a2c1";
    });
  }

  return (
    <div className="app" data-app="bz">
      <header className="top">
        <div className="brand">
          <div className="mark">th</div>
          <span className="domain">tylerjharden.dev</span>
        </div>
        <div className="sep" />
        <div className="appname">
          Bisect<b>Zero</b>
        </div>
        <span className="tag">Causal Chain Explorer</span>
        <div className="spacer" />
        <div className="case">
          <span className="k">case 03/12</span> fixture/ledgerd · invoice rounding regression
        </div>
        <span className="pill acc nc">
          <span className="dot" />
          n=3
        </span>
        <span className="pill">Savant vs Fair RAG+RR</span>
        <div className="sep" />
        <span className="handle">@tylerjharden</span>
      </header>
      <main className="main">
        <section className="left">
          <div className="hrow">
            <div>
              <div className="lbl" style={{ color: "var(--accent)" }}>
                Causal chain · 3 hops · 128 commits searched
              </div>
              <h1 className="h-hero" style={{ marginTop: 6 }}>
                Regression traced to a refactor <em>two hops upstream</em>
              </h1>
            </div>
            <div className="spacer" />
            <span className="pill pass">
              <span className="dot" />
              Bisect verified
            </span>
          </div>
          <div className="panel graph">
            <div className="ph">
              <span className="lbl">Commit DAG · main · 2 merged branches</span>
              <div className="spacer" />
              <div className="legend">
                <span className="lg">
                  <i style={{ background: "var(--accent)", height: 3 }} />
                  Causal path
                </span>
                <span className="lg">
                  <i style={{ background: "var(--text-4)" }} />
                  Decoy commits
                </span>
                <span className="lg">
                  <i style={{ background: "transparent", height: 0, borderTop: "1px dashed var(--fair)" }} />
                  Fair RAG guess
                </span>
                <span className="lg">
                  <i style={{ background: "var(--bz-accent-2)" }} />
                  Origin
                </span>
              </div>
            </div>
            <div className="svg-scroll">
              <Dag selected={selected} onSelect={setSelected} />
            </div>
            <div className="scrub">
              <div className="ctrl">
                <button className="btn" type="button" aria-label="Previous hop" onClick={() => step(-1)}>
                  <svg viewBox="0 0 12 12">
                    <path d="M3 2v8M10 2L5 6l5 4z" fill="currentColor" stroke="currentColor" strokeWidth="1.2" />
                  </svg>
                </button>
                <button
                  className="btn on"
                  type="button"
                  aria-label={playing ? "Pause replay" : "Play replay"}
                  aria-pressed={playing}
                  onClick={() => setPlaying((value) => !value)}
                >
                  <svg viewBox="0 0 12 12">
                    {playing ? (
                      <path d="M2 2h3v8H2zM7 2h3v8H7z" fill="currentColor" />
                    ) : (
                      <path d="M3 1.5L10.5 6L3 10.5z" fill="currentColor" />
                    )}
                  </svg>
                </button>
                <button className="btn" type="button" aria-label="Next hop" onClick={() => step(1)}>
                  <svg viewBox="0 0 12 12">
                    <path d="M9 2v8M2 2l5 4-5 4z" fill="currentColor" stroke="currentColor" strokeWidth="1.2" />
                  </svg>
                </button>
              </div>
              <div className="hops">
                {HOPS.map((item, index) => {
                  const state = index === causalIndex ? "cur" : causalIndex > index ? "done" : "";
                  return (
                    <button
                      key={item.id}
                      type="button"
                      className={`hop ${state}`.trim()}
                      aria-pressed={selected === item.id}
                      onClick={() => {
                        setPlaying(false);
                        setSelected(item.id);
                      }}
                    >
                      <span className="n" style={item.gold ? { color: "var(--bz-accent-2)" } : undefined}>
                        {item.chip}
                      </span>
                      <span className="t">{item.label}</span>
                      <span className="s">{item.id}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
          <div className="panel trace">
            <div className="ph">
              <span className="lbl">Agent trace replay · Savant run 2 of 3</span>
              <div className="spacer" />
              <span className="lbl" style={{ color: "var(--text-2)" }}>
                6 / 23 steps · 14.2 s
              </span>
              <button className="trace-toggle" type="button" onClick={() => setCollapsed((value) => !value)}>
                {collapsed ? "▸ expand" : "▾ collapse"}
              </button>
            </div>
            {collapsed ? null : <Trace focus={hop.traceIndex} />}
          </div>
        </section>
        <aside className="insp">
          <div className="panel commit-panel">
            <Inspector hopId={selected} />
          </div>
          <div className="verify">
            <div className="seal">
              <svg width="16" height="16" viewBox="0 0 16 16">
                <path d="M3 8.5l3 3 7-7" stroke="currentColor" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
            <div>
              <div className="vt">VERIFIED BY GIT BISECT · SHA 9f3a2c1</div>
              <div className="vs2">7 steps · 128 commits · good v2.3.0 → bad HEAD</div>
            </div>
          </div>
          <div className="score scard">
            <div className="sh">
              <span className="t">
                Head-to-head <span>· n=3 runs</span>
              </span>
              <div className="spacer" />
              {fixture ? <span className="lbl">{FIXTURE_TAG}</span> : null}
            </div>
            <div className="sgrid">
              <div className="hd">
                <span className="lbl">Metric</span>
              </div>
              <div className="hd">
                <span className="who">
                  <span className="sw" style={{ background: "var(--savant)" }} />
                  Savant
                </span>
              </div>
              <div className="hd">
                <span className="who">
                  <span className="sw" style={{ background: "var(--fair)" }} />
                  Fair RAG
                </span>
              </div>
              {SCORE_ROWS.map((row) => (
                <ScoreCells key={row.metric} row={row} />
              ))}
            </div>
          </div>
        </aside>
      </main>
      <footer className="foot">
        <span>tylerjharden.dev</span>
        <span>·</span>
        <span>@tylerjharden</span>
        <span>·</span>
        <span>SubQ Contextmaxxing</span>
        <span>·</span>
        <span>BisectZero</span>
        <div className="spacer" />
        <button className="theme-btn" type="button" onClick={() => setPaper((value) => !value)}>
          {paper ? "Dark" : "Paper"}
        </button>
        {fixture ? <span className="fixture">{FIXTURE_TAG} · WIRE TO LIVE BENCHMARK JSON</span> : null}
      </footer>
    </div>
  );
}

function ScoreCells({ row }: { row: (typeof SCORE_ROWS)[number] }) {
  if (row.check) {
    return (
      <>
        <div>
          <span className="lbl">{row.metric}</span>
        </div>
        <div>
          <span className="chk ok">
            <i>✓</i>
            {row.savant}
          </span>
        </div>
        <div>
          <span className="chk no">
            <i>✕</i>
            {row.fair}
          </span>
        </div>
      </>
    );
  }
  return (
    <>
      <div>
        <span className="lbl">{row.metric}</span>
      </div>
      <div>
        <span className="vs">
          {row.savant}
          {row.unit ? <span className="u">{row.unit}</span> : null}
        </span>
      </div>
      <div>
        <span className="vf">
          {row.fair}
          {row.unit ? <span className="u">{row.unit}</span> : null}
        </span>
      </div>
    </>
  );
}

function Trace({ focus }: { focus: number }) {
  const rows = [
    { ts: "00:00.8", tool: "Read", text: <>Failing assertion <code>total 1043.10 != 1043.09</code> in <code>tests/invoice_totals.spec.ts:41</code></>, result: "1 file" },
    { ts: "00:02.1", tool: "Grep", text: <><code>roundHalfEven|scaleFor</code> across billing, money, tenancy</>, result: "14 hits" },
    { ts: "00:04.6", tool: "Hypothesis", hyp: true, text: <>Scale cache keyed by tenant, but <code>4b71d0e</code> made rounding scale per currency</>, result: "conf 0.81" },
    { ts: "00:07.9", tool: "Read", text: <><code>src/billing/scale-cache.ts</code> at <code>c28e9a4</code>, cache key omits currency</>, result: "3 hops" },
    { ts: "00:11.3", tool: "Verify", pass: true, text: <>Revert <code>c28e9a4</code> on HEAD, spec passes</>, result: "3/3 green", passResult: true },
    { ts: "00:14.2", tool: "Verify", acc: true, text: <><code>git bisect run</code> confirms first bad commit <code style={{ color: "var(--accent)" }}>9f3a2c1</code></>, result: "7 steps", accent: true },
  ];
  return (
    <div className="rows">
      {rows.map((row, index) => (
        <div className={index === focus ? "tr cur" : "tr"} key={row.ts}>
          <span className="ts" style={row.accent && index === focus ? { color: "var(--accent)" } : undefined}>
            {row.ts}
          </span>
          <span className="tool">
            <span className={`pill${row.hyp ? " hyp" : ""}${row.pass ? " pass" : ""}${row.acc ? " acc" : ""}`}>{row.tool}</span>
          </span>
          <span className="tx" style={row.accent && index === focus ? { color: "var(--text-1)" } : undefined}>
            {row.text}
          </span>
          <span className="r" style={row.passResult ? { color: "var(--pass)" } : row.accent && index === focus ? { color: "var(--accent)" } : undefined}>
            {row.result}
          </span>
        </div>
      ))}
    </div>
  );
}

function Inspector({ hopId }: { hopId: HopId }) {
  const hop = hopById(hopId);
  const fair = hopId === FAIR_PICK.id;
  return (
    <>
      <div className="commit">
        <div className="sha">
          <span className="lbl" style={{ color: fair ? "var(--fair)" : "var(--accent)" }}>
            {fair ? "Selected · Fair RAG guess" : `Selected · ${hop.chip === "ORIGIN" ? "Origin" : hop.chip === "HOP 1" ? "Hop 1" : "Hop 2"}`}
          </span>
          <div style={{ flex: 1 }} />
          {fair ? (
            <span className="pill fail">
              <span className="dot" />
              Wrong pick
            </span>
          ) : hopId === "9f3a2c1" ? (
            <span className="pill fail">
              <span className="dot" />
              First bad
            </span>
          ) : (
            <span className="pill">
              <span className="dot" />
              Ancestor
            </span>
          )}
        </div>
        <div className="sha" style={{ marginTop: 10 }}>
          <b>{hop.id}</b>
          <span className="lbl">{hop.when}</span>
        </div>
        <div className="msg">{hop.message}</div>
        <div className="meta">
          <span className="add">{hop.add}</span>
          <span className="del">{hop.del}</span>
          <span>{hop.files}</span>
          <span>· parent {hop.parent}</span>
        </div>
      </div>
      <div className="diff">
        <div className="fh">
          <span>{hop.path}</span>
          <span style={{ color: "var(--text-3)" }}>{hop.hunk}</span>
        </div>
        {hopId === "9f3a2c1" ? <RegressionDiff /> : <PlainDiff hopId={hopId} />}
      </div>
    </>
  );
}

function RegressionDiff() {
  return (
    <>
      <div className="dl">
        <span className="ln">88</span>
        <span className="g"> </span>
        <span>
          <span className="k">export function</span> <span className="f">batchTotals</span>(lines, ctx) {"{"}
        </span>
      </div>
      <div className="dl d">
        <span className="ln">89</span>
        <span className="g">−</span>
        <span>{"  const scale = scaleFor(ctx.currency);"}</span>
      </div>
      <div className="dl a hl">
        <span className="ln">89</span>
        <span className="g">+</span>
        <span>{"  const scale = scaleCache.get(ctx.tenantId);"}</span>
      </div>
      <div className="dl a">
        <span className="ln">90</span>
        <span className="g">+</span>
        <span>
          {"  "}
          <span className="k">const</span>
          {" sums = groupBy(lines, l => l.invoiceId);"}
        </span>
      </div>
      <div className="dl">
        <span className="ln">91</span>
        <span className="g"> </span>
        <span>
          {"  "}
          <span className="k">return</span>
          {" sums.map(s => "}
        </span>
      </div>
      <div className="dl">
        <span className="ln">92</span>
        <span className="g"> </span>
        <span>{"    roundHalfEven(sum(s), scale));"}</span>
      </div>
      <div className="dl">
        <span className="ln">93</span>
        <span className="g"> </span>
        <span>{"}"}</span>
      </div>
      <div className="dl">
        <span className="ln">14</span>
        <span className="g"> </span>
        <span className="c">{"// src/billing/scale-cache.ts @ c28e9a4 (hop 1)"}</span>
      </div>
      <div className="dl d hl2">
        <span className="ln">14</span>
        <span className="g">!</span>
        <span>{"  cache.set(tenantId, scaleFor(base));"}</span>
      </div>
      <div className="dl">
        <span className="ln">15</span>
        <span className="g"> </span>
        <span className="c">{"  // key omits currency: EUR=2, JPY=0, KWD=3"}</span>
      </div>
    </>
  );
}

function PlainDiff({ hopId }: { hopId: HopId }) {
  if (hopId === "4b71d0e") {
    return (
      <>
        <div className="dl a">
          <span className="ln">12</span>
          <span className="g">+</span>
          <span>{"  export function scaleFor(currency) {"}</span>
        </div>
        <div className="dl a hl">
          <span className="ln">13</span>
          <span className="g">+</span>
          <span>{"    return SCALE[currency] ?? 2;"}</span>
        </div>
        <div className="dl">
          <span className="ln">14</span>
          <span className="g"> </span>
          <span className="c">{"  // EUR=2, JPY=0, KWD=3"}</span>
        </div>
      </>
    );
  }
  if (hopId === "c28e9a4") {
    return (
      <>
        <div className="dl d">
          <span className="ln">14</span>
          <span className="g">−</span>
          <span>{"  cache.set(tenantId + currency, scale);"}</span>
        </div>
        <div className="dl a hl">
          <span className="ln">14</span>
          <span className="g">+</span>
          <span>{"  cache.set(tenantId, scaleFor(base));"}</span>
        </div>
        <div className="dl">
          <span className="ln">15</span>
          <span className="g"> </span>
          <span className="c">{"  // key omits currency"}</span>
        </div>
      </>
    );
  }
  return (
    <>
      <div className="dl a">
        <span className="ln">4</span>
        <span className="g">+</span>
        <span>{"  return lines.reduce((sum, line) => sum + line.amount, 0);"}</span>
      </div>
      <div className="dl">
        <span className="ln">5</span>
        <span className="g"> </span>
        <span className="c">{"  // lexical neighbor of the symptom, not the cause"}</span>
      </div>
    </>
  );
}

function Dag({ selected, onSelect }: { selected: HopId; onSelect: (id: HopId) => void }) {
  return (
    <svg viewBox="0 0 980 300" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Commit DAG">
      <defs>
        <filter id="glow" x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="4" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>
      <g stroke="var(--lane)" strokeWidth="1">
        <line x1="20" y1="80" x2="960" y2="80" />
        <line x1="20" y1="160" x2="960" y2="160" />
        <line x1="20" y1="240" x2="960" y2="240" />
      </g>
      <g fontFamily="var(--font-mono)" fontSize="9.5" fill="var(--text-4)" letterSpacing=".08em">
        <text x="22" y="72">REFACTOR/ROUNDING</text>
        <text x="22" y="152">MAIN</text>
        <text x="22" y="232">FEAT/BATCH-TOTALS</text>
      </g>
      <g stroke="var(--edge)" strokeWidth="1.5" fill="none">
        <path d="M60 160 H150" />
        <path d="M150 160 C175 160 180 80 205 80" />
        <path d="M330 160 H520" />
        <path d="M520 160 C545 160 550 240 575 240 H690" />
        <path d="M690 240 H760 C785 240 790 160 815 160" />
        <path d="M600 160 H700" />
        <path d="M815 160 H930" />
        <path d="M205 80 H260" />
        <path d="M150 160 H330" />
      </g>
      <g stroke="var(--accent)" strokeWidth="3" fill="none" filter="url(#glow)" strokeLinecap="round">
        <path d="M205 80 H270 C300 80 305 160 330 160" />
        <path d="M330 160 H440" />
        <path d="M440 160 H600 H700 C730 160 760 160 815 160" />
      </g>
      <g fill="var(--node-fill)" stroke="var(--node)" strokeWidth="1.5">
        <circle cx="60" cy="160" r="6" />
        <circle cx="105" cy="160" r="6" />
        <circle cx="150" cy="160" r="6" />
        <circle cx="260" cy="80" r="6" />
        <circle cx="385" cy="160" r="6" />
        <circle cx="520" cy="160" r="6" />
        <circle cx="575" cy="240" r="6" />
        <circle cx="690" cy="240" r="6" />
        <circle cx="760" cy="240" r="6" />
        <circle cx="600" cy="160" r="6" />
        <circle cx="700" cy="160" r="6" />
        <circle cx="875" cy="160" r="6" />
      </g>
      <circle cx="330" cy="160" r="7" fill="var(--bg)" stroke="var(--accent)" strokeWidth="2" />
      <g className="node-hit" role="button" tabIndex={0} aria-label="Fair RAG pick 71be0f4" onClick={() => onSelect("71be0f4")} onKeyDown={(event) => activate(event, () => onSelect("71be0f4"))}>
        <circle cx="635" cy="240" r="11" fill="none" stroke="var(--fair)" strokeWidth="1.2" strokeDasharray="3 3" />
        <text x="635" y="273" textAnchor="middle" fontFamily="var(--font-mono)" fontSize="10" fill="var(--fair)">
          Fair RAG pick · 71be0f4 ✗
        </text>
      </g>
      <g fontFamily="var(--font-mono)" fontSize="10" fontWeight="600" letterSpacing=".06em">
        <rect x="38" y="178" width="44" height="17" rx="3" fill="var(--pass-soft)" stroke="var(--pass-line)" />
        <text x="60" y="190" textAnchor="middle" fill="var(--pass)">GOOD</text>
        <text x="60" y="210" textAnchor="middle" fill="var(--text-3)" fontWeight="500">v2.3.0</text>
        <circle cx="930" cy="160" r="7" fill="var(--bg)" stroke="var(--fail)" strokeWidth="2" />
        <rect x="912" y="178" width="38" height="17" rx="3" fill="var(--fail-soft)" stroke="var(--fail-line)" />
        <text x="931" y="190" textAnchor="middle" fill="var(--fail)">BAD</text>
        <text x="931" y="210" textAnchor="middle" fill="var(--text-3)" fontWeight="500">HEAD</text>
      </g>
      <CausalNode
        cx={205}
        cy={80}
        fill="var(--bz-accent-2)"
        ring="rgba(242,195,91,.45)"
        label="ORIGIN · 4b71d0e"
        caption="refactor: extract rounding policy"
        labelY={40}
        captionY={55}
        selected={selected === "4b71d0e"}
        onSelect={() => onSelect("4b71d0e")}
      />
      <CausalNode
        cx={440}
        cy={160}
        fill="var(--accent)"
        ring="rgba(61,227,166,.45)"
        label="INVARIANT BREAK · c28e9a4"
        caption="perf: cache currency scale per tenant"
        labelY={192}
        captionY={207}
        selected={selected === "c28e9a4"}
        onSelect={() => onSelect("c28e9a4")}
      />
      <CausalNode
        cx={815}
        cy={160}
        fill="var(--accent)"
        ring="var(--accent)"
        label="REGRESSION · 9f3a2c1"
        caption="feat: batch invoice line totals"
        labelY={112}
        captionY={127}
        selected={selected === "9f3a2c1"}
        emphasis
        onSelect={() => onSelect("9f3a2c1")}
      />
      <g fontFamily="var(--font-mono)" fontSize="9.5" fontWeight="700" letterSpacing=".08em">
        <rect x="270" y="104" width="62" height="18" rx="9" fill="var(--bg)" stroke="var(--accent-line)" />
        <text x="301" y="116.5" textAnchor="middle" fill="var(--accent)">HOP 1</text>
        <rect x="595" y="134" width="62" height="18" rx="9" fill="var(--bg)" stroke="var(--accent-line)" />
        <text x="626" y="146.5" textAnchor="middle" fill="var(--accent)">HOP 2</text>
      </g>
    </svg>
  );
}

function CausalNode({
  cx,
  cy,
  fill,
  ring,
  label,
  caption,
  labelY,
  captionY,
  selected,
  emphasis,
  onSelect,
}: {
  cx: number;
  cy: number;
  fill: string;
  ring: string;
  label: string;
  caption: string;
  labelY: number;
  captionY: number;
  selected: boolean;
  emphasis?: boolean;
  onSelect: () => void;
}) {
  const showRing = selected || emphasis;
  return (
    <g className="node-hit" role="button" tabIndex={0} aria-pressed={selected} aria-label={label} onClick={onSelect} onKeyDown={(event) => activate(event, onSelect)}>
      <circle cx={cx} cy={cy} r={emphasis && selected ? 11 : 10} fill={fill} filter="url(#glow)" />
      {showRing ? <circle cx={cx} cy={cy} r={emphasis && selected ? 18 : 15} fill="none" stroke={ring} strokeWidth={emphasis && selected ? 1.5 : 1} /> : null}
      {emphasis && selected ? <circle cx={cx} cy={cy} r="24" fill="none" stroke="rgba(61,227,166,.25)" /> : null}
      <text x={cx} y={labelY} textAnchor="middle" fontFamily="var(--font-mono)" fontSize="10" fontWeight="700" fill={fill} letterSpacing=".08em">
        {label}
      </text>
      <text x={cx} y={captionY} textAnchor="middle" fontFamily="var(--font-ui)" fontSize="11" fill="var(--text-2)">
        {caption}
      </text>
    </g>
  );
}

function activate(event: ReactKeyboardEvent, action: () => void) {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    action();
  }
}
