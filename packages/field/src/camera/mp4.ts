/**
 * MP4/MOV başlığından kare zamanları. Tarayıcı videonun kare hızını söylemez; ağır çekimde tek kare bile ölçümü
 * değiştirdiği için gerçek kare zamanları dosyadan okunur. Yalnız başlık (moov) okunur, görüntüye dokunulmaz.
 */
export type VideoTiming = {
  /** Karelerin gösterim zamanları (sn, artan). */
  times: number[];
  /** Telefonun yazdığı gerçek çekim hızı (Android ağır çekim: com.android.capture.fps). */
  captureFps: number | null;
};

type Source = { size: number; slice(a: number, b: number): Blob };
const MAX_HEADER = 32 * 1024 * 1024;

const tag = (d: DataView, o: number) => String.fromCharCode(d.getUint8(o), d.getUint8(o + 1), d.getUint8(o + 2), d.getUint8(o + 3));

function* boxes(d: DataView, from: number, to: number): Generator<{ type: string; at: number; end: number }> {
  let o = from;
  while (o + 8 <= to) {
    let size = d.getUint32(o), head = 8;
    if (size === 1 && o + 16 <= to) { size = d.getUint32(o + 8) * 2 ** 32 + d.getUint32(o + 12); head = 16; }
    if (size === 0) size = to - o;
    if (size < head || o + size > to) return;
    yield { type: tag(d, o + 4), at: o + head, end: o + size };
    o += size;
  }
}
const find = (d: DataView, a: number, b: number, type: string) => { for (const x of boxes(d, a, b)) if (x.type === type) return x; return null; };
function path(d: DataView, a: number, b: number, ...types: string[]) {
  let r: { at: number; end: number } | null = { at: a, end: b };
  for (const t of types) { r = r && find(d, r.at, r.end, t); }
  return r;
}

async function header(file: Source): Promise<DataView | null> {
  let o = 0;
  for (let n = 0; n < 64 && o + 8 <= file.size; n++) {
    const d = new DataView(await file.slice(o, Math.min(o + 16, file.size)).arrayBuffer());
    let size = d.getUint32(0);
    if (size === 1 && d.byteLength >= 16) size = d.getUint32(8) * 2 ** 32 + d.getUint32(12);
    if (size === 0) size = file.size - o;
    if (size < 8) return null;
    if (tag(d, 4) === "moov") return size > MAX_HEADER ? null : new DataView(await file.slice(o, o + size).arrayBuffer());
    o += size;
  }
  return null;
}

function captureFps(d: DataView, a: number, b: number): number | null {
  const meta = path(d, a, b, "meta");
  if (!meta) return null;
  // QuickTime "meta" kutusu doğrudan, ISO "meta" 4 baytlık sürüm alanıyla başlar.
  const at = find(d, meta.at, meta.end, "keys") ? meta.at : meta.at + 4;
  const keys = find(d, at, meta.end, "keys"), list = find(d, at, meta.end, "ilst");
  if (!keys || !list) return null;
  let o = keys.at + 8;
  for (let i = 1; o + 8 <= keys.end && i <= 200; i++) {
    const size = d.getUint32(o);
    if (size < 8 || o + size > keys.end) return null;
    let name = "";
    for (let q = o + 8; q < o + size; q++) name += String.fromCharCode(d.getUint8(q));
    if (name === "com.android.capture.fps") {
      let p = list.at;
      while (p + 8 <= list.end) {
        const len = d.getUint32(p);
        if (len < 8) return null;
        if (d.getUint32(p + 4) === i) {
          const v = find(d, p + 8, p + len, "data");
          const fps = v && v.end - v.at >= 12 ? d.getFloat32(v.at + 8) : Number.NaN;
          return fps > 1 && fps < 2000 ? fps : null;
        }
        p += len;
      }
    }
    o += size;
  }
  return null;
}

/** Zamanlar okunamazsa (WebM, parçalı MP4, bozuk dosya) null. */
export async function readVideoTiming(file: Source): Promise<VideoTiming | null> {
  try {
    const d = await header(file);
    if (!d) return null;
    const moov = { at: 8, end: d.byteLength };
    for (const trak of boxes(d, moov.at, moov.end)) {
      if (trak.type !== "trak") continue;
      const hdlr = path(d, trak.at, trak.end, "mdia", "hdlr");
      if (!hdlr || tag(d, hdlr.at + 8) !== "vide") continue;
      const mdhd = path(d, trak.at, trak.end, "mdia", "mdhd"), stbl = path(d, trak.at, trak.end, "mdia", "minf", "stbl");
      const stts = stbl && find(d, stbl.at, stbl.end, "stts");
      if (!mdhd || !stbl || !stts) return null;
      const scale = d.getUint32(mdhd.at + (d.getUint8(mdhd.at) === 1 ? 20 : 12));
      const ticks: number[] = [];
      let now = 0;
      for (let i = 0, n = d.getUint32(stts.at + 4), o = stts.at + 8; i < n; i++, o += 8) {
        const step = d.getUint32(o + 4);
        for (let c = d.getUint32(o); c > 0; c--) { ticks.push(now); now += step; }
        if (ticks.length > 200_000) return null;
      }
      const ctts = find(d, stbl.at, stbl.end, "ctts");
      if (ctts) for (let i = 0, k = 0, n = d.getUint32(ctts.at + 4), o = ctts.at + 8; i < n; i++, o += 8) {
        const shift = d.getInt32(o + 4);
        for (let c = d.getUint32(o); c > 0 && k < ticks.length; c--) ticks[k++]! += shift;
      }
      // Düzenleme listesi: tek parçalıysa başlangıç kayması; başındaki boş parça (media_time −1) atlanır.
      const elst = path(d, trak.at, trak.end, "edts", "elst");
      let start = 0;
      if (elst) {
        const v1 = d.getUint8(elst.at) === 1, n = d.getUint32(elst.at + 4), w = v1 ? 20 : 12;
        const media: number[] = [];
        for (let i = 0; i < n; i++) media.push(v1 ? d.getInt32(elst.at + 8 + i * w + 8) * 2 ** 32 + d.getUint32(elst.at + 8 + i * w + 12) : d.getInt32(elst.at + 8 + i * w + 4));
        const real = media.filter((m) => m >= 0);
        if (real.length > 1) return null;
        start = real[0] ?? 0;
      }
      if (!scale || ticks.length < 2) return null;
      const times = ticks.sort((a, b) => a - b).map((x) => (x - start) / scale).filter((x) => x >= -1e-6);
      return { times, captureFps: captureFps(d, moov.at, moov.end) };
    }
  } catch {
    // Bozuk ya da beklenmeyen dosya: çağıran, kare aralığını oynatarak ölçer.
  }
  return null;
}
