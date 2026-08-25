"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");
const {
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
} = require("./telegram_recovery_dashboard_browser_support.cjs");

const ROOT = path.resolve(__dirname, "..");
const EVIDENCE = path.join(ROOT, ".omo", "evidence", "task-13-telegram-recovery");
const ACTION_CASE = "case-action-required-" + "a".repeat(72);
const UI = "/operations/telegram-recovery-console";
const STATES = [
  ["action-required", ACTION_CASE],
  ["executing", "case-executing"],
  ["retry-wait", "case-retry-wait"],
  ["reconciliation-required", "case-reconciliation-required"],
  ["recovered", "case-recovered"],
  ["closed", "case-closed"],
  ["integrity-unavailable", "case-1"],
];
const actions = [];
const accessibility = [];
const contrasts = [];

function record(action, result) {
  actions.push({ action, result, at: new Date().toISOString() });
  console.error(`[browser-qa] ${action}`);
}

const capture = (page, name) => screenshot(page, EVIDENCE, name, record);

async function run() {
  fs.mkdirSync(EVIDENCE, { recursive: true });
  const runtime = await startServer(ROOT);
  const prefeatureRuntime = await startServer(ROOT, "prefeature_app");
  const base = `http://127.0.0.1:${runtime.port}`;
  const prefeatureBase = `http://127.0.0.1:${prefeatureRuntime.port}`;
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  const external = [];
  let cleanup;
  try {
    const desktop = await browser.newContext({
      viewport: { width: 1280, height: 900 },
      extraHTTPHeaders: { "X-Goog-IAP-JWT-Assertion": "browser-fixture" },
    });
    const page = await desktop.newPage();
    page.on("request", (request) => {
      const url = new URL(request.url());
      if (url.hostname !== "127.0.0.1") external.push(request.url());
    });
    page.on("pageerror", (error) => record("pageerror", error.message));
    await desktop.request.post(base + "/__fixture__/reset");
    await visit(page, base, UI);
    assert(await page.locator(".recovery-case-row").count() === 7, "all deterministic states visible");
    assert((await pageFacts(page)).currentNav === 1, "recovery navigation current");
    assert(!(await pageFacts(page)).overflow, "desktop list overflow");
    await capture(page, "desktop-list.png");
    record("desktop-list", "PASS");

    await page.locator(`a[href="${UI}/${ACTION_CASE}"]`).click();
    await page.locator('[data-recovery-action="preview"] button').focus();
    await page.keyboard.press("Enter");
    await page.locator("[data-approval-panel]").waitFor({ state: "visible" });
    assert(await page.locator("[data-suffix-parts]").textContent() === "2, 3", "entire suffix preview");
    assert(await page.locator("[data-authorized-part]").textContent() === "2", "single lowest part");
    assert(await page.locator("[data-recovery-root]").getAttribute("data-state") === "APPROVAL_PENDING", "approval pending state");
    await capture(page, "desktop-approval-pending.png");
    await desktop.request.post(base + "/__fixture__/stale-next");
    await page.locator("[data-confirm-recovery]").press("Enter");
    await page.locator("[data-recovery-error]").waitFor({ state: "visible" });
    assert(await page.locator("[data-recovery-error]").evaluate((node) => node === document.activeElement), "stale error focus");
    record("stale-refresh", "PASS");

    await page.locator("[data-recovery-error] a").click();
    await page.locator('[data-recovery-action="preview"] button').click();
    await page.locator("[data-approval-panel]").waitFor({ state: "visible" });
    await page.locator("[data-confirm-recovery]").dblclick();
    await page.waitForLoadState("networkidle");
    assert(await page.locator('[data-state="RECOVERED"]').count() >= 1, "server-confirmed recovered state");
    const afterRecovery = await desktop.request.get(base + "/__fixture__/ledger");
    const recoveryLedger = await afterRecovery.json();
    assert(recoveryLedger.telegram === 1 && recoveryLedger.confirm === 2, "double click one-call ledger");
    await page.reload({ waitUntil: "networkidle" });
    const afterReload = await (await desktop.request.get(base + "/__fixture__/ledger")).json();
    assert(afterReload.telegram === 1 && afterReload.confirm === 2, "reload does not replay");
    record("confirm-double-click-back-reload", recoveryLedger);

    await desktop.request.post(base + "/__fixture__/reset");
    for (const [label, id] of STATES) {
      await visit(page, base, `${UI}/${id}`);
      if (label !== "action-required" && label !== "reconciliation-required") {
        assert(await page.locator("[data-recovery-action]").count() === 0, `${id} read only`);
      }
      await capture(page, `desktop-${label}.png`);
    }
    record("desktop-all-states", "PASS");
    await visit(page, base, `${UI}/case-closed`);
    const neutralContrast = await contrastFacts(page, ".recovery-state-neutral");
    contrasts.push({ scheme: "light", ...neutralContrast });
    assert(neutralContrast.ratio >= 4.5, "neutral state contrast");
    await visit(page, base, `${UI}/${ACTION_CASE}`);
    await page.evaluate(() => { document.documentElement.style.zoom = "2"; });
    assert(!(await pageFacts(page)).overflow, "desktop 200% zoom overflow");
    const zoomGroups = await semanticWrapFacts(page, [".page-subtitle", ".recovery-risk-banner p"]);
    assert(zoomGroups.every((item) => item.groups.every((group) => group.rectCount === 1 && group.width <= group.parentWidth)), "desktop zoom semantic groups");
    await capture(page, "desktop-200pct-cjk.png");
    await page.evaluate(() => { document.documentElement.style.zoom = "1"; });

    const mobile = await browser.newContext({
      viewport: { width: 390, height: 844 },
      reducedMotion: "reduce",
      extraHTTPHeaders: { "X-Goog-IAP-JWT-Assertion": "browser-fixture" },
    });
    const mobilePage = await mobile.newPage();
    await visit(mobilePage, base, UI);
    const listCjk = await koreanStyles(mobilePage, [".page-subtitle", ".section-heading > span"]);
    assert(listCjk.every((item) => item.wordBreak === "keep-all" && item.overflowWrap === "anywhere"), "list Korean line breaking");
    await mobile.request.post(base + "/__fixture__/reset");
    for (const [label, id] of STATES) {
      await visit(mobilePage, base, `${UI}/${id}`);
      assert(!(await pageFacts(mobilePage)).overflow, `390px ${label} overflow`);
      await capture(mobilePage, `mobile-390-${label}.png`);
    }
    record("mobile-all-states", "PASS");
    await visit(mobilePage, base, `${UI}/case-reconciliation-required`);
    assert(await mobilePage.locator("[data-recovery-semantic-group]").count() >= 2, "semantic grouping markers");
    await mobilePage.evaluate(() => {
      const render = (selector, segments) => {
        const parent = document.querySelector(selector);
        parent.replaceChildren();
        for (const [index, segment] of segments.entries()) {
          const container = segment.group ? document.createElement("span") : document.createDocumentFragment();
          if (segment.group) {
            container.className = "recovery-semantic-group";
            container.dataset.recoverySemanticGroup = "true";
          }
          for (const [wordIndex, word] of segment.text.split(" ").entries()) {
            if (wordIndex > 0) container.append(" ");
            const token = document.createElement("span");
            token.dataset.stressToken = "true";
            token.textContent = word;
            container.append(token);
          }
          if (index > 0) parent.append(" ");
          parent.append(container);
        }
      };
      render(".page-subtitle", [
        { group: false, text: "운영자가 확인해야 하는 긴 한국어 안내 문장은 조사와 어미가 분리되지 않도록" },
        { group: true, text: "자연스럽게 줄바꿈되어야 합니다." },
      ]);
      render(".recovery-risk-banner p", [
        { group: false, text: "Telegram에서 확인한 양의 message ID로 발송 사실을 증명할 수 있지만 승인할" },
        { group: true, text: "수 있는 범위와" },
        { group: false, text: "실행 상태는 반드시 함께 확인해야 합니다." },
      ]);
    });
    const semanticFacts = await semanticWrapFacts(mobilePage, [".page-subtitle", ".recovery-risk-banner p"]);
    assert(semanticFacts.every((item) => item.groups.length > 0 && item.groups.every((group) => group.rectCount === 1 && group.width <= group.parentWidth) && !item.standaloneTerminal && !item.splitAuxiliary), "semantic line groups");
    assert(!(await pageFacts(mobilePage)).overflow, "long CJK stress overflow");
    await capture(mobilePage, "mobile-390-cjk-stress.png");
    accessibility.push({ semanticFacts, zoomGroups });
    await capture(mobilePage, "mobile-390-reconciliation.png");
    await mobilePage.locator('[data-recovery-action="load-evidence"] button').click();
    await mobilePage.locator('[data-candidate-state="CANDIDATE"]').waitFor({ state: "visible" });
    assert(await mobilePage.locator('[name="telegram_message_id"]').count() === 0, "no editable reconciliation ID");
    const detailCjk = await koreanStyles(mobilePage, [".page-subtitle", ".recovery-risk-banner p", ".recovery-live", ".recovery-action small"]);
    assert(detailCjk.every((item) => item.wordBreak === "keep-all" && item.overflowWrap === "anywhere"), "detail Korean line breaking");
    const targets = await targetSizes(mobilePage, [".main-content a", ".main-content button", ".mobile-nav-link"]);
    accessibility.push({ viewport: 390, listCjk, detailCjk, targets });
    assert(targets.every((target) => target.width >= 44 && target.height >= 44), "390px interactive target minimum");
    await mobilePage.locator("[data-preview-evidence]").click();
    await mobilePage.locator("[data-reconciliation-approval]").waitFor({ state: "visible" });
    await Promise.all([
      mobilePage.waitForEvent("framenavigated", (frame) => frame === mobilePage.mainFrame()),
      mobilePage.locator("[data-confirm-reconciliation]").click(),
    ]);
    assert(!(await pageFacts(mobilePage)).overflow, "390px detail overflow");
    assert(!(await pageFacts(mobilePage)).rawMarkers, "raw marker leak");
    record("reconciliation-evidence-backed", "PASS");

    await mobile.request.post(base + "/__fixture__/outage/true");
    const outage = await visit(mobilePage, base, UI);
    assert(outage.status() === 503, "outage status");
    assert(await mobilePage.locator('[data-recovery-outage="503"]').count() === 1, "outage safe view");
    await capture(mobilePage, "mobile-390-outage.png");
    await mobile.request.post(base + "/__fixture__/outage/false");
    record("outage", "PASS");

    const noJs = await browser.newContext({
      viewport: { width: 390, height: 844 },
      javaScriptEnabled: false,
      extraHTTPHeaders: { "X-Goog-IAP-JWT-Assertion": "browser-fixture" },
    });
    const noJsPage = await noJs.newPage();
    await visit(noJsPage, base, `${UI}/case-reconciliation-required`);
    assert(!(await noJsPage.locator('[data-recovery-action="load-evidence"]').isVisible()), "no-JS controls hidden");
    assert(!(await pageFacts(noJsPage)).overflow, "no-JS 390px overflow");
    const noJsCjk = await koreanStyles(noJsPage, [".locked-notice"]);
    assert(noJsCjk.every((item) => item.wordBreak === "keep-all" && item.overflowWrap === "anywhere"), "no-JS Korean line breaking");
    record("no-js-read-only", "PASS");

    await visit(page, prefeatureBase, `${UI}/${ACTION_CASE}`);
    assert(await page.locator('[data-state="PREFEATURE_READ_ONLY"][data-recovery-readonly="true"]').count() === 1, "prefeature machine state");
    assert(await page.locator("[data-recovery-action]").count() === 0, "prefeature controls absent");
    await capture(page, "desktop-prefeature-readonly.png");
    await visit(mobilePage, prefeatureBase, `${UI}/${ACTION_CASE}`);
    assert(!(await pageFacts(mobilePage)).overflow, "prefeature 390px overflow");
    await capture(mobilePage, "mobile-390-prefeature-readonly.png");
    record("prefeature-read-only", "PASS");

    const dark = await browser.newContext({
      viewport: { width: 390, height: 844 },
      colorScheme: "dark",
      extraHTTPHeaders: { "X-Goog-IAP-JWT-Assertion": "browser-fixture" },
    });
    const darkPage = await dark.newPage();
    await visit(darkPage, base, `${UI}/case-closed`);
    const darkContrast = await contrastFacts(darkPage, ".recovery-state-neutral");
    contrasts.push({ scheme: "dark", ...darkContrast });
    assert(darkContrast.ratio >= 4.5, "dark neutral state contrast");
    await capture(darkPage, "mobile-390-dark-closed.png");
    await dark.close();
    await noJs.close();
    await mobile.close();
    await desktop.close();
    assert(external.length === 0, "external request observed");
    record("external-calls", external);
  } finally {
    await browser.close();
    runtime.server.kill();
    prefeatureRuntime.server.kill();
    cleanup = await Promise.all([
      new Promise((resolve) => runtime.server.once("exit", (code) => resolve(code))),
      new Promise((resolve) => prefeatureRuntime.server.once("exit", (code) => resolve(code))),
    ]);
  }
  const portClosed = await waitForPortClosed(runtime.port);
  const prefeaturePortClosed = await waitForPortClosed(prefeatureRuntime.port);
  record("cleanup", { browserClosed: true, serverExit: cleanup, portClosed, prefeaturePortClosed });
  fs.writeFileSync(path.join(EVIDENCE, "browser-actions.json"), JSON.stringify(actions, null, 2));
  fs.writeFileSync(path.join(EVIDENCE, "accessibility-layout-report.json"), JSON.stringify(accessibility, null, 2));
  fs.writeFileSync(path.join(EVIDENCE, "contrast-report.json"), JSON.stringify(contrasts, null, 2));
  console.log(JSON.stringify({ status: "PASS", port: runtime.port, actions }, null, 2));
}

run().catch((error) => {
  console.error(error.stack || String(error));
  process.exitCode = 1;
});
