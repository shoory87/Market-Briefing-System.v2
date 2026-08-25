"use strict";

const fs = require("node:fs");
const path = require("node:path");
const { captureAt, captureNoJs, startRealChrome } = require("./real_chrome_browser_support.cjs");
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
const EVIDENCE = path.join(ROOT, ".omo", "evidence", "task-17b-audit-repair-ui");
const UI = "/operations/telegram-recovery-console/case-1";
const API = "/operations/telegram-recovery/case-1/audit-repair";
const IAP = { "X-Goog-IAP-JWT-Assertion": "browser-fixture" };
const actions = [];
const requests = [];
const accessibility = [];
const contrasts = [];

function record(action, result) {
  actions.push({ action, result });
  console.error(`[task17b-browser] ${action}`);
}
const capture = (page, name) => screenshot(page, EVIDENCE, name, record);
const ledger = async (context, base) => (await context.request.get(base + "/__fixture__/ledger")).json();
async function mode(context, base, value) {
  const reset = await context.request.post(base + "/__fixture__/reset");
  assert(reset.ok(), "fixture reset");
  const response = await context.request.post(`${base}/__fixture__/audit-repair/${value}`);
  assert(response.ok(), `fixture mode ${value}`);
}
function instrument(page) {
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.hostname !== "127.0.0.1") requests.push({ external: request.url() });
    if (url.pathname.startsWith(API)) {
      let body = null;
      try { body = request.postDataJSON(); } catch { body = "invalid"; }
      requests.push({ method: request.method(), path: url.pathname, body });
    }
  });
  page.on("pageerror", (error) => requests.push({ pageError: error.message }));
}
async function loadCandidate(page) {
  const button = page.locator('[data-audit-repair-action="load-candidate"] button');
  await button.waitFor({ state: "visible" });
  await button.focus();
  await page.keyboard.press("Enter");
  await page.locator('[data-audit-repair-candidate][data-state="CANDIDATE"], [data-audit-repair-candidate][data-state="EVENT_APPENDED"]').waitFor({ state: "visible" });
}
async function preview(page) {
  await page.locator("[data-audit-repair-preview]").focus();
  await page.keyboard.press("Enter");
  await page.locator("[data-audit-repair-approval]").waitFor({ state: "visible" });
}
async function assertCandidate(page) {
  const panel = page.locator("[data-audit-repair-candidate]");
  assert(/^[0-9a-f]{64}$/.test(await panel.locator("[data-audit-source-id]").textContent()), "source ID digest");
  assert(/^[0-9a-f]{64}$/.test(await panel.locator("[data-audit-failure-id]").textContent()), "failure ID digest");
  assert(/^[0-9a-f]{64}$/.test(await panel.locator("[data-audit-repair-id]").textContent()), "repair ID digest");
  assert(await panel.locator("[data-audit-missing-kind]").textContent() === "AUDIT_FAILURE_REMNANT", "missing kind");
  assert((await panel.locator("[data-audit-integrity]").textContent()).endsWith("CURRENT"), "fresh generation");
  assert(!/target|payload|transport|token|secret/i.test(await panel.innerText()), "candidate safe fields only");
  for (const name of ["case_id", "source_audit_event_id", "failure_id", "repair_audit_event_id", "receipt_id"]) {
    assert(await page.locator(`[name="${name}"]`).count() === 0, `no editable ${name}`);
  }
}
async function completeFlow(page, context, base, fixtureMode, expected) {
  await mode(context, base, fixtureMode);
  await visit(page, base, UI);
  await loadCandidate(page);
  await assertCandidate(page);
  await preview(page);
  assert(await page.locator("[data-audit-repair-root]").getAttribute("data-state") === "APPROVAL_PENDING", "approval pending state");
  assert(await page.locator("[data-audit-repair-approval]").getAttribute("data-purpose") === "complete_exact_failed_audit_append", "same actor purpose");
  assert(await page.locator("[data-audit-operation]").textContent() === "REPAIR_AUDIT_STATUS", "immutable operation");
  assert((await page.locator(".audit-repair-approval .confirmation-warning").innerText()).includes("0회"), "zero send warning");
  await page.locator("[data-audit-repair-confirm]").dblclick();
  const result = page.locator(`[data-audit-repair-result][data-state="${expected}"]`);
  await result.waitFor({ state: "visible" });
  assert(/receipt [0-9a-f]{64}/.test(await result.innerText()), `${expected} receipt identity`);
  assert(await page.locator(".recovery-facts dl div:first-child dd").textContent() === "검증됨", "projection refreshed");
  assert(!(await page.locator("[data-recovery-root] > .recovery-state").innerText()).includes("무결성 확인 불가"), "top projection refreshed");
  assert(await page.locator("[data-audit-repair-status]").textContent() === "복구 완료", "verified status label");
  assert(await page.locator('[data-audit-repair-action="load-candidate"]').isHidden(), "completed action hidden");
  await captureAt(page, result, EVIDENCE, `desktop-1280-${expected.toLowerCase()}.png`, record);
  const facts = await ledger(context, base);
  assert(facts.audit_repair_count === 1 && facts.audit_receipt_count === 1 && facts.telegram === 0 && facts.audit_telegram === 0, `${expected} exact ledger`);
  await page.goto(base + "/operations/telegram-recovery-console", { waitUntil: "networkidle" });
  await page.goBack({ waitUntil: "networkidle" });
  await page.reload({ waitUntil: "networkidle" });
  const replay = await ledger(context, base);
  assert(replay.audit_repair_count === 1 && replay.audit_receipt_count === 1 && replay.audit_confirm === 1, `${expected} no replay`);
  record(`complete-${expected}`, replay);
}
async function pendingResume(page, context, base) {
  await mode(context, base, "RECEIPT_PENDING");
  await visit(page, base, UI);
  await loadCandidate(page);
  await preview(page);
  await page.locator("[data-audit-repair-confirm]").click();
  const pending = page.locator('[data-audit-repair-result][data-state="RECEIPT_PENDING"]');
  await pending.waitFor({ state: "visible" });
  assert(await page.locator("[data-recovery-root]").getAttribute("data-state") === "RECEIPT_PENDING", "pending not verified");
  assert(!(await pending.innerText()).includes("VERIFIED"), "pending never claims verified");
  let facts = await ledger(context, base);
  assert(facts.audit_repair_count === 1 && facts.audit_receipt_count === 0 && facts.audit_confirm === 1 && facts.telegram === 0, "pending event-only ledger");
  await captureAt(page, pending, EVIDENCE, "desktop-1280-receipt-pending.png", record);
  await loadCandidate(page);
  assert(await page.locator("[data-audit-repair-candidate]").getAttribute("data-state") === "EVENT_APPENDED", "fresh resume candidate");
  await preview(page);
  await page.locator("[data-audit-repair-confirm]").click();
  const resumed = page.locator('[data-audit-repair-result][data-state="ALREADY_REPAIRED"]');
  await resumed.waitFor({ state: "visible" });
  assert(/receipt [0-9a-f]{64}/.test(await resumed.innerText()), "resume receipt identity");
  facts = await ledger(context, base);
  assert(facts.audit_repair_count === 1 && facts.audit_receipt_count === 1 && facts.audit_confirm === 2 && facts.telegram === 0, "resume no duplicate repair");
  record("receipt-pending-resume", facts);
}
async function failureMatrix(page, context, base) {
  for (const state of ["ABSENT", "STALE_CONFLICT", "INTEGRITY_UNREPAIRABLE", "UNAVAILABLE"]) {
    await mode(context, base, state);
    await visit(page, base, UI);
    await page.locator('[data-audit-repair-action="load-candidate"] button').click();
    if (state === "STALE_CONFLICT") await page.locator('[data-error-kind="STALE_CONFLICT"]').waitFor({ state: "visible" });
    else await page.locator(`[data-audit-repair-candidate][data-state="${state}"]`).waitFor({ state: "visible" });
    assert(await page.locator("[data-audit-repair-preview]").isDisabled(), `${state} preview locked`);
    assert((await ledger(context, base)).telegram === 0, `${state} Telegram zero`);
  }
  record("failure-matrix", "PASS");
}
async function authCsrfTamper(page, context, base) {
  await mode(context, base, "CANDIDATE");
  await visit(page, base, UI);
  await context.setExtraHTTPHeaders({});
  await page.locator('[data-audit-repair-action="load-candidate"] button').click();
  await page.locator('[data-error-kind="AUTHENTICATION_REQUIRED"]').waitFor({ state: "visible" });
  await context.setExtraHTTPHeaders(IAP);
  await visit(page, base, UI);
  await loadCandidate(page);
  await page.locator('input[name="csrf_token"]').evaluate((node) => { node.value = "invalid-csrf"; });
  await page.locator("[data-audit-repair-preview]").click();
  await page.locator('[data-error-kind="REQUEST_FORBIDDEN"]').waitFor({ state: "visible" });
  await visit(page, base, UI);
  await loadCandidate(page);
  await page.route(`**${API}/preview`, async (route) => route.continue({ postData: JSON.stringify({ candidate_reference: "f".repeat(64) }) }), { times: 1 });
  await page.locator("[data-audit-repair-preview]").click();
  await page.locator('[data-error-kind="STALE_CONFLICT"]').waitFor({ state: "visible" });
  await visit(page, base, UI);
  await loadCandidate(page);
  await preview(page);
  await context.setExtraHTTPHeaders({ "X-Goog-IAP-JWT-Assertion": "foreign-fixture" });
  await page.locator("[data-audit-repair-confirm]").click();
  await page.locator('[data-error-kind="STALE_CONFLICT"]').waitFor({ state: "visible" });
  await context.setExtraHTTPHeaders(IAP);
  assert((await ledger(context, base)).telegram === 0, "auth csrf tamper foreign zero send");
  record("auth-csrf-tamper-foreign", "PASS");
}
async function mobileVisual(page, context, base, name) {
  await mode(context, base, "CANDIDATE");
  await visit(page, base, UI);
  await loadCandidate(page);
  assert(!(await pageFacts(page)).overflow, `${name} no overflow`);
  const styles = await koreanStyles(page, [".audit-repair-heading p", ".audit-repair-result", ".audit-repair-plan dd"]);
  assert(styles.filter((item) => !item.missing).every((item) => item.wordBreak === "keep-all" && item.overflowWrap === "anywhere"), `${name} Korean wrapping`);
  const targets = await targetSizes(page, [".audit-repair-workbench button", ".mobile-nav-link"]);
  assert(targets.every((target) => target.width >= 44 && target.height >= 44), `${name} touch targets`);
  const contrast = await contrastFacts(page, "[data-audit-repair-status]");
  assert(contrast.ratio >= 4.5, `${name} contrast`);
  contrasts.push({ name, ...contrast });
  accessibility.push({ name, viewport: page.viewportSize(), styles, targets, aria: await page.locator("body").ariaSnapshot() });
  await captureAt(page, page.locator("[data-audit-repair-candidate]"), EVIDENCE, `${name}.png`, record);
}
async function run() {
  fs.mkdirSync(EVIDENCE, { recursive: true });
  const runtime = await startServer(ROOT);
  const base = `http://127.0.0.1:${runtime.port}`;
  const realChrome = await startRealChrome();
  let context;
  let noJs;
  let serverExit;
  let chromeCleanup;
  try {
    noJs = await realChrome.browser.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false, extraHTTPHeaders: IAP });
    const noJsPage = await noJs.newPage();
    const noJsResponse = await noJsPage.goto(base + UI, { waitUntil: "domcontentloaded" });
    assert(noJsResponse && noJsResponse.ok(), "noJS fixture response");
    await captureNoJs(noJsPage, EVIDENCE, "mobile-390-nojs-readonly.png", record);
    assert(!(await noJsPage.locator('[data-audit-repair-action="load-candidate"]').isVisible()), "noJS read only");
    await noJs.close();
    noJs = null;

    context = await realChrome.browser.newContext({ viewport: { width: 1280, height: 900 }, colorScheme: "light", extraHTTPHeaders: IAP });
    const brokenPage = await context.newPage();
    await brokenPage.setViewportSize({ width: 390, height: 844 });
    await brokenPage.route("**/static/telegram_audit_repair.js*", (route) => route.fulfill({ status: 200, contentType: "text/javascript", body: "{" }));
    const brokenResponse = await brokenPage.goto(base + UI, { waitUntil: "domcontentloaded" });
    assert(brokenResponse && brokenResponse.ok(), "script error fixture response");
    await capture(brokenPage, "mobile-390-script-error-readonly.png");
    assert(!(await brokenPage.locator('[data-audit-repair-action="load-candidate"]').isVisible()), "script error read only");
    await brokenPage.close();

    const page = await context.newPage();
    instrument(page);
    await completeFlow(page, context, base, "REPAIRED", "REPAIRED");
    await pendingResume(page, context, base);
    await completeFlow(page, context, base, "ALREADY_REPAIRED", "ALREADY_REPAIRED");
    await failureMatrix(page, context, base);
    await authCsrfTamper(page, context, base);
    await mode(context, base, "CANDIDATE");
    await visit(page, base, UI);
    await loadCandidate(page);
    await captureAt(page, page.locator("[data-audit-repair-candidate]"), EVIDENCE, "desktop-1280-candidate.png", record);

    await page.setViewportSize({ width: 390, height: 844 });
    await page.emulateMedia({ colorScheme: "light", reducedMotion: "reduce" });
    await mobileVisual(page, context, base, "mobile-390-light-reduced");
    await page.emulateMedia({ colorScheme: "dark", reducedMotion: "no-preference" });
    await mobileVisual(page, context, base, "mobile-390-dark");

    const posts = requests.filter((item) => item.method === "POST" && item.path.startsWith(API));
    const previewBody = posts.find((item) => item.path.endsWith("/preview") && item.body?.candidate_reference !== "f".repeat(64));
    const confirmBody = posts.find((item) => item.path.endsWith("/confirm"));
    assert(previewBody && Object.keys(previewBody.body).join() === "candidate_reference", "preview exact JSON");
    assert(confirmBody && Object.keys(confirmBody.body).sort().join() === "candidate_reference,confirmation_token", "confirm exact JSON");
    assert(previewBody.body.candidate_reference === confirmBody.body.candidate_reference, "same reference");
    assert(!requests.some((item) => item.external || item.pageError), "no external requests or page errors");
  } finally {
    if (context) await context.close();
    if (noJs) await noJs.close();
    chromeCleanup = await realChrome.close();
    const exit = new Promise((resolve) => runtime.server.once("exit", resolve));
    runtime.server.kill();
    serverExit = await exit;
  }
  const cleanup = { browserClosed: true, ...chromeCleanup, serverExit, portClosed: await waitForPortClosed(runtime.port) };
  record("cleanup", cleanup);
  const redact = (key, value) => key === "confirmation_token" ? "[redacted]" : value;
  fs.writeFileSync(path.join(EVIDENCE, "browser-actions.json"), JSON.stringify(actions, null, 2));
  fs.writeFileSync(path.join(EVIDENCE, "request-call-ledger.json"), JSON.stringify(requests, redact, 2));
  fs.writeFileSync(path.join(EVIDENCE, "accessibility-layout-report.json"), JSON.stringify(accessibility, null, 2));
  fs.writeFileSync(path.join(EVIDENCE, "contrast-report.json"), JSON.stringify(contrasts, null, 2));
  fs.writeFileSync(path.join(EVIDENCE, "cleanup.json"), JSON.stringify(cleanup, null, 2));
  console.log(JSON.stringify({ status: "PASS", evidence: EVIDENCE, cleanup }, null, 2));
}
run().catch((error) => {
  console.error(error.stack || String(error));
  process.exitCode = 1;
});
