/** API'nin OpenAPI şemasını Python'dan dışa aktarır → openapi.json */
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const apiDir = fileURLToPath(new URL("../../../apps/api", import.meta.url));
const python = process.env.PYTHON ?? fileURLToPath(new URL("../../../.venv/bin/python", import.meta.url));
const json = execFileSync(
  python,
  ["-c", "import json; from performetre_api.main import create_app; print(json.dumps(create_app().openapi(), indent=2, ensure_ascii=False))"],
  { cwd: apiDir, env: { ...process.env, PERFORMETRE_ENV: "test" }, encoding: "utf8" },
);
writeFileSync(new URL("../openapi.json", import.meta.url), json);
console.log("openapi.json güncellendi");
