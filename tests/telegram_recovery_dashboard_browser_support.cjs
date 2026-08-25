"use strict";

const { spawn } = require("node:child_process");
const fs = require("node:fs");
const net = require("node:net");
const path = require("node:path");

function startServer(root, appName = "app") {
  return new Promise((resolve, reject) => {
    const python = path.join(root, ".venv", "Scripts", "python.exe");
    const server = spawn(python, [
      "-m", "uvicorn",
      `tests.dashboard_telegram_recovery_dashboard_fixture:${appName}`,
      "--host", "127.0.0.1",
      "--port", "0",
      "--log-level", "info",
    ], { cwd: root, stdio: ["ignore", "pipe", "pipe"] });
    let output = "";
    const timeout = setTimeout(() => reject(new Error("readiness event timeout")), 15000);
    const inspect = (chunk) => {
      output += chunk.toString();
      const match = output.match(/http:\/\/127\.0\.0\.1:(\d+)/);
      if (match) {
        clearTimeout(timeout);
        resolve({ server, port: Number(match[1]), startup: output });
      }
    };
    server.stdout.on("data", inspect);
    server.stderr.on("data", inspect);
    server.once("exit", (code) => reject(new Error(`server exited before ready: ${code}\n${output}`)));
  });
}

function assert(condition, message) {
  if (!condition) throw new Error(message);
}

function waitForPortClosed(port) {
  const deadline = Date.now() + 5000;
  return new Promise((resolve, reject) => {
    const probe = () => {
      const socket = net.connect({ host: "127.0.0.1", port });
      socket.once("connect", () => {
        socket.destroy();
        if (Date.now() >= deadline) reject(new Error("fixture port remained open"));
        else setImmediate(probe);
      });
      socket.once("error", () => resolve(true));
    };
    probe();
  });
}

async function pageFacts(page) {
  return page.evaluate(() => ({
    overflow: document.documentElement.scrollWidth > document.documentElement.clientWidth,
    rawMarkers: /fixture-(preview|reconcile)-token|fixture-operator|operator@example\.test/.test(document.body.innerText),
    currentNav: Array.from(document.querySelectorAll('[aria-current="page"]')).filter((node) => node.getBoundingClientRect().height > 0).length,
    jsErrors: window.__qaErrors || 0,
  }));
}

async function koreanStyles(page, selectors) {
  return page.evaluate((items) => items.map((selector) => {
    const node = document.querySelector(selector);
    if (!node) return { selector, missing: true };
    const style = getComputedStyle(node);
    return { selector, wordBreak: style.wordBreak, overflowWrap: style.overflowWrap };
  }), selectors);
}

async function semanticWrapFacts(page, selectors) {
  return page.evaluate((items) => items.map((selector) => {
    const parent = document.querySelector(selector);
    const groups = Array.from(parent.querySelectorAll("[data-recovery-semantic-group]")).map((node) => ({
      rectCount: node.getClientRects().length,
      width: node.getBoundingClientRect().width,
      parentWidth: parent.getBoundingClientRect().width,
    }));
    const tokens = Array.from(parent.querySelectorAll("[data-stress-token]")).map((node) => ({
      text: node.textContent,
      top: Math.round(node.getBoundingClientRect().top),
    }));
    const lines = [];
    for (const token of tokens) {
      const line = lines.find((item) => item.top === token.top);
      if (line) line.tokens.push(token.text);
      else lines.push({ top: token.top, tokens: [token.text] });
    }
    lines.sort((first, second) => first.top - second.top);
    const last = lines.at(-1)?.tokens || [];
    return {
      selector,
      groups,
      standaloneTerminal: last.length === 1 && /(?:합니다|됩니다|있습니다|없습니다|가능합니다)\.$/.test(last[0]),
      splitAuxiliary: lines.some((line, index) => line.tokens.at(-1) === "수" && lines[index + 1]?.tokens[0] === "있는"),
    };
  }), selectors);
}

async function targetSizes(page, selectors) {
  return page.evaluate((items) => items.flatMap((selector) => Array.from(document.querySelectorAll(selector)).filter((node) => node.getBoundingClientRect().height > 0).map((node) => {
    const box = node.getBoundingClientRect();
    return { selector, width: box.width, height: box.height };
  })), selectors);
}

async function contrastFacts(page, selector) {
  return page.locator(selector).evaluate((node, exactSelector) => {
    const parse = (value) => value.match(/\d+/g).slice(0, 3).map(Number);
    const luminance = (rgb) => 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
    const channel = (value) => { const exact = value / 255; return exact <= 0.04045 ? exact / 12.92 : ((exact + 0.055) / 1.055) ** 2.4; };
    const foreground = parse(getComputedStyle(node).color);
    const background = parse(getComputedStyle(document.body).backgroundColor);
    const first = luminance(foreground.map(channel));
    const second = luminance(background.map(channel));
    return { selector: exactSelector, foreground, background, ratio: (Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05) };
  }, selector);
}

async function screenshot(page, evidence, name, record) {
  await page.evaluate(() => new Promise((resolve) => {
    window.scrollTo(0, 0);
    requestAnimationFrame(() => resolve());
  }));
  const target = path.join(evidence, name);
  const session = await page.context().newCDPSession(page);
  const viewport = page.viewportSize();
  const metrics = await session.send("Page.getLayoutMetrics");
  const visual = metrics.cssVisualViewport;
  const capture = await session.send("Page.captureScreenshot", {
    format: "png",
    fromSurface: true,
    captureBeyondViewport: false,
    clip: {
      x: visual.pageX,
      y: visual.pageY,
      width: visual.clientWidth,
      height: visual.clientHeight,
      scale: viewport.width / visual.clientWidth,
    },
  });
  await session.detach();
  const bytes = Buffer.from(capture.data, "base64");
  fs.writeFileSync(target, bytes);
  assert(bytes.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10])), `${name}: PNG signature`);
  assert(bytes.length > 10000, `${name}: nonblank capture`);
  record("screenshot", { path: target, bytes: bytes.length, viewport: page.viewportSize() });
  return target;
}

async function visit(page, base, suffix) {
  const response = await page.goto(base + suffix, { waitUntil: "networkidle" });
  assert(response, `missing navigation response: ${suffix}`);
  return response;
}

module.exports = {
  assert,
  contrastFacts,
  koreanStyles,
  pageFacts,
  screenshot,
  semanticWrapFacts,
  startServer,
  targetSizes,
  visit,
  waitForPortClosed,
};
