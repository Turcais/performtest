import type { CameraMode } from "./tests.ts";
import { J, angle, dist, median, mid, slope, type Pose } from "./pose.ts";

export type RepMode = Exclude<CameraMode, "jump">;
/** no-person: kadrajda kimse yok ya da gerekli eklemler görünmüyor · position: başlangıç duruşu bekleniyor · ok: sayıyor. */
export type RepStatus = "no-person" | "position" | "ok";
export type RepState = { count: number; incomplete: number; status: RepStatus };

/**
 * Tekrarın kuralı (test protokolleri):
 * - Şınav: kollar açık → dirsek ~90° → kollar yeniden açılınca sayılır.
 * - Mekik: sırt yerde → gövde dizlere → sırt yeniden yere gelince sayılır ("kalkar ve … iner; bu bir tekrardır").
 * - Barfiks: kollar açık asılı → çene bar düzeyinde: sayılır; yeni tekrar için kollar yeniden açılmalı.
 * Eşikler tek kameranın açı hatasına (≈10°) pay bırakır. Yarıda kalan hareket sayılmaz, "eksik" olarak bildirilir.
 */
const LIMITS = {
  pushup: { start: 150, reached: 100, tried: 130 },
  situp: { start: 20, reached: 80, tried: 35 },
  pullup: { start: 140, reached: -0.15, tried: 80 },
} as const;

type Reading = { atStart: boolean; reached: boolean; tried: boolean };

const SMOOTH = 3;
/** Bu süreden kısa "tekrar" ölçüm titremesidir (sn). */
const MIN_REP = 0.45;
const LOST = 1.5;
const MIN_VISIBILITY = 0.5;

export class RepCounter {
  readonly mode: RepMode;
  private count = 0;
  private incomplete = 0;
  private status: RepStatus = "no-person";
  private phase: "unknown" | "start" | "moving" | "reached" = "unknown";
  private left: number;
  private sideL = 0;
  private sideR = 0;
  private history: number[][] = [];
  private seen = Number.NEGATIVE_INFINITY;

  constructor(mode: RepMode) {
    this.mode = mode;
    this.left = Number.NEGATIVE_INFINITY;
  }

  get state(): RepState {
    return { count: this.count, incomplete: this.incomplete, status: this.status };
  }

  /** t: saniye, artan. pose: bu karedeki vücut (yoksa null). */
  push(t: number, pose: Pose | null): RepState {
    const r = pose ? this.read(pose) : null;
    if (!r) {
      if (t - this.seen > LOST) {
        this.phase = "unknown";
        this.status = pose ? "position" : "no-person";
        this.history = [];
      }
      return this.state;
    }
    this.seen = t;
    if (r.atStart) {
      if (this.phase === "reached" && this.mode !== "pullup" && t - this.left >= MIN_REP) this.count++;
      else if (this.phase === "moving") this.incomplete++;
      this.phase = "start";
      this.left = t;
    } else if (r.reached && (this.phase === "start" || this.phase === "moving")) {
      if (this.mode === "pullup") this.count++;
      this.phase = "reached";
    } else if (r.tried && this.phase === "start") {
      this.phase = "moving";
    }
    this.status = this.phase === "unknown" ? "position" : "ok";
    return this.state;
  }

  private read(p: Pose): Reading | null {
    const L = LIMITS[this.mode];
    const raw = this.mode === "pullup" ? this.pullup(p) : this.profile(p);
    if (!raw) return null;
    this.history.push(raw);
    if (this.history.length > SMOOTH) this.history.shift();
    const [a, b] = raw.map((_, i) => median(this.history.map((h) => h[i]!))) as [number, number];
    if (this.mode === "pushup") return { atStart: a >= L.start, reached: a <= L.reached, tried: a <= L.tried };
    if (this.mode === "situp") return { atStart: a <= L.start, reached: b <= L.reached, tried: a >= L.tried };
    return { atStart: a >= L.start, reached: b >= L.reached && a < 100, tried: a <= L.tried };
  }

  /** Yandan görünüş: kameraya yakın (daha görünür) taraf okunur. */
  private profile(p: Pose): number[] | null {
    const parts = this.mode === "pushup" ? [J.shoulderL, J.elbowL, J.wristL, J.hipL] : [J.shoulderL, J.hipL, J.kneeL];
    const vis = (s: number) => Math.min(...parts.map((i) => p[i + s]!.v));
    this.sideL = this.sideL * 0.9 + vis(0) * 0.1;
    this.sideR = this.sideR * 0.9 + vis(1) * 0.1;
    const s = this.sideR > this.sideL ? 1 : 0;
    if (vis(s) < MIN_VISIBILITY) return null;
    const at = (i: number) => p[i + s]!;
    if (this.mode === "pushup") {
      // Gövde yere yakın ve yatık, eller omuzdan aşağıda: ayakta kol bükmek şınav sayılmasın.
      if (slope(at(J.shoulderL), at(J.hipL)) > 55 || at(J.wristL).y < at(J.shoulderL).y - 0.15 * dist(at(J.shoulderL), at(J.hipL))) return null;
      return [angle(at(J.shoulderL), at(J.elbowL), at(J.wristL)), 0];
    }
    // Diz bükülü olmalı (ayakta duran ya da düz uzanan kişi mekik sayılmasın).
    if (angle(at(J.hipL), at(J.kneeL), at(J.ankleL)) > 140) return null;
    return [slope(at(J.shoulderL), at(J.hipL)), angle(at(J.shoulderL), at(J.hipL), at(J.kneeL))];
  }

  /** Önden ya da arkadan görünüş: iki dirseğin ortalaması ve ağzın bileklere göre yüksekliği (gövde boyu birimiyle). */
  private pullup(p: Pose): number[] | null {
    const need = [J.shoulderL, J.shoulderR, J.elbowL, J.elbowR, J.wristL, J.wristR];
    if (need.some((i) => p[i]!.v < MIN_VISIBILITY)) return null;
    const sh = mid(p[J.shoulderL]!, p[J.shoulderR]!), wr = mid(p[J.wristL]!, p[J.wristR]!), mouth = mid(p[J.mouthL]!, p[J.mouthR]!);
    const torso = dist(sh, mid(p[J.hipL]!, p[J.hipR]!));
    if (!torso || wr.y > sh.y) return null; // eller omuzun üstünde: barda asılı
    const elbow = (angle(p[J.shoulderL]!, p[J.elbowL]!, p[J.wristL]!) + angle(p[J.shoulderR]!, p[J.elbowR]!, p[J.wristR]!)) / 2;
    return [elbow, (wr.y - mouth.y) / torso];
  }
}
