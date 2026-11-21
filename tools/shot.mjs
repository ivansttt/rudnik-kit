// Screenshot one route at desktop and phone widths.
// Usage: node tools/shot.mjs /signin signin
import { chromium } from 'playwright';

const route = process.argv[2] ?? '/';
const name  = process.argv[3] ?? 'page';
const base  = process.env.SHOT_BASE ?? 'http://localhost:5173';

const sizes = [[1440, 900, 'desktop'], [390, 844, 'phone']];
const browser = await chromium.launch();
try {
  for (const [width, height, label] of sizes) {
    const page = await browser.newPage({ viewport: { width, height } });
    await page.goto(base + route, { waitUntil: 'networkidle' });
    await page.screenshot({ path: `shots/${name}-${label}.png`, fullPage: true });
    console.log(`shots/${name}-${label}.png`);
    await page.close();
  }
} finally {
  await browser.close();
}
