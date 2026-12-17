import {
  createCliRenderer,
  RGBA,
  Renderable,
  type CliRenderer,
  type MouseEvent,
  type OptimizedBuffer,
  type RenderContext,
} from "@opentui/core";
import { GLYPH, THEME, blend, folderColors, nodeColor } from "./render.ts";
import {
  FOV,
  OrbitCamera,
  SceneUnavailableError,
  buildSceneModel,
  buildThreeScene,
  fitDistance,
  labelPriority,
  neighborIds,
  pickCell,
  placeLabels,
  projectPoint,
  truncateLabel,
  type SceneModel,
  type ScreenPoint,
  type ThreeScene,
} from "./scene.ts";
import { BufferSink } from "./tui.ts";
import { BOTTOM_ROWS, TOP_ROWS, clamp, type ViewState } from "./view.ts";

const errMsg = (e: unknown): string => (e instanceof Error ? e.message : String(e));

/** Owns the orbit camera, selection and the THREE scene; the overlay and key handler drive it. */
class SceneApp {
  readonly orbit: OrbitCamera;
  readonly ts: ThreeScene;
  readonly colors: Map<string, string>;
  dragging = false;
  /** Projected, in-viewport nodes from the last drawn frame (used for picking). */
  points: ScreenPoint[] = [];

  constructor(
    readonly state: ViewState,
    readonly model: SceneModel,
    three: typeof import("@opentui/three"),
  ) {
    this.orbit = new OrbitCamera(fitDistance(model.extent), model.extent);
    this.ts = buildThreeScene(three.THREE, model, state.selected);
    this.colors = folderColors(state.graph.nodes);
    this.sync();
  }

  sync(): void {
    this.ts.syncCamera(this.orbit);
  }

  frame(dtMs: number): void {
    if (!this.dragging) this.orbit.tick(dtMs);
    this.sync();
  }

  select(delta: number): void {
    const n = this.state.order.length;
    if (n === 0) return;
    this.state.selected = (((this.state.selected + delta) % n) + n) % n;
    this.ts.setSelected(this.state.selected);
    const id = this.state.selectedNode?.id;
    if (id && !this.points.some((p) => p.id === id)) this.focusSelected();
  }

  selectId(id: string): void {
    const i = this.state.order.findIndex((n) => n.id === id);
    if (i < 0) return;
    this.state.selected = i;
    this.ts.setSelected(i);
  }

  focusSelected(): void {
    const node = this.state.selectedNode && this.model.byId.get(this.state.selectedNode.id);
    if (node) this.orbit.focus(node.pos);
    this.sync();
  }

  reset(): void {
    this.orbit.reset();
    this.sync();
  }
}

/** Transparent full-screen UI layer: labels, selection brackets, legend, status and footer. */
class SceneOverlay extends Renderable {
  private dragX = 0;
  private dragY = 0;
  private dragMoved = false;
  private dragPan = false;

  constructor(
    ctx: RenderContext,
    private readonly app: SceneApp,
    private readonly redraw: () => void,
  ) {
    // Absolute so it overlays the ThreeRenderable instead of being stacked below it by flex layout.
    super(ctx, { id: "wiki-graph-3d-ui", position: "absolute", left: 0, top: 0, width: "100%", height: "100%", zIndex: 10 });
    this.onMouseDown = (e: MouseEvent) => {
      this.dragX = e.x;
      this.dragY = e.y;
      this.dragMoved = false;
      this.dragPan = e.modifiers.shift || e.button === 2;
      this.app.dragging = true;
    };
    this.onMouseDrag = (e: MouseEvent) => {
      const dx = e.x - this.dragX;
      const dy = e.y - this.dragY;
      if (dx === 0 && dy === 0) return;
      this.dragMoved = true;
      if (this.dragPan) this.app.orbit.pan(-dx, -dy);
      else this.app.orbit.rotate(dx, dy);
      this.dragX = e.x;
      this.dragY = e.y;
      this.app.sync();
      this.redraw();
    };
    this.onMouseUp = (e: MouseEvent) => {
      this.app.dragging = false;
      if (this.dragMoved) return;
      const id = pickCell(this.app.points, e.x, e.y);
      if (id) {
        this.app.selectId(id);
        this.redraw();
      }
    };
    this.onMouseScroll = (e: MouseEvent) => {
      const dir = e.scroll?.direction;
      if (dir === "up") this.app.orbit.zoomBy(1.15);
      else if (dir === "down") this.app.orbit.zoomBy(1 / 1.15);
      else return;
      this.app.sync();
      this.redraw();
    };
  }

  protected override renderSelf(buffer: OptimizedBuffer): void {
    const w = buffer.width;
    const h = buffer.height;
    const { app } = this;
    const { state, model, orbit, ts, colors } = app;
    const sink = new BufferSink(buffer, w, h);
    const sel = state.selectedNode;
    const neighbors = neighborIds(model, sel?.id);
    const top = TOP_ROWS;
    const bottom = h - BOTTOM_ROWS - 1;

    // Project every node with the live THREE camera parameters.
    const visible: { id: string; x: number; y: number; depth: number }[] = [];
    for (const n of model.nodes) {
      const p = projectPoint(orbit, n.pos, ts.camera.fov || FOV, ts.camera.aspect, w, h);
      if (p && p.x >= 0 && p.x < w && p.y >= top && p.y <= bottom) visible.push({ id: n.id, ...p });
    }
    app.points = visible;
    const at = new Map(visible.map((p) => [p.id, p]));

    // Selection brackets.
    const sp = sel && at.get(sel.id);
    if (sp) {
      sink.put(sp.x - 2, sp.y, "[", THEME.hi, THEME.selBg, true);
      sink.put(sp.x + 2, sp.y, "]", THEME.hi, THEME.selBg, true);
    }

    // Labels, faded with distance from the camera.
    const near = orbit.distance - model.extent;
    const span = 2 * model.extent + 1;
    const cands = visible.map((p) => {
      const node = model.byId.get(p.id)!;
      const d = state.degree.get(p.id);
      const isSel = p.id === sel?.id;
      return {
        id: p.id,
        text: truncateLabel(node.label, isSel || node.kind !== "leaf" ? 28 : 22),
        x: p.x,
        y: p.y,
        priority: labelPriority(node, sel?.id, neighbors, (d?.in ?? 0) + (d?.out ?? 0)),
      };
    });
    for (const l of placeLabels(cands, { left: 0, right: w, top, bottom })) {
      const node = model.byId.get(l.id)!;
      const p = at.get(l.id)!;
      const isSel = l.id === sel?.id;
      const fade = clamp(1.15 - (p.depth - near) / span, 0.45, 1);
      const base = nodeColor(state.byId.get(l.id)!, colors);
      const color = isSel ? THEME.hi : blend(node.kind === "leaf" ? blend(base, THEME.bg, 0.85) : base, THEME.bg, fade);
      sink.text(l.x, l.y, l.text, color, isSel ? THEME.selBg : THEME.bg, isSel || node.kind !== "leaf");
    }

    this.drawChrome(sink, w, h);
  }

  private drawChrome(sink: BufferSink, w: number, h: number): void {
    const { app } = this;
    const { state, orbit, colors } = app;
    const g = state.graph;
    const indexes = g.nodes.filter((n) => n.kind === "index" || n.kind === "root").length;

    sink.fill(0, 0, w, 1, THEME.bar);
    sink.text(1, 0, "wiki-graph", THEME.hi, THEME.bar, true);
    sink.text(12, 0, `wiki/${g.rootId}`, THEME.text, THEME.bar);
    const stats = `3D · spin ${orbit.autoRotate ? "on" : "off"} · ${g.nodes.length} nodes · ${g.edges.length} edges · ${indexes} indexes · ${g.unresolved.length} unresolved`;
    sink.text(Math.max(12 + g.rootId.length + 8, w - stats.length - 1), 0, stats, THEME.dim, THEME.bar);

    sink.fill(0, 1, w, 1, THEME.bg);
    let lx = 1;
    for (const [role, label] of [["root", "root"], ["index", "index"], ["leaf", "doc"], ["missing", "missing"]] as const) {
      const col = role === "root" ? THEME.root : role === "missing" ? THEME.missing : THEME.text;
      sink.text(lx, 1, GLYPH[role], col, THEME.bg, true);
      sink.text(lx + 2, 1, label, THEME.dim, THEME.bg);
      lx += label.length + 5;
    }
    lx += 1;
    for (const [folder, color] of colors) {
      const name = folder === "" ? "wiki/" : `${folder}/`;
      if (lx + name.length + 3 >= w) break;
      sink.text(lx, 1, "●", color, THEME.bg);
      sink.text(lx + 2, 1, name, THEME.dim, THEME.bg);
      lx += name.length + 4;
    }

    sink.fill(0, h - 2, w, 1, THEME.bg);
    const sel = state.selectedNode;
    if (sel) {
      const d = state.degree.get(sel.id);
      const where = sel.kind === "missing" ? `unresolved link "${sel.label}"` : `wiki/${sel.id}`;
      const info = `● ${where} · ${sel.kind} · depth ${sel.depth} · in ${d?.in ?? 0} out ${d?.out ?? 0}`;
      sink.text(1, h - 2, truncateLabel(info, w - 2), nodeColor(sel, colors), THEME.bg, true);
    }
    sink.fill(0, h - 1, w, 1, THEME.bar);
    sink.text(
      1,
      h - 1,
      truncateLabel(
        "drag rotate · shift-drag/arrows pan · a/d w/s rotate · +/- wheel zoom · r reset · space spin · Tab/click select · c focus · q quit",
        w - 2,
      ),
      THEME.dim,
      THEME.bar,
    );
  }
}

/**
 * Initialize WebGPU once up front: ThreeRenderable initializes lazily on its first frame and only
 * logs failures, which would leave a silent blank screen. Throws SceneUnavailableError instead.
 */
async function probeWebGPU(three: typeof import("@opentui/three"), renderer: CliRenderer): Promise<void> {
  const probe = new three.ThreeCliRenderer(renderer, { width: 8, height: 4 });
  try {
    await probe.init();
  } catch (cause) {
    throw new SceneUnavailableError(`WebGPU initialization failed: ${errMsg(cause)}`, { cause });
  } finally {
    try {
      probe.destroy();
    } catch {
      // best effort: the probe's device is not needed again
    }
  }
}

export async function runScene3D(state: ViewState, seed: number): Promise<void> {
  let three: typeof import("@opentui/three");
  try {
    three = await import("@opentui/three");
  } catch (cause) {
    throw new SceneUnavailableError(
      `could not load @opentui/three (${errMsg(cause)}). It needs Bun >= 1.3.14 and the optional bun-webgpu binary.`,
      { cause },
    );
  }

  const renderer = await createCliRenderer({
    exitOnCtrlC: true,
    useMouse: true,
    screenMode: "alternate-screen",
    targetFps: 30,
  });

  let app: SceneApp;
  try {
    await probeWebGPU(three, renderer);
    app = new SceneApp(state, buildSceneModel(state.graph, state.pos, seed), three);
  } catch (err) {
    renderer.destroy(); // restore the terminal before the caller prints its diagnostic
    throw err instanceof SceneUnavailableError
      ? err
      : new SceneUnavailableError(`3D scene setup failed: ${errMsg(err)}`, { cause: err });
  }

  const engine = new three.ThreeRenderable(renderer, {
    id: "wiki-graph-3d",
    width: "100%",
    height: "100%",
    scene: app.ts.scene,
    camera: app.ts.camera,
    renderer: { backgroundColor: RGBA.fromHex(THEME.bg) },
    autoAspect: true,
  });
  renderer.root.add(engine);
  const overlay = new SceneOverlay(renderer, app, () => renderer.requestRender());
  renderer.root.add(overlay);

  renderer.setFrameCallback(async (dt) => {
    app.frame(dt);
  });

  const quit = () => {
    renderer.destroy();
    process.exit(0);
  };

  renderer.keyInput.on("keypress", (key) => {
    const name = key.name;
    const seq = key.sequence;
    const o = app.orbit;
    if (name === "q" || name === "escape") return quit();
    if (name === "tab") app.select(key.shift ? -1 : 1);
    else if (name === "left" || name === "h") o.pan(-4, 0);
    else if (name === "right" || name === "l") o.pan(4, 0);
    else if (name === "up" || name === "k") o.pan(0, -2);
    else if (name === "down" || name === "j") o.pan(0, 2);
    else if (name === "a") o.rotateBy(-0.15, 0);
    else if (name === "d") o.rotateBy(0.15, 0);
    else if (name === "w") o.rotateBy(0, 0.12);
    else if (name === "s") o.rotateBy(0, -0.12);
    else if (seq === "+" || seq === "=") o.zoomBy(1.2);
    else if (seq === "-" || seq === "_") o.zoomBy(1 / 1.2);
    else if (name === "r" || name === "f" || name === "0") app.reset();
    else if (name === "space" || seq === " ") o.toggleAutoRotate();
    else if (name === "c" || name === "return") app.focusSelected();
    else return;
    app.sync();
    renderer.requestRender();
  });

  renderer.start();
}
