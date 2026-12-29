// Kamera ölçümünün çalıştırma dosyalarını (WebAssembly) npm paketinden public/ altına kopyalar.
// Dışarıdaki bir sunucudan yüklenmez: içerik politikası izin vermez, çocukların görüntüsüyle çalışan kod bizim sunucumuzdan gelir.
import { copyFileSync, mkdirSync, realpathSync } from "node:fs";
import path from "node:path";

const root = path.join(import.meta.dirname, "..");
const from = path.join(realpathSync(path.join(root, "node_modules/@mediapipe/tasks-vision")), "wasm");
const to = path.join(root, "public/camera/wasm");
mkdirSync(to, { recursive: true });
for (const f of ["vision_wasm_internal.js", "vision_wasm_internal.wasm"]) copyFileSync(path.join(from, f), path.join(to, f));
