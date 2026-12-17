#!/usr/bin/env bun
import { resolve } from "node:path";
import { layoutGraph } from "./layout.ts";
import { TextSink, renderFrame } from "./render.ts";
import { ViewState } from "./view.ts";
import { findWikiDir, loadWikiGraph } from "./wiki.ts";

interface Args {
  path: string;
  print: boolean;
  twoD: boolean;
  json: boolean;
  width: number;
  height: number;
  seed: number;
}

function parseArgs(argv: string[]): Args | "help" {
  const a: Args = { path: ".", print: false, twoD: false, json: false, width: 120, height: 40, seed: 42 };
  for (let i = 0; i < argv.length; i++) {
    const v = argv[i]!;
    if (v === "-h" || v === "--help") return "help";
    else if (v === "--print") a.print = true;
    else if (v === "--2d") a.twoD = true;
    else if (v === "--json") a.json = true;
    else if (v === "--width") a.width = Number(argv[++i]);
    else if (v === "--height") a.height = Number(argv[++i]);
    else if (v === "--seed") a.seed = Number(argv[++i]);
    else if (!v.startsWith("-")) a.path = v;
    else throw new Error(`Unknown option: ${v}`);
  }
  return a;
}

const HELP = `wiki-graph [repo] [--2d] [--print] [--json] [--width N] [--height N] [--seed N]

Visualizes the wiki index tree starting at <repo>/wiki/wiki-index.md.
On a TTY it opens an interactive 3D graph (OpenTUI + Three.js WebGPU); if 3D cannot start
it prints why and falls back to the 2D view.
  --2d      use the 2D terminal view instead of 3D
  --print   render one static 2D frame to stdout (no TTY needed)
  --json    print the discovered graph as JSON

3D keys: drag rotate, shift-drag/arrows/hjkl pan, a/d w/s rotate, +/- or wheel zoom,
r reset, space toggle auto-rotate, Tab/click select, c focus selection, q quit.`;

async function main(): Promise<number> {
  const args = parseArgs(process.argv.slice(2));
  if (args === "help") {
    console.log(HELP);
    return 0;
  }
  const wikiDir = findWikiDir(resolve(args.path));
  const graph = loadWikiGraph(wikiDir);

  if (args.json) {
    console.log(JSON.stringify(graph, null, 2));
    return 0;
  }

  const state = new ViewState(graph, layoutGraph(graph, { seed: args.seed }));

  if (args.print || !process.stdout.isTTY) {
    const sink = new TextSink(args.width, args.height);
    state.fit(args.width, args.height);
    renderFrame(sink, state);
    console.log(sink.toString());
    return 0;
  }

  if (!args.twoD) {
    try {
      const { runScene3D } = await import("./tui3d.ts");
      await runScene3D(state, args.seed);
      return -1; // renderer keeps the process alive until quit
    } catch (err) {
      // Never swallow silently: say why 3D is unavailable, then fall back to the 2D view.
      const msg = err instanceof Error ? err.message : String(err);
      console.error(`wiki-graph: 3D view unavailable: ${msg}\nwiki-graph: falling back to the 2D view (pass --2d to skip 3D).`);
    }
  }

  const { runTui } = await import("./tui.ts");
  await runTui(state);
  return -1; // renderer keeps the process alive until quit
}

main().then(
  (code) => {
    if (code >= 0) process.exit(code);
  },
  (err) => {
    console.error(err instanceof Error ? err.message : err);
    process.exit(1);
  },
);
