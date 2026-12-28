// Uygulama simgeleri: LogoMark çizimi + token renkleri → assets/*.png. Playwright Chromium ile bir kez üretilir, git'e girer.
import { createRequire } from "node:module";
import { mkdirSync } from "node:fs";
import { colors } from "@performetre/tokens";
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT ?? "playwright");
const c = colors.light;
const mark = `<path d="M7 24.5h18M9 24.5v-2M13 24.5v-2M17 24.5v-2M21 24.5v-2" stroke="${c.primaryText}" stroke-opacity=".35" stroke-width="1.5" stroke-linecap="round"/>
<path d="M7.5 19.5c3.2 0 4.3-1.6 6-5s3.4-6 9.5-6" fill="none" stroke="${c.primaryText}" stroke-width="2.25" stroke-linecap="round"/>
<circle cx="23" cy="8.5" r="2.6" fill="${c.accent}" stroke="${c.primaryText}" stroke-width="1.5"/>`;
// Uyarlanır simgede yalnız ortadaki 2/3 görünür: işaret %52 ölçekle ortada.
const files = {
  "icon.png": `<rect width="32" height="32" fill="${c.primary}"/><g transform="translate(16 16) scale(.8) translate(-16 -16)">${mark}</g>`,
  "icon-foreground.png": `<g transform="translate(16 16) scale(.52) translate(-16 -16)">${mark}</g>`,
};
mkdirSync(new URL("../assets/", import.meta.url), { recursive: true });
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 1024, height: 1024 } });
for (const [name, body] of Object.entries(files)) {
  await p.setContent(`<style>body{margin:0}svg{display:block}</style><svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 32 32">${body}</svg>`);
  await p.screenshot({ path: new URL(`../assets/${name}`, import.meta.url).pathname, omitBackground: true });
}
await b.close();
