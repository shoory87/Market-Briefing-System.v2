"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { startRealChrome } = require("./real_chrome_browser_support.cjs");
const {
  assert,
  pageFacts,
  startServer,
  targetSizes,
  visit,
  waitForPortClosed,
} = require("./telegram_recovery_dashboard_browser_support.cjs");

const ROOT = path.resolve(__dirname, "..");
const EVIDENCE = path.join(ROOT, ".omo", "evidence", "final-footer-contrast-repair");
const UI = "/operations/telegram-recovery-console/case-1";
const IAP = { "X-Goog-IAP-JWT-Assertion": "browser-fixture" };

async function contrast(page) {
  return page.locator(".environment-label").evaluate((label) => {
    const sidebar = label.closest(".sidebar");
    const parse = (value) => value.match(/\d+/g).slice(0, 3).map(Number);
    const channel = (value) => {
      const exact = value / 255;
      return exact <= 0.04045 ? exact / 12.92 : ((exact + 0.055) / 1.055) ** 2.4;
    };
    const luminance = (rgb) => 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
    const foreground = parse(getComputedStyle(label).color);
    const background = parse(getComputedStyle(sidebar).backgroundColor);
    const first = luminance(foreground.map(channel));
    const second = luminance(background.map(channel));
    return { foreground, background, ratio: (Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05) };
  });
}

async function capture(page, name, locator = null) {
  const target = path.join(EVIDENCE, name);
  const bytes = locator
    ? await locator.screenshot({ path: target })
    : await page.screenshot({ path: target, fullPage: true });
  assert(bytes.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10])), `${name} PNG`);
}

async function run() {
  fs.mkdirSync(EVIDENCE, { recursive: true });
  const runtime = await startServer(ROOT);
  const base = `http://127.0.0.1:${runtime.port}`;
  const chrome = await startRealChrome();
  const report = [];
  let cleanup;
  try {
    for (const colorScheme of ["light", "dark"]) {
      const context = await chrome.browser.newContext({ viewport: { width: 1280, height: 900 }, colorScheme, extraHTTPHeaders: IAP });
      const page = await context.newPage();
      await visit(page, base, UI);
      const facts = await contrast(page);
      report.push({ viewport: "desktop-1280", colorScheme, visible: true, ...facts });
      console.log(JSON.stringify(report.at(-1)));
      await capture(page, `desktop-1280-${colorScheme}-footer.png`, page.locator(".environment-label"));
      await capture(page, `desktop-1280-${colorScheme}-full-page.png`);
      await context.close();
    }
    for (const colorScheme of ["light", "dark"]) {
      const context = await chrome.browser.newContext({ viewport: { width: 390, height: 844 }, colorScheme, extraHTTPHeaders: IAP });
      const page = await context.newPage();
      await visit(page, base, UI);
      const visible = await page.locator(".environment-label").isVisible();
      const overflow = (await pageFacts(page)).overflow;
      const targets = await targetSizes(page, [".mobile-nav-link"]);
      report.push({ viewport: "mobile-390", colorScheme, visible, overflow, minimumTarget: Math.min(...targets.map((target) => Math.min(target.width, target.height))) });
      await capture(page, `mobile-390-${colorScheme}-full-page.png`);
      await context.close();
    }
  } finally {
    const chromeCleanup = await chrome.close();
    const exit = new Promise((resolve) => runtime.server.once("exit", resolve));
    runtime.server.kill();
    const serverExit = await exit;
    cleanup = { ...chromeCleanup, serverExit, portClosed: await waitForPortClosed(runtime.port) };
    fs.writeFileSync(path.join(EVIDENCE, "contrast-report.json"), JSON.stringify(report, null, 2));
    fs.writeFileSync(path.join(EVIDENCE, "cleanup.json"), JSON.stringify(cleanup, null, 2));
  }
  assert(report.filter((item) => item.viewport === "desktop-1280").every((item) => item.ratio >= 4.5), "desktop footer contrast >= 4.5");
  assert(report.filter((item) => item.viewport === "mobile-390").every((item) => !item.visible && !item.overflow && item.minimumTarget >= 44), "390 footer applicability and layout");
  console.log(JSON.stringify({ status: "PASS", report, cleanup }, null, 2));
}

run().catch((error) => {
  console.error(error.stack || String(error));
  process.exitCode = 1;
});
