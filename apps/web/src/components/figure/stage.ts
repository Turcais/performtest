import {
  AmbientLight, Bone, BufferAttribute, BufferGeometry, CanvasTexture, Color, DirectionalLight, DoubleSide, FrontSide, Group, HemisphereLight,
  LinearFilter, LinearMipmapLinearFilter, Matrix4, Mesh, MeshBasicMaterial, MeshStandardMaterial, NoColorSpace, NeutralToneMapping, OrthographicCamera, PCFShadowMap, PlaneGeometry, Scene, Skeleton,
  SkinnedMesh, SRGBColorSpace, Texture, WebGLRenderer, type Material,
} from "three";
import { Motion, Rig, sampler, soleDrop, type FigureTrack, type RigData } from "./rig";

/** Sahne tuvali (viewBox) ve zemin çizgisi: olcut/gorseller/cizim.py TG_TUVAL, TG_ZEMIN. */
export const VIEW = { width: 260, height: 140, ground: 116 } as const;
const BASE = "/figure/";
/** Model dosyaları değişince artırılır: tarayıcı eskisini bir hafta saklar. */
const VERSION = 1;

interface Slice { at: number; n: number; type: string }
interface MeshData { name: string; position: Slice; normal: Slice; uv: Slice; bone: Slice; weight: Slice; index: Slice; dressed?: number }
interface Model { rig: Rig; geometry: Map<string, BufferGeometry>; dressed: number; textures: Record<string, Texture> }

let pending: Promise<Model> | null = null;

/** Model bir kez iner; hata olursa sonraki istek yeniden dener. */
export function loadModel(): Promise<Model> {
  pending ??= fetchModel().catch((e: unknown) => { pending = null; throw e; });
  return pending;
}

async function fetchModel(): Promise<Model> {
  const names = ["skin", "cloth", "shoes", "hair", "eyes", "brows", "lashes"];
  const [response, ...images] = await Promise.all([fetch(`${BASE}athlete.bin?v=${VERSION}`), ...names.map((n) => loadTexture(`${BASE}${n}.webp?v=${VERSION}`, n))]);
  if (!response.ok) throw new Error(`figure ${response.status}`);
  const buffer = await response.arrayBuffer();
  const size = new DataView(buffer).getUint32(0, true);
  const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 4, size))) as RigData & { meshes: MeshData[] };
  const start = 4 + size;
  const geometry = new Map<string, BufferGeometry>();
  let dressed = 0;
  for (const m of head.meshes) {
    const at = (s: Slice) => start + s.at;
    const g = new BufferGeometry();
    const raw = new Int16Array(buffer, at(m.position), m.position.n);
    g.setAttribute("position", new BufferAttribute(Float32Array.from(raw, (v) => v / 256), 3));
    g.setAttribute("normal", new BufferAttribute(new Int8Array(buffer, at(m.normal), m.normal.n), 3, true));
    g.setAttribute("uv", new BufferAttribute(new Uint16Array(buffer, at(m.uv), m.uv.n), 2, true));
    g.setAttribute("skinIndex", new BufferAttribute(new Uint8Array(buffer, at(m.bone), m.bone.n), 4));
    g.setAttribute("skinWeight", new BufferAttribute(new Uint8Array(buffer, at(m.weight), m.weight.n), 4, true));
    g.setIndex(new BufferAttribute(new Uint16Array(buffer, at(m.index), m.index.n), 1));
    geometry.set(m.name, g);
    if (m.dressed) dressed = m.dressed;
  }
  const body = geometry.get("body")!;
  const covered = body.clone();
  covered.setDrawRange(0, dressed);
  geometry.set("bodyDressed", covered);
  return { rig: new Rig(head), geometry, dressed, textures: Object.fromEntries(names.map((n, i) => [n, images[i] as Texture])) };
}

function loadTexture(url: string, name: string): Promise<Texture> {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => {
      const t = new Texture(image);
      t.colorSpace = name === "cloth" ? NoColorSpace : SRGBColorSpace;
      t.minFilter = LinearMipmapLinearFilter;
      t.magFilter = LinearFilter;
      t.anisotropy = 4;
      t.needsUpdate = true;
      resolve(t);
    };
    image.onerror = () => reject(new Error(url));
    image.src = url;
  });
}

/** Tema renkleri (packages/tokens testVisual → --tg-*). */
export type FigureColors = (name: "forma" | "formagolge" | "sort" | "rakip" | "rakipgolge" | "taban" | "murekkep" | "ayakkabi") => string;

interface Actor { track: FigureTrack; group: Group; bones: Bone[]; shadow: Mesh; floor: number; motion: Motion }

export class Stage {
  private readonly renderer: WebGLRenderer;
  private readonly scene = new Scene();
  private readonly camera = new OrthographicCamera(0, VIEW.width, 0, -VIEW.height, -400, 400);
  private actors: Actor[] = [];
  private materials: Material[] = [];
  private readonly model: Model;

  constructor(canvas: HTMLCanvasElement, model: Model) {
    this.model = model;
    this.renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: "low-power" });
    this.renderer.setClearColor(0, 0);
    this.renderer.toneMapping = NeutralToneMapping;
    this.renderer.toneMappingExposure = 1.02;
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = PCFShadowMap;
    this.camera.position.set(0, 0, 0);
    this.scene.add(new HemisphereLight(0xffffff, 0xb9a898, 1.55), new AmbientLight(0xffffff, 0.35));
    const key = new DirectionalLight(0xfff4e6, 2.5);
    key.position.set(VIEW.width / 2 + 70, 90, 150);
    key.target.position.set(VIEW.width / 2, -70, 0);
    key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    Object.assign(key.shadow.camera, { left: -140, right: 140, top: 90, bottom: -90, near: 1, far: 400 });
    key.shadow.bias = -0.0012;
    key.shadow.normalBias = 0.35;
    key.shadow.radius = 3;
    const rim = new DirectionalLight(0xdfeaff, 1.1);
    rim.position.set(-120, 60, -130);
    this.scene.add(key, key.target, rim, rim.target);
  }

  setFigures(tracks: FigureTrack[], duration: number, color: FigureColors): void {
    this.clear();
    for (const track of tracks) this.actors.push(this.actor(track, duration, color));
  }

  private material(options: ConstructorParameters<typeof MeshStandardMaterial>[0]): MeshStandardMaterial {
    const m = new MeshStandardMaterial({ metalness: 0, ...options });
    this.materials.push(m);
    return m;
  }

  private actor(track: FigureTrack, duration: number, color: FigureColors): Actor {
    const { rig, geometry, textures } = this.model;
    const group = new Group();
    group.matrixAutoUpdate = false;
    const bones = rig.data.bones.map(() => new Bone());
    const inverses = rig.data.joints.map(([x, y, z]) => new Matrix4().makeTranslation(-x, -y, -z));
    for (const b of bones) group.add(b);
    const skeleton = new Skeleton(bones, inverses);
    const ghost = track.role === "iz";
    const partner = track.role === "partner";
    const cloth = (c: string) => this.material({ color: new Color(c), roughness: 0.82, normalMap: textures.cloth, side: DoubleSide });
    const parts: [string, () => MeshStandardMaterial][] = [
      [track.water ? "body" : "bodyDressed", () => this.material({ map: textures.skin, roughness: 0.58 })],
      ["eyes", () => this.material({ map: textures.eyes, roughness: 0.25 })],
      ["brows", () => this.material({ map: textures.brows, alphaTest: 0.35, side: DoubleSide, roughness: 0.9 })],
      ["lashes", () => this.material({ map: textures.lashes, alphaTest: 0.35, side: DoubleSide, roughness: 0.9 })],
      ...(track.water
        ? ([["trunks", () => cloth(color("sort"))], ["cap", () => this.material({ color: new Color(color("taban")), roughness: 0.4 })]] as [string, () => MeshStandardMaterial][])
        : ([["shirt", () => cloth(color(partner ? "rakip" : "forma"))], ["shorts", () => cloth(color("sort"))],
            ["socks", () => this.material({ color: 0xf2f3f5, roughness: 0.95 })], ["shoes", () => this.material({ map: textures.shoes, roughness: 0.6, side: FrontSide })],
            ["hair", () => this.material({ map: textures.hair, color: partner ? 0x6d5a50 : 0xc9b3a4, alphaTest: 0.4, side: DoubleSide, roughness: 0.75 })]] as [string, () => MeshStandardMaterial][])),
    ];
    const add = (name: string, m: Material, order: number) => {
      const mesh = new SkinnedMesh(geometry.get(name)!, m);
      mesh.frustumCulled = false;
      mesh.renderOrder = order;
      mesh.castShadow = !ghost;
      mesh.receiveShadow = !ghost;
      mesh.bind(skeleton, new Matrix4());
      group.add(mesh);
    };
    if (ghost) {                                  // önceki anın izi: tek renk, soluk; iç parçalar görünmesin diye önce derinlik
      const depth = new MeshBasicMaterial({ colorWrite: false, side: DoubleSide });
      const flat = new MeshBasicMaterial({ color: new Color(color("murekkep")), transparent: true, opacity: 0.2, side: DoubleSide, depthWrite: false, toneMapped: false });
      this.materials.push(depth, flat);
      for (const name of [track.water ? "body" : "bodyDressed", ...(track.water ? [] : ["shirt", "shorts", "shoes"])]) { add(name, depth, -3); add(name, flat, -2); }
      flat.stencilWrite = false;
    } else for (const [name, make] of parts) add(name, make(), 0);
    this.scene.add(group);
    const shadow = new Mesh(new PlaneGeometry(1, 1), new MeshBasicMaterial({ map: blob(), transparent: true, depthWrite: false, toneMapped: false }));
    this.materials.push(shadow.material as Material);
    shadow.renderOrder = -5;
    shadow.visible = false;
    this.scene.add(shadow);
    const floor = floorOf(track);
    return { track, group, bones, shadow, floor, motion: new Motion(rig, track, floor, duration) };
  }

  /** Tuval boyu (CSS pikseli) ve sahne anı (0–1). */
  render(width: number, height: number, t: number): void {
    const ratio = Math.min(2, Math.max(1, window.devicePixelRatio || 1));
    if (this.renderer.getPixelRatio() !== ratio) this.renderer.setPixelRatio(ratio);
    const { width: w, height: h } = this.renderer.domElement;
    if (w !== Math.floor(width * ratio) || h !== Math.floor(height * ratio)) this.renderer.setSize(width, height, false);
    const place = new Matrix4(), part = new Matrix4();
    for (const a of this.actors) {
      const p = a.motion.sample(t);
      p.bones.forEach((b, i) => { a.bones[i]!.position.copy(b.position); a.bones[i]!.quaternion.copy(b.quaternion); });
      place.makeTranslation(p.x, -p.y, a.track.role === "partner" ? -2 : a.track.role === "iz" ? -60 : 0);
      if (p.roll) place.multiply(part.makeRotationZ(-p.roll));
      place.multiply(part.makeScale(p.scale * p.stretch, p.scale, p.scale)).multiply(part.makeRotationX(0.07)).multiply(part.makeRotationY(p.yaw));
      a.group.matrix.copy(place);
      const v = sampler(a.track, t);
      const lift = Math.max(0, a.floor - v("y")) / (45 * p.scale);
      const near = !a.track.water && a.track.role !== "iz" && Math.abs(a.floor - VIEW.ground) < 6 && !p.roll;
      a.shadow.visible = near;
      if (near) {
        const long = 30 + 34 * Math.min(1, Math.abs(Math.sin((v("g") * Math.PI) / 180)));
        a.shadow.position.set(p.x + Math.sin((v("g") * Math.PI) / 180) * 14 * p.scale * Math.sign(v("turn") || 1), -a.floor - 0.4, -100);
        a.shadow.scale.set(long * p.scale, 5 * p.scale, 1);
        (a.shadow.material as MeshBasicMaterial).opacity = Math.max(0.1, 0.4 - 0.22 * Math.max(0, lift - 1) * 4);
      }
    }
    this.renderer.render(this.scene, this.camera);
  }

  private clear(): void {
    for (const a of this.actors) { this.scene.remove(a.group, a.shadow); a.shadow.geometry.dispose(); a.group.traverse((o) => { if (o instanceof SkinnedMesh) o.skeleton.dispose(); }); }
    for (const m of this.materials) m.dispose();
    this.actors = [];
    this.materials = [];
  }

  dispose(): void { this.clear(); this.renderer.dispose(); this.renderer.forceContextLoss(); }
}

/** Ayak tabanının indiği en alt nokta (sahne y'si). */
export function floorOf(track: FigureTrack): number {
  let low = -Infinity;
  const r = (d: number) => (d * Math.PI) / 180;
  for (const t of track.t) {
    const v = sampler(track, t), s = v("s");
    for (const i of ["1", "2"]) {
      const size = track.view === "side" ? 1 : v("leg" + i);
      low = Math.max(low, v("y") + s * (size * (21.1 * Math.cos(r(v("u" + i))) + 20.8 * Math.cos(r(v("b" + i)))) + (track.view === "side" ? soleDrop(v("a" + i), 3.2) : 3.2)));
    }
  }
  return Math.abs(low - VIEW.ground) < 9 ? VIEW.ground : low;   // zemin çizgisine yakınsa zemin odur
}

let shade: CanvasTexture | null = null;
function blob(): CanvasTexture {
  if (shade) return shade;
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d")!;
  const r = g.createRadialGradient(32, 32, 2, 32, 32, 32);
  r.addColorStop(0, "rgba(0,0,0,1)");
  r.addColorStop(1, "rgba(0,0,0,0)");
  g.fillStyle = r;
  g.fillRect(0, 0, 64, 64);
  shade = new CanvasTexture(c);
  return shade;
}
