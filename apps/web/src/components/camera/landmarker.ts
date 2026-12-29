import type { Pose } from "@performetre/field/camera";
import type { PoseLandmarker } from "@mediapipe/tasks-vision";

const BASE = "/camera";

/**
 * Vücut noktası modeli. Kod, WebAssembly ve model kendi sunucumuzdan gelir ve tarayıcının içinde çalışır; görüntü cihazdan
 * çıkmaz. Paketin Google'a kullanım kaydı gönderme denemesini sayfanın içerik politikası (connect-src 'self') engeller.
 * İşlem birimi olarak bilerek CPU: her cihazda aynı sonucu verir, denenen yol budur.
 * VIDEO kipi noktaları zamanda yumuşatır (canlı sayım); IMAGE kipi yumuşatmaz (sıçramada kare kare kesinlik).
 */
export async function createLandmarker(mode: "VIDEO" | "IMAGE"): Promise<PoseLandmarker> {
  const { PoseLandmarker } = await import("@mediapipe/tasks-vision");
  return PoseLandmarker.createFromOptions(
    { wasmLoaderPath: `${BASE}/wasm/vision_wasm_internal.js`, wasmBinaryPath: `${BASE}/wasm/vision_wasm_internal.wasm` },
    { baseOptions: { modelAssetPath: `${BASE}/pose_landmarker_lite.task`, delegate: "CPU" }, runningMode: mode, numPoses: 1 },
  );
}

export function detect(lm: PoseLandmarker, video: HTMLVideoElement, at?: number): Pose | null {
  const r = at === undefined ? lm.detect(video) : lm.detectForVideo(video, at);
  const ratio = video.videoWidth / video.videoHeight;
  const p = r.landmarks[0]?.map((q) => ({ x: q.x * ratio, y: q.y, v: q.visibility ?? 0 })) ?? null;
  r.close?.();
  return p;
}
