import {
  createCliRenderer,
  RGBA,
  Renderable,
  TextAttributes,
  type MouseEvent,
  type OptimizedBuffer,
  type RenderContext,
} from "@opentui/core";
import { THEME, renderFrame, type Sink } from "./render.ts";
import type { ViewState } from "./view.ts";

const colorCache = new Map<string, RGBA>();
const rgba = (hex: string): RGBA => {
  let c = colorCache.get(hex);
  if (!c) {
    c = RGBA.fromHex(hex);
    colorCache.set(hex, c);
  }
  return c;
};

export class BufferSink implements Sink {
  constructor(
    private readonly buf: OptimizedBuffer,
    readonly width: number,
    readonly height: number,
  ) {}
  put(x: number, y: number, ch: string, fg: string, bg: string = THEME.bg, bold = false): void {
    if (x < 0 || y < 0 || x >= this.width || y >= this.height) return;
    this.buf.setCell(x, y, ch, rgba(fg), rgba(bg), bold ? TextAttributes.BOLD : 0);
  }
  text(x: number, y: number, s: string, fg: string, bg: string = THEME.bg, bold = false): void {
    if (y < 0 || y >= this.height) return;
    this.buf.drawText(s, x, y, rgba(fg), rgba(bg), bold ? TextAttributes.BOLD : 0);
  }
  fill(x: number, y: number, w: number, h: number, bg: string): void {
    this.buf.fillRect(x, y, w, h, rgba(bg));
  }
}

class GraphView extends Renderable {
  private needsFit = true;
  private lastW = 0;
  private lastH = 0;
  private dragX = 0;
  private dragY = 0;
  private dragMoved = false;

  constructor(
    ctx: RenderContext,
    private readonly state: ViewState,
  ) {
    super(ctx, { id: "wiki-graph", width: "100%", height: "100%" });
    this.onMouseDown = (e: MouseEvent) => {
      this.dragX = e.x;
      this.dragY = e.y;
      this.dragMoved = false;
    };
    this.onMouseDrag = (e: MouseEvent) => {
      const dx = e.x - this.dragX;
      const dy = e.y - this.dragY;
      if (dx === 0 && dy === 0) return;
      this.dragMoved = true;
      this.state.pan(-dx, -dy);
      this.dragX = e.x;
      this.dragY = e.y;
      this.requestRender();
    };
    this.onMouseUp = (e: MouseEvent) => {
      if (this.dragMoved) return;
      const id = this.state.pick(e.x, e.y, this.lastW, this.lastH);
      if (id) {
        this.state.selectId(id, this.lastW, this.lastH);
        this.requestRender();
      }
    };
    this.onMouseScroll = (e: MouseEvent) => {
      const dir = e.scroll?.direction;
      if (dir === "up") this.state.zoomBy(1.15);
      else if (dir === "down") this.state.zoomBy(1 / 1.15);
      else return;
      this.requestRender();
    };
  }

  fit(): void {
    this.needsFit = true;
    this.requestRender();
  }

  get size(): { w: number; h: number } {
    return { w: this.lastW, h: this.lastH };
  }

  protected override renderSelf(buffer: OptimizedBuffer): void {
    const w = buffer.width;
    const h = buffer.height;
    this.lastW = w;
    this.lastH = h;
    if (this.needsFit) {
      this.state.fit(w, h);
      this.needsFit = false;
    }
    renderFrame(new BufferSink(buffer, w, h), this.state);
  }
}

export async function runTui(state: ViewState): Promise<void> {
  const renderer = await createCliRenderer({
    exitOnCtrlC: true,
    useMouse: true,
    screenMode: "alternate-screen",
    targetFps: 30,
  });
  const view = new GraphView(renderer, state);
  renderer.root.add(view);

  const quit = () => {
    renderer.destroy();
    process.exit(0);
  };

  renderer.on("resize", () => view.fit());

  renderer.keyInput.on("keypress", (key) => {
    const { w, h } = view.size;
    const name = key.name;
    const seq = key.sequence;
    if (name === "q" || name === "escape") return quit();
    if (name === "tab") state.select(key.shift ? -1 : 1, w, h);
    else if (name === "left" || name === "h") state.pan(-4, 0);
    else if (name === "right" || name === "l") state.pan(4, 0);
    else if (name === "up" || name === "k") state.pan(0, -2);
    else if (name === "down" || name === "j") state.pan(0, 2);
    else if (seq === "+" || seq === "=") state.zoomBy(1.2);
    else if (seq === "-" || seq === "_") state.zoomBy(1 / 1.2);
    else if (name === "f" || name === "0") return view.fit();
    else return;
    renderer.requestRender();
  });

  renderer.start();
}
