import { Matrix4, Quaternion, Vector3 } from "three";

/**
 * Test sahnesindeki iki boyutlu hareketi (API: engine/figure.py) üç boyutlu bedene aktarır.
 *
 * Model uzayı: +x sporcunun solu, +y yukarı, +z ileri; birim sahne birimi (ayakta boy ≈ 90). Açılar sahnedeki gibi aşağıdan
 * ölçülür, + ileri. Beden doğal oranındadır; ayak ve tutunan el, sahnedeki noktaya ters kinematikle götürülür.
 */
export interface FigureTrack {
  role: "olculen" | "partner" | "iz";
  view: "side" | "front" | "back";
  water: boolean;
  /** Bütün figürün bir tur dönüşü (takla): başlangıç, bitiş (0–1), merkez. */
  spin: [number, number, number, number] | null;
  t: number[];
  /** Kanal → kare değerleri; hiç değişmeyen kanal tek sayıdır. */
  ch: Record<string, number | number[]>;
}

export interface RigData { bones: string[]; parents: number[]; joints: [number, number, number][]; ankle: number }
export interface BonePose { position: Vector3; quaternion: Quaternion }
export interface BodyPose { x: number; y: number; scale: number; yaw: number; stretch: number; roll: number; bones: BonePose[] }

const THIGH = 21.1, SHANK = 20.8, UPPER = 16, FORE = 15, TRUNK = 30, SCENE_ANKLE = 3.2, FRONT_SHOULDER = 7, FRONT_HIP = 3.7;
const PALM = 4.6, SEAT = 7;
/** Yandan görünüş tam profil değildir: biraz bize döner, iki kol ve iki bacak da görülür. */
export const VIEW_TURN = (17 * Math.PI) / 180;

const X = new Vector3(1, 0, 0), Y = new Vector3(0, 1, 0);
const rad = (d: number) => (d * Math.PI) / 180;
const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
const smooth = (v: number, a: number, b: number) => { const f = clamp((v - a) / (b - a), 0, 1); return f * f * (3 - 2 * f); };
/** Sahne açısı → yön (yan görünüş: z ileri, y yukarı). */
const sagittal = (angle: number, length = 1) => new Vector3(0, -Math.cos(rad(angle)) * length, Math.sin(rad(angle)) * length);

function basis(direction: Vector3, hinge: Vector3): Matrix4 {
  const d = direction.clone().normalize();
  const h = hinge.clone().addScaledVector(d, -hinge.dot(d)).normalize();
  return new Matrix4().makeBasis(d, h, new Vector3().crossVectors(d, h));
}

function between(from: Matrix4, direction: Vector3, hinge: Vector3): Quaternion {
  return new Quaternion().setFromRotationMatrix(basis(direction, hinge).multiply(from.clone().transpose()));
}

/** İki kemikli uzuv: kökten hedefe; orta eklem `pole` yönüne bükülür. Dönen: orta eklem ve uç. */
function reach(root: Vector3, target: Vector3, pole: Vector3, l1: number, l2: number): [Vector3, Vector3] {
  const line = target.clone().sub(root);
  const dist = clamp(line.length(), Math.abs(l1 - l2) + 0.5, (l1 + l2) * 0.999);
  const d = line.normalize();
  const side = pole.clone().addScaledVector(d, -pole.dot(d)).normalize();
  const along = (l1 * l1 + dist * dist - l2 * l2) / (2 * dist);
  const off = Math.sqrt(Math.max(0, l1 * l1 - along * along));
  return [root.clone().addScaledVector(d, along).addScaledVector(side, off), root.clone().addScaledVector(d, dist)];
}

interface Limb { rest1: Matrix4; rest2: Matrix4; l1: number; l2: number }

export class Rig {
  readonly data: RigData;
  readonly index = new Map<string, number>();
  private readonly joint: Vector3[];
  private readonly limbs = new Map<string, Limb>();
  private readonly palmRest = new Map<string, Matrix4>();
  private readonly knuckles = new Map<string, Vector3>();

  constructor(data: RigData) {
    this.data = data;
    data.bones.forEach((b, i) => this.index.set(b, i));
    this.joint = data.joints.map((j) => new Vector3(...j));
    for (const s of ["L", "R"]) {
      const [a, b, c] = [`thigh.${s}`, `shank.${s}`, `foot.${s}`].map((n) => this.at(n));
      this.limbs.set(`leg.${s}`, { rest1: basis(b!.clone().sub(a!), X), rest2: basis(c!.clone().sub(b!), X), l1: a!.distanceTo(b!), l2: b!.distanceTo(c!) });
      const [u, l, h] = [`uarm.${s}`, `larm.${s}`, `hand.${s}`].map((n) => this.at(n));
      const d1 = l!.clone().sub(u!), d2 = h!.clone().sub(l!);
      const hinge = new Vector3().crossVectors(d1, d2);
      this.limbs.set(`arm.${s}`, { rest1: basis(d1, hinge), rest2: basis(d2, hinge), l1: d1.length(), l2: d2.length() });
      const index = this.at(`finger2-1.${s}`), little = this.at(`finger5-1.${s}`), middle = this.at(`finger3-1.${s}`);
      const across = index.clone().sub(little).normalize();
      const reachDir = middle.clone().sub(h!).normalize();
      const palm = new Vector3().crossVectors(reachDir, across).multiplyScalar(s === "L" ? 1 : -1).normalize();
      this.palmRest.set(s, basis(reachDir, palm));
      this.knuckles.set(s, new Vector3().crossVectors(palm, reachDir).multiplyScalar(-1).normalize());
    }
  }

  private at(name: string): Vector3 { return this.joint[this.index.get(name)!]!; }

  /** t: 0–1 arası sahne zamanı. floor: ayak tabanının değdiği en alt sahne y'si. */
  pose(track: FigureTrack, t: number, floor: number): BodyPose {
    const v = sampler(track, t);
    const n = this.data.bones.length;
    const rot: Quaternion[] = Array.from({ length: n }, () => new Quaternion());
    const pos: Vector3[] = this.joint.map((j) => j.clone());
    const id = (b: string) => this.index.get(b)!;
    /** Kemiği üst kemiğe takılı tutar, dünya dönüşünü verir. */
    const place = (name: string, q: Quaternion) => {
      const i = id(name), p = this.data.parents[i]!;
      rot[i]!.copy(q);
      if (p >= 0) pos[i]!.copy(this.joint[i]!).sub(this.joint[p]!).applyQuaternion(rot[p]!).add(pos[p]!);
    };

    const side = track.view === "side";
    const s = v("s"), g = v("g"), curl = v("curl");
    const first = sampler(track, 0)("turn") < 0 ? "L" : "R";     // sahnenin yakın kolu/bacağı (1) bize yakın olan taraf
    const near = side ? first : track.view === "front" ? "L" : "R";
    const limbOf = (letter: string) => (letter === near ? "1" : "2");
    const right = limbOf("R"), left = limbOf("L");

    // ── Gövde ──
    const stride = side ? clamp((v("u" + right) - v("u" + left)) * 0.09, -8, 8) : 0;
    const swing = side ? clamp((v("k" + right) - v("k" + left)) * 0.09, -10, 10) : 0;
    const lean = side ? X : new Vector3(0, 0, track.view === "back" ? 1 : -1);
    const twist = (deg: number) => new Quaternion().setFromAxisAngle(Y, rad(deg));
    const build = (fix: number) => {
      const bend = (f: number) => new Quaternion().setFromAxisAngle(lean, rad(g + fix + curl * f));
      pos[0]!.set(0, 0, 0);
      rot[0]!.copy(bend(-0.6)).multiply(twist(stride));
      const hips = this.at("thigh.L").clone().add(this.at("thigh.R")).multiplyScalar(0.5).sub(this.joint[0]!);
      pos[0]!.sub(hips.applyQuaternion(rot[0]!));
      place("spine", bend(-0.35).multiply(twist(stride * 0.5)));
      place("waist", bend(0.05));
      place("chest", bend(0.5).multiply(twist(swing)));
      const neck = this.at("neck").clone().sub(this.at("chest")).applyQuaternion(rot[id("chest")]!).add(pos[id("chest")]!);
      return neck;
    };
    const want = side ? sagittal(180 - g) : new Vector3((track.view === "back" ? -1 : 1) * Math.sin(rad(g)), Math.cos(rad(g)), 0);
    const got = build(0);
    const sign = Math.sign(new Vector3().crossVectors(got, want).dot(lean));
    if (Math.abs(got.angleTo(want)) > 0.004) build((sign * got.angleTo(want) * 180) / Math.PI);
    const headQ = new Quaternion().setFromAxisAngle(lean, rad(v("head")));
    place("neck", rot[id("chest")]!.clone().slerp(headQ, 0.5));
    place("head", headQ);
    const chestInverse = rot[id("chest")]!.clone().invert();

    const mirror = track.view === "back" ? -1 : 1;
    const hipHeight = (floor - v("y")) / s;                     // kalçadan zemine
    // yatan/oturan beden kalınlığı kadar yukarıda durur; eller ve ayaklar sahnedeki yerinde kalır
    const lift = track.water || track.spin ? 0 : Math.max(0, SEAT - Math.max(hipHeight, 0));
    const sole = hipHeight + lift;

    // ── Bacaklar ──
    for (const L of ["L", "R"]) {
      const i = limbOf(L), out = L === "L" ? 1 : -1, limb = this.limbs.get(`leg.${L}`)!;
      const u = v("u" + i), b = v("b" + i), a = v("a" + i);
      place(`thigh.${L}`, rot[0]!);                              // yalnız konum için
      const root = pos[id(`thigh.${L}`)]!;
      let target: Vector3, pole: Vector3, footQ: Quaternion;
      const toeOut = new Quaternion().setFromAxisAngle(Y, rad(out * 7));
      if (side) {
        footQ = new Quaternion().setFromAxisAngle(X, rad(90 - a)).multiply(toeOut);
        target = sagittal(u, THIGH).add(sagittal(b, SHANK));
        target.y -= lift;
        target.add(new Vector3(0, 1, 0).applyQuaternion(new Quaternion().setFromAxisAngle(X, rad(90 - a))).multiplyScalar(this.data.ankle - SCENE_ANKLE));
        target.x = root.x * 0.94 + out * 0.4;
        if (!track.water) target.y += Math.max(0, -sole - (target.y - soleDrop(a, this.data.ankle)));   // taban zemine girmez
        pole = sagittal(u + 90).add(sagittal(b + 90)).add(new Vector3(out * 0.12, 0, 0));
      } else {
        const size = v("leg" + i), dir = (q: number, l: number) => new Vector3(Math.sin(rad(q)) * l * size * mirror, -Math.cos(rad(q)) * l * size, 0);
        const hip = new Vector3((i === "1" ? 1 : -1) * FRONT_HIP * mirror, 0, 0);
        const knee = hip.clone().add(dir(u, THIGH));
        target = knee.clone().add(dir(b, SHANK));
        const line = target.clone().sub(hip).normalize();
        const off = knee.clone().sub(hip);
        off.addScaledVector(line, -off.dot(line));
        const lifted = sole - SCENE_ANKLE + target.y > 3;
        target.y += this.data.ankle - SCENE_ANKLE;
        if (lifted) target.z = -clamp((44.8 + target.y) * 0.5, 0, 16);   // kalkan ayak arkada: diz öne
        pole = off.multiplyScalar(0.25).add(new Vector3(0, 0, 1.6));
        footQ = lifted ? new Quaternion().setFromAxisAngle(X, rad(30)).multiply(toeOut) : toeOut;
      }
      const [knee, ankle] = reach(root, target, pole, limb.l1, limb.l2);
      const hinge = new Vector3().crossVectors(pole, ankle.clone().sub(root));
      place(`thigh.${L}`, between(limb.rest1, knee.clone().sub(root), hinge));
      place(`shank.${L}`, between(limb.rest2, ankle.clone().sub(knee), hinge));
      place(`foot.${L}`, footQ);
      // topuk kalkıkken parmak ucu yerde bükülür
      const heel = side ? clamp(90 - a, 0, 50) : 0;
      const toeY = pos[id(`foot.${L}`)]!.y - this.data.ankle * Math.cos(rad(heel)) - 7 * Math.sin(rad(heel));
      const push = track.water ? 0 : heel * 0.5 * (1 - smooth(sole + toeY, 0.5, 4));
      place(`toes.${L}`, new Quaternion().setFromAxisAngle(X, rad(-push)).multiply(footQ));
    }

    // ── Kollar ──
    const palms: Vector3[] = [];
    const neckScene = side ? sagittal(180 - g, TRUNK) : want.clone().multiplyScalar(TRUNK);
    const scenePalm = (i: string) => {
      const k = v("k" + i), o = v("o" + i);
      if (side) return neckScene.clone().add(sagittal(k, UPPER)).add(sagittal(o, FORE)).add(new Vector3(0, -lift, 0));
      const size = v("arm" + i), dir = (q: number, l: number) => new Vector3(Math.sin(rad(q)) * l * size * mirror, -Math.cos(rad(q)) * l * size, 0);
      const e = i === "1" ? 1 : -1;
      return neckScene.clone().add(new Vector3(e * FRONT_SHOULDER * Math.cos(rad(g)) * mirror, -e * FRONT_SHOULDER * Math.sin(rad(g)), 0)).add(dir(k, UPPER)).add(dir(o, FORE));
    };
    // İki el aynı işi yapıyorsa (çubuk, uzanma) aynı yüksekliktedir
    const both = [scenePalm("1"), scenePalm("2")];
    const forward = (q: Vector3) => Math.abs(Math.atan2(q.z - neckScene.z, neckScene.y - q.y));
    const paired = side ? Math.min(...both.map((q) => smooth(forward(q), 0.4, 0.8))) * (1 - smooth(both[0]!.distanceTo(both[1]!), 9, 14)) : 0;
    const middle = both[0]!.clone().add(both[1]!).multiplyScalar(0.5);
    const headAt = pos[id("head")]!.clone().add(new Vector3(0, 3, 0).applyQuaternion(headQ));
    for (const L of ["L", "R"]) {
      const i = limbOf(L), out = L === "L" ? 1 : -1, limb = this.limbs.get(`arm.${L}`)!;
      const k = v("k" + i), o = v("o" + i), pinned = v("h" + i);
      const palm = scenePalm(i).lerp(middle, paired);
      palms.push(palm);
      // omuz: kol kalkınca kürek kemiği de kalkar
      const local = palm.clone().sub(neckScene).applyQuaternion(chestInverse);
      const raise = smooth(Math.atan2(Math.hypot(local.z, local.x), -local.y), 1.2, 2.9);
      const clavQ = rot[id("chest")]!.clone()
        .multiply(new Quaternion().setFromAxisAngle(new Vector3(0, 0, 1), rad(out * 24 * raise)))
        .multiply(new Quaternion().setFromAxisAngle(Y, rad(-out * 14 * smooth(local.z, 8, 26) * (1 - raise))));
      place(`clav.${L}`, clavQ);
      place(`uarm.${L}`, clavQ);
      const root = pos[id(`uarm.${L}`)]!;
      const trunkOut = new Vector3(out, 0, 0).applyQuaternion(rot[id("chest")]!);

      const planted = sole + palm.y < 4.2 && Math.abs(((o + 540) % 360) - 180) < 60;
      const byHead = side && palm.clone().setX(0).distanceTo(headAt.clone().setX(0)) < 9;
      const hipSide = palm.clone().applyAxisAngle(X, rad(-g));
      const atHip = side && !planted && Math.abs(hipSide.z) < 9 && hipSide.y > -8 && hipSide.y < 16 && o - k > 55 || side && v("hips") > 0;   // sıçramada eller hep kalçada: protokol
      const angle = forward(palm);
      const held = Math.max(planted || byHead || atHip ? 1 : 0, pinned * smooth(angle, 0.15, 0.5), smooth(angle, 0.55, 1.15));

      let hand: Vector3, inward: Vector3, wrist: Vector3, pole: Vector3;
      if (side) {
        const free = root.clone().add(sagittal(k, limb.l1)).add(sagittal(o, limb.l2));
        free.x = root.x + out * (1.6 + 1.2 * Math.abs(Math.sin(rad(o - k))) * -2);
        hand = planted ? new Vector3(0, 0, 1) : sagittal(o);
        wrist = palm.clone().addScaledVector(hand, -PALM);
        if (planted) wrist.y = -sole + 2.4;
        wrist.x = byHead ? out * 7 : planted ? root.x * 1.06 : root.x * 0.95;
        wrist.lerp(free, 1 - held);
        if (!track.water && !planted) wrist.y = Math.max(wrist.y, -sole + 2.4 - Math.min(0, hand.y) * PALM);   // el mindere girmez
        const front = sagittal(o + 90).multiplyScalar(-1);
        inward = new Vector3(-out, 0, 0).lerp(front, planted ? 0 : smooth(held, 0.2, 0.9) * (byHead ? 0.6 : 1));
        if (planted) inward = new Vector3(0, -1, 0);
        if (atHip) {                                             // eller kalçada: avuç kalça kemiğinde, dirsek yanda
          const rest = new Vector3(out * 10, 6, -1.5).applyQuaternion(rot[0]!);
          wrist = rest;
          hand = new Vector3(-out * 0.3, -0.85, 0.42);
          inward = new Vector3(-out, -0.1, -0.3);
        }
        pole = sagittal(k - 90).add(sagittal(o - 90)).normalize().add(trunkOut.clone().multiplyScalar(byHead ? 1.6 : atHip ? 1.9 : planted ? 0.75 : 0.22 + 0.25 * held));
      } else {
        const size = v("arm" + i), elbow = palm.clone().sub(new Vector3(Math.sin(rad(o)) * FORE * size * mirror, -Math.cos(rad(o)) * FORE * size, 0));
        hand = palm.clone().sub(elbow).normalize();
        wrist = palm.clone().addScaledVector(hand, -PALM);
        const line = wrist.clone().sub(root).normalize(), off = elbow.clone().sub(root);
        off.addScaledVector(line, -off.dot(line));
        const down = hand.y < -0.8;
        const straight = 1 - smooth(Math.abs(((o - k + 540) % 360) - 180), 8, 20);   // düz kol gerçek boyundadır
        wrist.lerp(root.clone().addScaledVector(palm.clone().sub(root).normalize(), (limb.l1 + limb.l2) * 0.997), straight);
        // gövdenin önünden/arkasından geçen el bedeni delmez
        const crossing = straight < 0.5 && Math.abs(palm.x) < 8 && palm.y < neckScene.y + 2 && palm.y > -4;
        if (crossing) wrist.z = track.view === "back" ? -9 : 11;
        if (crossing && track.view === "back") wrist.x *= 0.45;      // iki el omurganın üstünde buluşur
        pole = off.add(new Vector3(0, 0, -1.5));
        inward = down ? new Vector3(-out, 0, 0) : new Vector3(0, 0, crossing && track.view === "front" ? -1 : 1);
        if (crossing && track.view === "back") inward = new Vector3(0, 0, -1);
      }
      let [elbow, wristAt] = reach(root, wrist, pole, limb.l1, limb.l2);
      if (side && !track.water && elbow.y < -sole + 2.6) {       // dirsek zemine girecekse yana açılır
        pole = pole.normalize().multiplyScalar(0.25).add(new Vector3(out, 0.35, 0));
        [elbow, wristAt] = reach(root, wrist, pole, limb.l1, limb.l2);
      }
      const hinge = new Vector3().crossVectors(pole, wristAt.clone().sub(root));
      place(`uarm.${L}`, between(limb.rest1, elbow.clone().sub(root), hinge));
      const foreQ = between(limb.rest2, wristAt.clone().sub(elbow), hinge);
      const foreDir = wristAt.clone().sub(elbow).normalize();
      place(`larm.${L}`, foreQ);
      if (!planted && !atHip) hand = foreDir.clone();
      const handQ = between(this.palmRest.get(L)!, hand, inward);
      const aligned = between(this.palmRest.get(L)!, foreDir, planted ? new Vector3(0, 0, 1).multiplyScalar(-1) : inward);
      place(`wrist.${L}`, foreQ.clone().slerp(aligned, 0.5));
      place(`hand.${L}`, handQ);
      const grip = planted ? -4 : atHip ? 12 : 24 + 52 * v("grip");
      for (let f = 1; f <= 5; f++) {
        let q = handQ;
        for (let j = 1; j <= 3; j++) {
          const turn = f === 1 ? grip * 0.5 : grip * (j === 1 ? 0.8 : 1.1);
          q = q.clone().multiply(new Quaternion().setFromAxisAngle(this.knuckles.get(L)!, rad(turn)));
          place(`finger${f}-${j}.${L}`, q);
        }
      }
    }

    const turn = clamp(v("turn"), -1, 1);
    const yaw = side ? Math.asin(turn) * (1 - VIEW_TURN / (Math.PI / 2)) : track.view === "back" ? Math.PI : 0;
    let roll = 0;
    let x = v("x"), y = v("y") - lift * s;
    if (track.spin) {
      const [t0, t1, cx, cy] = track.spin;
      roll = 2 * Math.PI * clamp((t - t0) / (t1 - t0), 0, 1);
      const dx = x - cx, dy = y - cy;
      x = cx + dx * Math.cos(roll) - dy * Math.sin(roll);
      y = cy + dx * Math.sin(roll) + dy * Math.cos(roll);
    }
    return { x, y, scale: s, yaw, stretch: side ? 1 / Math.cos(VIEW_TURN) : 1, roll, bones: pos.map((p, i) => ({ position: p, quaternion: rot[i]! })) };
  }
}

/** Bilekten, ayağın en alçak noktasına (topuk ya da parmak ucu) düşey uzaklık. */
export function soleDrop(angle: number, ankle: number): number {
  const c = Math.cos(rad(angle));
  return ankle * Math.abs(Math.sin(rad(angle))) + (c > 0 ? 8.8 : -3.5) * c;
}

/** Kanalın t anındaki değeri (kareler arası doğrusal). */
export function sampler(track: FigureTrack, t: number): (channel: string) => number {
  const ts = track.t;
  let i = 0;
  while (i < ts.length - 2 && ts[i + 1]! <= t) i++;
  const f = ts.length < 2 ? 0 : clamp((t - ts[i]!) / (ts[i + 1]! - ts[i]! || 1), 0, 1);
  return (c) => {
    const x = track.ch[c];
    if (x === undefined) return 0;
    if (typeof x === "number") return x;
    return x[i]! + (x[Math.min(i + 1, x.length - 1)]! - x[i]!) * f;
  };
}

const MOTION_FPS = 40;
/** Bir karede bir eklemin en çok dönüşü (derece; 40 kare/sn'de ~1100°/sn: en hızlı tekme ve savuruş bunun içindedir). */
const MAX_STEP = 28;
const CHAINS = ["L", "R"].flatMap((s) => [
  ["clav", "uarm", "larm", "wrist", "hand", ...[1, 2, 3, 4, 5].flatMap((f) => [1, 2, 3].map((j) => `finger${f}-${j}`))].map((b) => `${b}.${s}`),
  ["thigh", "shank", "foot", "toes"].map((b) => `${b}.${s}`),
]);

/**
 * Bütün hareket bir kez hesaplanır. Tutuş, dönüş ya da elin yere konması gibi bir anda bir uzuv tek karede yer
 * değiştiriyorsa, geçiş o anın çevresindeki karelere yayılır; öbür kareler (basan ayak, tutunan el) aynen kalır.
 */
export class Motion {
  private readonly rig: Rig;
  private readonly frames: { root: BodyPose; at: Vector3; local: Quaternion[] }[];

  constructor(rig: Rig, track: FigureTrack, floor: number, duration: number) {
    this.rig = rig;
    const count = track.t.length < 2 ? 0 : Math.max(1, Math.ceil(duration * MOTION_FPS));
    this.frames = Array.from({ length: count + 1 }, (_, i) => {
      const p = rig.pose(track, count ? i / count : 1, floor);
      const local = p.bones.map((b, j) => {
        const parent = rig.data.parents[j]!;
        return parent < 0 ? b.quaternion.clone() : p.bones[parent]!.quaternion.clone().invert().multiply(b.quaternion);
      });
      return { root: { ...p, bones: [] }, at: p.bones[0]!.position.clone(), local };
    });
    for (const chain of CHAINS) this.settle(chain.map((b) => rig.index.get(b)!));
  }

  private settle(bones: number[]): void {
    const fs = this.frames, n = fs.length;
    const limit = Math.cos(rad(MAX_STEP / 2));
    // Büyük atlama: iki yanındaki sağlam kareler arasında tek yoldan geçilir (küçükleri aşağıdaki yumuşatma çözer)
    for (let i = 1; i < n; i++) {
      const step = Math.max(...bones.map((b) => fs[i]!.local[b]!.angleTo(fs[i - 1]!.local[b]!))) * (180 / Math.PI);
      if (step < 60) continue;
      const w = Math.ceil(step / MAX_STEP) + 1, from = Math.max(0, i - w), to = Math.min(n - 1, i + w - 1);
      const ends = bones.map((b) => [fs[from]!.local[b]!.clone(), fs[to]!.local[b]!.clone()] as const);
      for (let j = from + 1; j < to; j++) bones.forEach((b, m) => fs[j]!.local[b]!.copy(ends[m]![0]).slerp(ends[m]![1], smooth(j, from, to)));
      i = to;
    }
    for (let round = 0; round < 60; round++) {
      const soft = new Set<number>();
      for (let i = 1; i < n; i++) {
        if (bones.some((b) => Math.abs(fs[i]!.local[b]!.dot(fs[i - 1]!.local[b]!)) < limit)) {
          for (let j = i - 3; j < i + 3; j++) if (j > 0 && j < n - 1) soft.add(j);
        }
      }
      if (!soft.size) return;
      const eased = [...soft].map((j) => bones.map((b) => fs[j - 1]!.local[b]!.clone().slerp(fs[j + 1]!.local[b]!, 0.5).slerp(fs[j]!.local[b]!, 0.4)));
      [...soft].forEach((j, k) => bones.forEach((b, m) => fs[j]!.local[b]!.copy(eased[k]![m]!)));
    }
  }

  sample(t: number): BodyPose {
    const last = this.frames.length - 1;
    const at = clamp(t, 0, 1) * last, i = Math.min(Math.floor(at), Math.max(0, last - 1)), f = at - i;
    const a = this.frames[i]!, b = this.frames[Math.min(i + 1, last)]!;
    const mix = (k: "x" | "y" | "scale" | "yaw" | "stretch" | "roll") => a.root[k] + (b.root[k] - a.root[k]) * f;
    const { parents, joints } = this.rig.data;
    const bones: BonePose[] = [];
    a.local.forEach((q, j) => {
      const own = q.clone().slerp(b.local[j]!, f), parent = parents[j]!;
      if (parent < 0) { bones.push({ position: a.at.clone().lerp(b.at, f), quaternion: own }); return; }
      const p = bones[parent]!;
      bones.push({
        quaternion: p.quaternion.clone().multiply(own),
        position: new Vector3(...joints[j]!).sub(new Vector3(...joints[parent]!)).applyQuaternion(p.quaternion).add(p.position),
      });
    });
    return { x: mix("x"), y: mix("y"), scale: mix("scale"), yaw: mix("yaw"), stretch: mix("stretch"), roll: mix("roll"), bones };
  }
}
