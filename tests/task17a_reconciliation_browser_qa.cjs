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
  startServer,
  targetSizes,
  visit,
  waitForPortClosed,
} = require("./telegram_recovery_dashboard_browser_support.cjs");

const ROOT = path.resolve(__dirname, "..");
const EVIDENCE = path.join(ROOT, ".omo", "evidence", "task-17a-reconciliation-ui");
const UI = "/operations/telegram-recovery-console/case-reconciliation-required";
const API = "/operations/telegram-recovery/case-reconciliation-required/reconciliation";
const IAP = { "X-Goog-IAP-JWT-Assertion": "browser-fixture" };
const candidateStates = ["ABSENT", "STALE", "INTEGRITY_FAILED", "UNAVAILABLE"];
const actions = [];
const requests = [];
const accessibility = [];
const contrasts = [];

function record(action, result) {
  actions.push({ action, result });
  console.error(`[task17a-browser] ${action}`);
}

const capture = (page, name) => screenshot(page, EVIDENCE, name, record);

async function captureRegion(page, locator, name) {
  await locator.scrollIntoViewIfNeeded();
  const target = path.join(EVIDENCE, name);
  const bytes = await page.screenshot({ path: target });
  assert(bytes.subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10])), `${name} PNG`);
  record("screenshot", { path: target, bytes: bytes.length, viewport: page.viewportSize() });
}

async function ledger(context, base) {
  return (await context.request.get(base + "/__fixture__/ledger")).json();
}

async function reset(context, base) {
  const response = await context.request.post(base + "/__fixture__/reset");
  assert(response.ok(), "fixture reset");
}

function instrument(page) {
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.hostname !== "127.0.0.1") requests.push({ external: request.url() });
    if (url.pathname.startsWith("/operations/telegram-recovery/")) {
      requests.push({ method: request.method(), path: url.pathname, body: request.postDataJSON() });
    }
  });
  page.on("pageerror", (error) => requests.push({ pageError: error.message }));
}

async function loadCandidate(page) {
  await page.locator('[data-recovery-action="load-evidence"] button').focus();
  await page.keyboard.press("Enter");
  await page.locator('[data-candidate-state="CANDIDATE"]').waitFor({ state: "visible" });
}

async function previewCandidate(page) {
  await page.locator("[data-preview-evidence]").focus();
  await page.keyboard.press("Enter");
  await page.locator("[data-reconciliation-approval]").waitFor({ state: "visible" });
}

async function assertCandidate(page) {
  assert(await page.locator("[data-candidate-attempt]").textContent() === "attempt-1", "exact attempt");
  assert(await page.locator("[data-candidate-part]").textContent() === "2 / part-2", "exact part");
  assert(await page.locator("[data-candidate-message-id]").textContent() === "202", "positive message ID");
  assert(await page.locator("[data-candidate-integrity]").textContent() === "VERIFIED", "integrity state");
  assert((await page.locator("[data-candidate-freshness]").textContent()).startsWith("CURRENT"), "freshness state");
  assert(await page.locator('[name="telegram_message_id"]').count() === 0, "no editable message ID");
  assert(!/target_fingerprint|payload_digest|confirmation_token|fixture-reconcile-token/.test(await page.locator("body").innerText()), "no unsafe evidence fields");
}

async function assertExactBodies() {
  const posts = requests.filter((item) => item.method === "POST" && item.path?.startsWith(API));
  const preview = posts.find((item) => item.path.endsWith("/preview"));
  const confirm = posts.find((item) => item.path.endsWith("/confirm"));
  assert(preview && Object.keys(preview.body).join() === "evidence_reference", "preview exact reference-only body");
  assert(confirm && Object.keys(confirm.body).sort().join() === "confirmation_token,evidence_reference", "confirm exact token/reference body");
  assert(JSON.stringify(preview.body.evidence_reference) === JSON.stringify(confirm.body.evidence_reference), "same exact evidence reference");
}

async function successFlow(page, context, base) {
  await reset(context, base);
  await visit(page, base, UI);
  await loadCandidate(page);
  await assertCandidate(page);
  await captureRegion(page, page.locator("[data-reconciliation-candidate]"), "desktop-1280-candidate.png");
  await previewCandidate(page);
  assert(await page.locator("[data-recovery-root]").getAttribute("data-state") === "APPROVAL_PENDING", "approval pending machine state");
  assert(await page.locator("[data-approval-part]").textContent() === "2", "approval exact part");
  assert(await page.locator("[data-approval-message-id]").textContent() === "202", "approval exact ID");
  assert(await page.locator(".confirmation-warning strong").count() === 1, "non-color one-way warning");
  await captureRegion(page, page.locator("[data-reconciliation-approval]"), "desktop-1280-approval-pending.png");
  await Promise.all([
    page.waitForEvent("framenavigated", (frame) => frame === page.mainFrame()),
    page.locator("[data-confirm-reconciliation]").dblclick(),
  ]);
  await page.waitForLoadState("networkidle");
  assert(await page.locator('[data-state="RECOVERED"]').count() === 1, "server-confirmed recovered state");
  const after = await ledger(context, base);
  assert(after.telegram === 0 && after.evidence_reads === 1 && after.preview_requests === 1 && after.confirm_requests === 1, "single transition zero transport ledger");
  await page.goBack({ waitUntil: "networkidle" });
  await page.goForward({ waitUntil: "networkidle" });
  await page.reload({ waitUntil: "networkidle" });
  const replay = await ledger(context, base);
  assert(replay.confirm_requests === 1 && replay.telegram === 0, "back reload do not replay");
  await capture(page, "desktop-1280-recovered.png");
  record("success-double-back-reload", replay);
}

async function candidateFailures(page, context, base, prefix) {
  for (const state of candidateStates) {
    await reset(context, base);
    await context.request.post(`${base}/__fixture__/candidate/${state}`);
    await visit(page, base, UI);
    await page.locator('[data-recovery-action="load-evidence"] button').click();
    const panel = page.locator(`[data-candidate-state="${state}"]`);
    await panel.waitFor({ state: "visible" });
    assert(await page.locator("[data-preview-evidence]").isDisabled(), `${state} no preview`);
    assert(await page.locator("[data-reconciliation-approval]").isHidden(), `${state} no confirm`);
    assert((await ledger(context, base)).telegram === 0, `${state} zero transport`);
    await captureRegion(page, panel, `${prefix}-${state.toLowerCase().replaceAll("_", "-")}.png`);
  }
  record(`${prefix}-candidate-failures`, "PASS");
}

async function driftFlows(page, context, base) {
  for (const stage of ["preview", "confirm"]) {
    await reset(context, base);
    await context.request.post(`${base}/__fixture__/drift/${stage}`);
    await visit(page, base, UI);
    await loadCandidate(page);
    if (stage === "preview") await page.locator("[data-preview-evidence]").click();
    else {
      await previewCandidate(page);
      await page.locator("[data-confirm-reconciliation]").click();
    }
    const error = page.locator('[data-error-kind="CANDIDATE_MISMATCH"]');
    await error.waitFor({ state: "visible" });
    assert(await error.evaluate((node) => node === document.activeElement), `${stage} drift focus`);
    assert(await page.locator('[data-candidate-state="CANDIDATE"]').isVisible(), `${stage} drift refreshed`);
    const calls = await ledger(context, base);
    assert(calls.evidence_reads === 2 && calls.telegram === 0, `${stage} exact refresh ledger`);
    await captureRegion(page, error, `desktop-1280-${stage}-drift.png`);
  }
  record("preview-confirm-drift", "PASS");
}

async function authAndCsrf(page, context, base) {
  await reset(context, base);
  await visit(page, base, UI);
  await context.setExtraHTTPHeaders({});
  await page.locator('[data-recovery-action="load-evidence"] button').click();
  await page.locator('[data-error-kind="AUTHENTICATION_REQUIRED"]').waitFor({ state: "visible" });
  assert(await page.locator('[data-recovery-error-action="reload-session"]').count() === 1, "401 session action");
  await context.setExtraHTTPHeaders(IAP);
  await visit(page, base, UI);
  await loadCandidate(page);
  await page.locator('input[name="csrf_token"]').evaluate((node) => { node.value = "invalid-csrf"; });
  await page.locator("[data-preview-evidence]").click();
  await page.locator('[data-error-kind="REQUEST_FORBIDDEN"]').waitFor({ state: "visible" });
  assert(await page.locator('[data-recovery-error-action="reload-session"]').count() === 1, "403 CSRF action");
  assert((await ledger(context, base)).telegram === 0, "auth failures zero transport");
  await captureRegion(page, page.locator("[data-recovery-error]"), "desktop-1280-auth-csrf.png");
  record("auth-csrf", "PASS");
}

async function mobileChecks(page, context, base) {
  await reset(context, base);
  await visit(page, base, UI);
  await loadCandidate(page);
  await assertCandidate(page);
  assert(!(await pageFacts(page)).overflow, "390 candidate no overflow");
  const styles = await koreanStyles(page, [".page-subtitle", ".recovery-risk-banner p", ".candidate-stop", ".confirmation-warning"]);
  assert(styles.every((item) => item.wordBreak === "keep-all" && item.overflowWrap === "anywhere"), "390 Korean wrapping");
  const targets = await targetSizes(page, [".main-content a", ".main-content button", ".mobile-nav-link"]);
  assert(targets.every((target) => target.width >= 44 && target.height >= 44), "390 targets 44 square");
  const contrast = await contrastFacts(page, "[data-candidate-integrity]");
  contrasts.push({ scheme: "light-mobile", ...contrast });
  assert(contrast.ratio >= 4.5, "candidate status contrast");
  accessibility.push({ viewport: page.viewportSize(), styles, targets, aria: await page.locator("body").ariaSnapshot() });
  await captureRegion(page, page.locator("[data-reconciliation-candidate]"), "mobile-390-candidate-reduced-motion.png");
  await candidateFailures(page, context, base, "mobile-390");
}

async function run() {
  fs.mkdirSync(EVIDENCE, { recursive: true });
  const runtime = await startServer(ROOT);
  const base = `http://127.0.0.1:${runtime.port}`;
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  let serverExit;
  try {
    const desktop = await browser.newContext({ viewport: { width: 1280, height: 900 }, colorScheme: "light", extraHTTPHeaders: IAP });
    const desktopPage = await desktop.newPage();
    instrument(desktopPage);
    await successFlow(desktopPage, desktop, base);
    await candidateFailures(desktopPage, desktop, base, "desktop-1280");
    await driftFlows(desktopPage, desktop, base);
    await authAndCsrf(desktopPage, desktop, base);
    const desktopContrast = await contrastFacts(desktopPage, ".recovery-error");
    contrasts.push({ scheme: "light-desktop", ...desktopContrast });
    assert(desktopContrast.ratio >= 4.5, "desktop error contrast");
    accessibility.push({ viewport: desktopPage.viewportSize(), aria: await desktopPage.locator("body").ariaSnapshot() });

    const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, reducedMotion: "reduce", colorScheme: "light", extraHTTPHeaders: IAP });
    const mobilePage = await mobile.newPage();
    instrument(mobilePage);
    await mobileChecks(mobilePage, mobile, base);

    const dark = await browser.newContext({ viewport: { width: 390, height: 844 }, colorScheme: "dark", extraHTTPHeaders: IAP });
    const darkPage = await dark.newPage();
    await reset(dark, base);
    await visit(darkPage, base, UI);
    await loadCandidate(darkPage);
    const darkContrast = await contrastFacts(darkPage, "[data-candidate-integrity]");
    contrasts.push({ scheme: "dark-mobile", ...darkContrast });
    assert(darkContrast.ratio >= 4.5 && !(await pageFacts(darkPage)).overflow, "dark 390 contrast and fit");
    await captureRegion(darkPage, darkPage.locator("[data-reconciliation-candidate]"), "mobile-390-dark-candidate.png");

    const noJs = await browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false, extraHTTPHeaders: IAP });
    const noJsPage = await noJs.newPage();
    const noJsResponse = await noJsPage.goto(base + UI, { waitUntil: "domcontentloaded" });
    assert(noJsResponse && noJsResponse.ok(), "noJS detail response");
    assert(!(await noJsPage.locator('[data-recovery-action="load-evidence"]').isVisible()), "noJS read only");
    assert(await noJsPage.locator('[name="telegram_message_id"]').count() === 0, "noJS no editable ID");
    assert(!(await pageFacts(noJsPage)).overflow, "noJS 390 fit");
    await captureRegion(noJsPage, noJsPage.locator("noscript"), "mobile-390-nojs-readonly.png");
    await assertExactBodies();
    assert(!requests.some((item) => item.external || item.pageError), "no external calls or page errors");
    await Promise.all([noJs.close(), dark.close(), mobile.close(), desktop.close()]);
  } finally {
    await browser.close();
    const exit = new Promise((resolve) => runtime.server.once("exit", resolve));
    runtime.server.kill();
    serverExit = await exit;
  }
  const portClosed = await waitForPortClosed(runtime.port);
  const cleanup = { browserClosed: true, serverExit, portClosed };
  record("cleanup", cleanup);
  fs.writeFileSync(path.join(EVIDENCE, "browser-actions.json"), JSON.stringify(actions, null, 2));
  fs.writeFileSync(path.join(EVIDENCE, "request-call-ledger.json"), JSON.stringify(requests, (key, value) => key === "confirmation_token" ? "[redacted]" : value, 2));
  fs.writeFileSync(path.join(EVIDENCE, "accessibility-layout-report.json"), JSON.stringify(accessibility, null, 2));
  fs.writeFileSync(path.join(EVIDENCE, "contrast-report.json"), JSON.stringify(contrasts, null, 2));
  fs.writeFileSync(path.join(EVIDENCE, "cleanup.json"), JSON.stringify(cleanup, null, 2));
  console.log(JSON.stringify({ status: "PASS", evidence: EVIDENCE, cleanup }, null, 2));
}

run().catch((error) => {
  console.error(error.stack || String(error));
  process.exitCode = 1;
});
