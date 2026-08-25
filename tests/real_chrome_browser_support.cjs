"use strict";

const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawn } = require("node:child_process");
const { chromium } = require("playwright");

async function captureAt(page, locator, evidence, name, record) {
  await locator.scrollIntoViewIfNeeded();
  const target = path.join(evidence, name);
  const bytes = await page.screenshot({ path: target });
  record("screenshot", { path: target, bytes: bytes.length, viewport: page.viewportSize() });
}

async function captureNoJs(page, evidence, name, record) {
  const target = path.join(evidence, name);
  const bytes = await page.screenshot({ path: target });
  const png = bytes.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]));
  if (!png) throw new Error(`${name}: PNG signature`);
  record("screenshot", { path: target, bytes: bytes.length, viewport: page.viewportSize() });
}

async function startRealChrome() {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "task17b-real-chrome-"));
  const process = spawn("C:/Program Files/Google/Chrome/Application/chrome.exe", [
    "--headless=new",
    "--no-first-run",
    "--disable-default-apps",
    "--disable-background-networking",
    "--remote-debugging-port=0",
    `--user-data-dir=${profile}`,
    "about:blank",
  ], { stdio: ["ignore", "ignore", "pipe"] });
  const endpoint = await new Promise((resolve, reject) => {
    let output = "";
    const timeout = setTimeout(() => reject(new Error(`real Chrome readiness timeout\n${output}`)), 15000);
    const inspect = (chunk) => {
      output += chunk.toString();
      const match = output.match(/DevTools listening on (ws:\/\/[^\s]+)/);
      if (match) {
        clearTimeout(timeout);
        resolve(match[1]);
      }
    };
    process.stderr.on("data", inspect);
    process.once("exit", (code) => reject(new Error(`real Chrome exited before ready: ${code}\n${output}`)));
  });
  const browser = await chromium.connectOverCDP(endpoint);
  return {
    browser,
    async close() {
      await browser.close();
      const code = await new Promise((resolve, reject) => {
        const timeout = setTimeout(() => reject(new Error("real Chrome teardown timeout")), 10000);
        process.once("exit", (exitCode) => {
          clearTimeout(timeout);
          resolve(exitCode);
        });
        process.kill();
      });
      fs.rmSync(profile, { recursive: true, force: true });
      return { chromeExit: code, profileRemoved: true };
    },
  };
}

module.exports = { captureAt, captureNoJs, startRealChrome };
