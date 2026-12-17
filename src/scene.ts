import type * as T from "three";
import { mulberry32, type Point } from "./layout.ts";
import { THEME, blend, folderColors, nodeColor } from "./render.ts";
import { clamp } from "./view.ts";
import type { NodeKind, WikiGraph } from "./wiki.ts";

/**
 * Backend-neutral 3D scene model, orbit camera, projection and label placement.
 * Nothing here touches @opentui/* or WebGPU at runtime (`three` is imported as a type only),
 * so it is unit-testable; `tui3d.ts` wires it to ThreeRenderable.
 */

export const FOV = 50;
const DEG = Math.PI / 180;
const HOME_YAW = 0.6;
const HOME_PITCH = 0.4;
const MAX_PITCH = 1.45;

export class SceneUnavailableError extends Error {
  constructor(message: string, options?: { cause?: unknown }) {
    super(message, options);
    this.name = "SceneUnavailableError";
  }
}

export interface Vec3 {
  x: number;
  y: number;
  z: number;
}

export interface SceneNode {
  id: string;
  label: string;
  kind: NodeKind;
  /** `#rrggbb` fill color (leaf docs are slightly dimmed like in 2D). */
  color: string;
  radius: number;
  pos: Vec3;
}

export interface SceneEdge {
  from: SceneNode;
  to: SceneNode;
}

export interface SceneModel {
  nodes: SceneNode[];
  byId: Map<string, SceneNode>;
  edges: SceneEdge[];
  /** Largest distance of any node from the origin (the root). */
  extent: number;
}

const RADIUS: Record<NodeKind, number> = { root: 0.75, index: 0.55, leaf: 0.32, missing: 0.4 };

/**
 * Lift the 2D force layout into 3D. x/y come from the layout untouched; z is a deterministic,
 * seeded offset that alternates sides per folder and grows with tree depth, so folders form
 * clusters at different depths and the structure reads when orbiting.
 */
export function buildSceneModel(graph: WikiGraph, pos: Map<string, Point>, seed = 42): SceneModel {
  const rand = mulberry32((seed ^ 0x9e3779b9) >>> 0);
  const folders = [...new Set(graph.nodes.map((n) => n.folder))].sort();
  const colors = folderColors(graph.nodes);
  const byId = new Map<string, SceneNode>();
  const nodes: SceneNode[] = [];
  let extent = 0;
  for (const n of graph.nodes) {
    const p = pos.get(n.id) ?? { x: 0, y: 0 };
    const side = folders.indexOf(n.folder) % 2 === 0 ? 1 : -1;
    const z = n.kind === "root" ? 0 : side * (0.5 + rand() * 0.5) * n.depth * 1.4 + (rand() - 0.5) * 1.2;
    const base = nodeColor(n, colors);
    const node: SceneNode = {
      id: n.id,
      label: n.label,
      kind: n.kind,
      color: n.kind === "leaf" ? blend(base, THEME.bg, 0.9) : base,
      radius: RADIUS[n.kind],
      pos: { x: p.x, y: p.y, z },
    };
    extent = Math.max(extent, Math.hypot(node.pos.x, node.pos.y, node.pos.z));
    byId.set(node.id, node);
    nodes.push(node);
  }
  const edges: SceneEdge[] = [];
  for (const e of graph.edges) {
    const from = byId.get(e.from);
    const to = byId.get(e.to);
    if (from && to) edges.push({ from, to });
  }
  return { nodes, byId, edges, extent };
}

/** Camera distance at which a sphere of the given radius fits the (narrower) vertical FOV. */
export function fitDistance(extent: number): number {
  return ((extent + 1) / Math.sin((FOV * DEG) / 2)) * 1.05;
}

/** Yaw/pitch/distance orbit around a movable target. Pure state; no THREE objects. */
export class OrbitCamera {
  yaw = HOME_YAW;
  pitch = HOME_PITCH;
  distance: number;
  readonly target: Vec3 = { x: 0, y: 0, z: 0 };
  autoRotate = true;
  readonly minDistance: number;
  readonly maxDistance: number;

  constructor(
    readonly homeDistance: number,
    readonly extent: number,
  ) {
    this.distance = homeDistance;
    this.minDistance = Math.max(1.5, homeDistance * 0.1);
    this.maxDistance = homeDistance * 4;
  }

  position(): Vec3 {
    const cp = Math.cos(this.pitch);
    return {
      x: this.target.x + this.distance * cp * Math.sin(this.yaw),
      y: this.target.y + this.distance * Math.sin(this.pitch),
      z: this.target.z + this.distance * cp * Math.cos(this.yaw),
    };
  }

  /** Unit view direction (camera -> target). */
  forward(): Vec3 {
    const cp = Math.cos(this.pitch);
    return { x: -cp * Math.sin(this.yaw), y: -Math.sin(this.pitch), z: -cp * Math.cos(this.yaw) };
  }

  right(): Vec3 {
    return { x: Math.cos(this.yaw), y: 0, z: -Math.sin(this.yaw) };
  }

  up(): Vec3 {
    const sp = Math.sin(this.pitch);
    return { x: -Math.sin(this.yaw) * sp, y: Math.cos(this.pitch), z: -Math.cos(this.yaw) * sp };
  }

  /** Rotate by screen cells (dragging right turns the scene right; cells are ~2x taller than wide). */
  rotate(dxCells: number, dyCells: number): void {
    this.yaw -= dxCells * 0.06;
    this.pitch = clamp(this.pitch + dyCells * 0.1, -MAX_PITCH, MAX_PITCH);
  }

  rotateBy(dyaw: number, dpitch: number): void {
    this.yaw += dyaw;
    this.pitch = clamp(this.pitch + dpitch, -MAX_PITCH, MAX_PITCH);
  }

  /** Factor > 1 zooms in (moves closer), matching the 2D `zoomBy`. */
  zoomBy(factor: number): void {
    this.distance = clamp(this.distance / factor, this.minDistance, this.maxDistance);
  }

  /** Pan the target in the view plane by screen cells (same sign convention as 2D pan). */
  pan(dxCells: number, dyCells: number): void {
    const unit = this.distance * 0.025;
    const r = this.right();
    const u = this.up();
    this.target.x += (r.x * dxCells - u.x * dyCells) * unit;
    this.target.y += (r.y * dxCells - u.y * dyCells) * unit;
    this.target.z += (r.z * dxCells - u.z * dyCells) * unit;
    const len = Math.hypot(this.target.x, this.target.y, this.target.z);
    const max = this.extent + 2;
    if (len > max) {
      const s = max / len;
      this.target.x *= s;
      this.target.y *= s;
      this.target.z *= s;
    }
  }

  focus(p: Vec3): void {
    this.target.x = p.x;
    this.target.y = p.y;
    this.target.z = p.z;
  }

  /** Reset view (not the auto-rotate toggle). */
  reset(): void {
    this.yaw = HOME_YAW;
    this.pitch = HOME_PITCH;
    this.distance = this.homeDistance;
    this.focus({ x: 0, y: 0, z: 0 });
  }

  toggleAutoRotate(): boolean {
    this.autoRotate = !this.autoRotate;
    return this.autoRotate;
  }

  /** Advance auto-rotation; `dtMs` is the frame delta in milliseconds. */
  tick(dtMs: number): void {
    if (!this.autoRotate) return;
    this.yaw += (Math.min(Math.max(dtMs, 0), 100) / 1000) * 0.35;
  }
}

export interface Projected {
  /** Terminal cell. */
  x: number;
  y: number;
  /** Distance along the view direction. */
  depth: number;
}

/** Perspective-project a world point to a terminal cell; undefined when behind the camera. */
export function projectPoint(
  cam: OrbitCamera,
  p: Vec3,
  fovDeg: number,
  aspect: number,
  cols: number,
  rows: number,
): Projected | undefined {
  const pos = cam.position();
  const d = { x: p.x - pos.x, y: p.y - pos.y, z: p.z - pos.z };
  const f = cam.forward();
  const depth = d.x * f.x + d.y * f.y + d.z * f.z;
  if (depth <= 0.05) return undefined;
  const r = cam.right();
  const u = cam.up();
  const t = Math.tan((fovDeg * DEG) / 2);
  const ndcX = (d.x * r.x + d.y * r.y + d.z * r.z) / (depth * t * aspect);
  const ndcY = (d.x * u.x + d.y * u.y + d.z * u.z) / (depth * t);
  return {
    x: Math.floor((ndcX * 0.5 + 0.5) * cols),
    y: Math.floor((0.5 - ndcY * 0.5) * rows),
    depth,
  };
}

export interface ScreenPoint {
  id: string;
  x: number;
  y: number;
  depth: number;
}

/** Nearest projected node to a cell (same cell tolerance as the 2D picker); nearer depth wins ties. */
export function pickCell(points: ScreenPoint[], sx: number, sy: number): string | undefined {
  let best: ScreenPoint | undefined;
  let bestD = Infinity;
  for (const p of points) {
    const ddx = Math.abs(p.x - sx);
    const ddy = Math.abs(p.y - sy);
    if (ddx > 3 || ddy > 1) continue;
    const d = ddx / 2 + ddy + p.depth * 1e-6;
    if (d < bestD) {
      bestD = d;
      best = p;
    }
  }
  return best?.id;
}

export function truncateLabel(s: string, max: number): string {
  return s.length <= max ? s : `${s.slice(0, Math.max(1, max - 1))}…`;
}

export function neighborIds(model: SceneModel, id: string | undefined): Set<string> {
  const out = new Set<string>();
  if (!id) return out;
  for (const e of model.edges) {
    if (e.from.id === id) out.add(e.to.id);
    if (e.to.id === id) out.add(e.from.id);
  }
  return out;
}

/** Same priority order as the 2D renderer: selected, root, neighbors, index, missing, then degree. */
export function labelPriority(
  node: SceneNode,
  selectedId: string | undefined,
  neighbors: Set<string>,
  degree: number,
): number {
  if (node.id === selectedId) return 1000;
  if (node.kind === "root") return 900;
  if (neighbors.has(node.id)) return 500 + degree;
  if (node.kind === "index") return 400 + degree;
  if (node.kind === "missing") return 300;
  return degree;
}

export interface LabelCandidate {
  id: string;
  text: string;
  /** Cell of the node this label belongs to. */
  x: number;
  y: number;
  priority: number;
}

export interface PlacedLabel {
  id: string;
  text: string;
  x: number;
  y: number;
}

export interface Bounds {
  left: number;
  right: number;
  top: number;
  bottom: number;
}

/** Greedy, collision-free label placement (right, left, above, below of each node). */
export function placeLabels(cands: LabelCandidate[], b: Bounds): PlacedLabel[] {
  const occupied = new Set<number>();
  const key = (x: number, y: number) => y * 10000 + x;
  for (const c of cands) for (let dx = -1; dx <= 1; dx++) occupied.add(key(c.x + dx, c.y));
  const placed: PlacedLabel[] = [];
  for (const c of [...cands].sort((a, z) => z.priority - a.priority)) {
    const len = c.text.length;
    const spots = [
      { x: c.x + 2, y: c.y },
      { x: c.x - 1 - len, y: c.y },
      { x: c.x - Math.floor(len / 2), y: c.y - 1 },
      { x: c.x - Math.floor(len / 2), y: c.y + 1 },
    ];
    for (const s of spots) {
      if (s.x < b.left || s.x + len > b.right || s.y < b.top || s.y > b.bottom) continue;
      let free = true;
      for (let i = -1; i <= len && free; i++) if (occupied.has(key(s.x + i, s.y))) free = false;
      if (!free) continue;
      for (let i = -1; i <= len; i++) occupied.add(key(s.x + i, s.y));
      placed.push({ id: c.id, text: c.text, x: s.x, y: s.y });
      break;
    }
  }
  return placed;
}

export interface ThreeScene {
  scene: T.Scene;
  camera: T.PerspectiveCamera;
  /** Highlight a node (halo) and the edges touching it. */
  setSelected(index: number): void;
  /** Copy the orbit state onto the THREE camera. */
  syncCamera(cam: OrbitCamera): void;
}

type ThreeNS = typeof import("three");

/**
 * Build the THREE scene (meshes for nodes, one LineSegments for edges, a selection halo).
 * `THREE` is injected (the instance re-exported by @opentui/three) so a single copy of three is used.
 */
export function buildThreeScene(THREE: ThreeNS, model: SceneModel, selected: number): ThreeScene {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(FOV, 2, 0.1, 2000);

  const geometries: Record<NodeKind, T.BufferGeometry> = {
    root: new THREE.IcosahedronGeometry(1, 1),
    index: new THREE.OctahedronGeometry(1),
    leaf: new THREE.SphereGeometry(1, 14, 10),
    missing: new THREE.BoxGeometry(1.4, 1.4, 1.4),
  };
  for (const n of model.nodes) {
    const mesh = new THREE.Mesh(geometries[n.kind], new THREE.MeshBasicMaterial({ color: new THREE.Color(n.color) }));
    mesh.position.set(n.pos.x, n.pos.y, n.pos.z);
    mesh.scale.setScalar(n.radius);
    scene.add(mesh);
  }

  const edgePos = new Float32Array(model.edges.length * 6);
  const edgeCol = new Float32Array(model.edges.length * 6);
  const colorAttr = new THREE.BufferAttribute(edgeCol, 3);
  const base = model.edges.map((e) => new THREE.Color(blend(e.to.color, THEME.bg, 0.6)));
  const hi = new THREE.Color(THEME.hi);
  model.edges.forEach((e, i) => {
    edgePos.set([e.from.pos.x, e.from.pos.y, e.from.pos.z, e.to.pos.x, e.to.pos.y, e.to.pos.z], i * 6);
  });
  const edgeGeo = new THREE.BufferGeometry();
  edgeGeo.setAttribute("position", new THREE.BufferAttribute(edgePos, 3));
  edgeGeo.setAttribute("color", colorAttr);
  scene.add(new THREE.LineSegments(edgeGeo, new THREE.LineBasicMaterial({ vertexColors: true })));

  const halo = new THREE.Mesh(
    new THREE.SphereGeometry(1, 12, 8),
    new THREE.MeshBasicMaterial({ color: new THREE.Color(THEME.hi), wireframe: true }),
  );
  scene.add(halo);

  const setSelected = (index: number): void => {
    const node = model.nodes[index];
    halo.visible = !!node;
    if (node) {
      halo.position.set(node.pos.x, node.pos.y, node.pos.z);
      halo.scale.setScalar(node.radius * 1.9);
    }
    model.edges.forEach((e, i) => {
      const c = node && (e.from.id === node.id || e.to.id === node.id) ? hi : base[i]!;
      for (let v = 0; v < 2; v++) colorAttr.setXYZ(i * 2 + v, c.r, c.g, c.b);
    });
    colorAttr.needsUpdate = true;
  };
  setSelected(selected);

  return {
    scene,
    camera,
    setSelected,
    syncCamera(cam) {
      const p = cam.position();
      camera.position.set(p.x, p.y, p.z);
      camera.lookAt(cam.target.x, cam.target.y, cam.target.z);
      camera.updateMatrixWorld();
    },
  };
}
