import { chromium } from "playwright";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { PNG } from "pngjs";

const url = process.env.VESSIA_FRONTEND_URL || process.env.VOXA_FRONTEND_URL || "http://127.0.0.1:5173/";
const screenshotDir = resolve(process.cwd(), "../data/screenshots");
const viewports = [
  { name: "desktop", width: 1440, height: 900 },
  { name: "mobile", width: 390, height: 844 }
];

async function launchBrowser() {
  const attempts = [
    { channel: "chrome", headless: true },
    { headless: true }
  ];
  let lastError;
  for (const options of attempts) {
    try {
      return await chromium.launch(options);
    } catch (error) {
      lastError = error;
    }
  }
  throw lastError;
}

function imageStats(buffer) {
  const png = PNG.sync.read(buffer);
  let sampled = 0;
  let alphaPixels = 0;
  let sum = 0;
  let sumSquares = 0;
  const step = 20;
  for (let y = 0; y < png.height; y += step) {
    for (let x = 0; x < png.width; x += step) {
      const index = (png.width * y + x) << 2;
      const alpha = png.data[index + 3];
      const luminance = png.data[index] * 0.2126 + png.data[index + 1] * 0.7152 + png.data[index + 2] * 0.0722;
      sampled += 1;
      if (alpha > 0) alphaPixels += 1;
      sum += luminance;
      sumSquares += luminance * luminance;
    }
  }
  const mean = sum / Math.max(sampled, 1);
  const variance = sumSquares / Math.max(sampled, 1) - mean * mean;
  return { width: png.width, height: png.height, sampled, alphaPixels, variance };
}

await mkdir(screenshotDir, { recursive: true });
const browser = await launchBrowser();

try {
  for (const viewport of viewports) {
    const page = await browser.newPage({ viewport });
    await page.goto(url, { waitUntil: "networkidle" });
    await page.waitForSelector("canvas", { timeout: 10_000 });
    await page.screenshot({
      path: resolve(screenshotDir, `vessia-${viewport.name}.png`),
      fullPage: true
    });
    const canvasBuffer = await page.locator("canvas").screenshot({
      path: resolve(screenshotDir, `vessia-${viewport.name}-canvas.png`)
    });
    const stats = imageStats(canvasBuffer);
    if (stats.width < 100 || stats.height < 100 || stats.alphaPixels < 10 || stats.variance < 20) {
      throw new Error(`Canvas check failed for ${viewport.name}: ${JSON.stringify(stats)}`);
    }
    console.log(`[ok] ${viewport.name} canvas ${stats.width}x${stats.height}, variance ${stats.variance.toFixed(1)}`);
    await page.close();
  }
} finally {
  await browser.close();
}
