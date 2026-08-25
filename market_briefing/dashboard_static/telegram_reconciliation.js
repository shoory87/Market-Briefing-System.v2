"use strict";

const reconciliationRoot = document.querySelector("[data-recovery-root]");
const evidenceForm = document.querySelector('[data-recovery-action="load-evidence"]');

if (reconciliationRoot && evidenceForm) {
  const apiPrefix = reconciliationRoot.dataset.apiPrefix;
  const caseId = reconciliationRoot.dataset.caseId;
  const candidatePanel = document.querySelector("[data-reconciliation-candidate]");
  const candidateFacts = candidatePanel.querySelector(".candidate-facts");
  const previewButton = document.querySelector("[data-preview-evidence]");
  const approvalPanel = document.querySelector("[data-reconciliation-approval]");
  const confirmButton = document.querySelector("[data-confirm-reconciliation]");
  const live = document.querySelector("[data-recovery-live]");
  const error = document.querySelector("[data-recovery-error]");
  const loadButton = evidenceForm.querySelector("button");
  let candidate = null;
  let approval = null;

  const csrfToken = () => evidenceForm.querySelector('input[name="csrf_token"]').value;
  const text = (selector, value) => {
    document.querySelector(selector).textContent = value;
  };
  const setLive = (message) => {
    live.textContent = message;
  };
  const clearError = () => {
    error.hidden = true;
    error.replaceChildren();
    delete error.dataset.errorKind;
  };
  const setBusy = (button, busy) => {
    if (busy) {
      button.dataset.idleLabel = button.textContent;
      button.textContent = button.dataset.busyLabel;
      button.disabled = true;
      button.setAttribute("aria-busy", "true");
      return;
    }
    button.textContent = button.dataset.idleLabel || button.textContent;
    button.disabled = false;
    button.removeAttribute("aria-busy");
  };
  const showError = (kind, message, actionLabel, action) => {
    error.replaceChildren(document.createTextNode(`${message} `));
    error.dataset.errorKind = kind;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button-secondary";
    button.dataset.recoveryErrorAction = action;
    button.textContent = actionLabel;
    button.addEventListener("click", () => {
      if (action === "reload-session") window.location.reload();
      else loadCandidate();
    });
    error.append(button);
    error.hidden = false;
    error.focus();
  };
  const requestJson = async (url, method, body) => {
    const options = {
      method,
      credentials: "same-origin",
      headers: { Accept: "application/json" },
    };
    if (body !== null) {
      options.headers["Content-Type"] = "application/json";
      options.headers["X-CSRF-Token"] = csrfToken();
      options.body = JSON.stringify(body);
    }
    const response = await fetch(url, options);
    return { response, payload: await response.json() };
  };
  const resetEvidence = () => {
    candidate = null;
    approval = null;
    previewButton.disabled = true;
    approvalPanel.hidden = true;
    candidateFacts.hidden = true;
    reconciliationRoot.dataset.state = "RECONCILIATION_REQUIRED";
  };
  const referenceIsSafe = (payload) => {
    const reference = payload.evidence_reference;
    const identity = reference && reference.identity;
    const part = identity && identity.part;
    return payload.status === "CANDIDATE"
      && identity && identity.case_id === caseId
      && typeof identity.attempt_id === "string" && identity.attempt_id.length > 0
      && part && typeof part.part_id === "string" && part.part_id.length > 0
      && Number.isInteger(part.part_index) && part.part_index > 0
      && Number.isSafeInteger(payload.telegram_message_id) && payload.telegram_message_id > 0
      && /^[0-9a-f]{64}$/.test(reference.byte_sha256)
      && typeof reference.generation === "string" && reference.generation.length > 0
      && typeof payload.created_at === "string" && !Number.isNaN(Date.parse(payload.created_at));
  };
  const renderCandidate = (payload) => {
    candidate = {
      reference: payload.evidence_reference,
      partIndex: payload.evidence_reference.identity.part.part_index,
      messageId: payload.telegram_message_id,
    };
    candidatePanel.hidden = false;
    candidatePanel.dataset.candidateState = "CANDIDATE";
    candidateFacts.hidden = false;
    text("[data-candidate-attempt]", payload.evidence_reference.identity.attempt_id);
    text("[data-candidate-part]", `${candidate.partIndex} / ${payload.evidence_reference.identity.part.part_id}`);
    text("[data-candidate-message-id]", String(candidate.messageId));
    const integrity = document.querySelector("[data-candidate-integrity]");
    integrity.className = "recovery-state recovery-state-success";
    integrity.textContent = "VERIFIED";
    text("[data-candidate-freshness]", `CURRENT · ${payload.created_at}`);
    document.querySelector("[data-candidate-freshness]").dataset.freshnessState = "CURRENT";
    text("[data-candidate-digest]", payload.evidence_reference.byte_sha256);
    text("[data-candidate-generation]", payload.evidence_reference.generation);
    document.querySelector("[data-candidate-stop]").hidden = true;
    previewButton.disabled = false;
    setLive("권위 증거 후보가 검증됐습니다.");
  };
  const renderStop = (status) => {
    const messages = {
      ABSENT: "증거 후보가 없습니다. 조작을 중단하고 조회 전용으로 유지합니다.",
      STALE: "증거가 현재 사례와 일치하지 않습니다. 새 후보를 다시 조회해야 합니다.",
      INTEGRITY_FAILED: "증거 무결성 검증이 실패해 조작이 잠겼습니다.",
      UNAVAILABLE: "증거 저장소를 사용할 수 없습니다. 조회 전용으로 두고 나중에 다시 시도하세요.",
    };
    resetEvidence();
    candidatePanel.hidden = false;
    candidatePanel.dataset.candidateState = status;
    const integrity = document.querySelector("[data-candidate-integrity]");
    const tone = status === "INTEGRITY_FAILED" ? "error" : "warning";
    integrity.className = `recovery-state recovery-state-${tone}`;
    integrity.textContent = status;
    const stop = document.querySelector("[data-candidate-stop]");
    stop.textContent = messages[status] || messages.UNAVAILABLE;
    stop.hidden = false;
    if (status === "INTEGRITY_FAILED") loadButton.disabled = true;
    setLive(`${status} · 증거 기반 조작 차단`);
  };
  const refreshMismatch = async (phase) => {
    resetEvidence();
    await loadCandidate(false);
    showError("CANDIDATE_MISMATCH", `${phase} 중 후보가 변경되어 권위 증거를 다시 조회했습니다.`, "후보 다시 조회", "retry-evidence");
  };
  const handleRequestFailure = async (phase, result) => {
    resetEvidence();
    const status = result.response.status;
    if (status === 401) {
      showError("AUTHENTICATION_REQUIRED", "IAP 세션이 필요합니다.", "세션 다시 확인", "reload-session");
    } else if (status === 403) {
      showError("REQUEST_FORBIDDEN", "세션 또는 CSRF 확인이 만료됐습니다.", "페이지에서 세션 갱신", "reload-session");
    } else if (status === 409 || status === 410) {
      await refreshMismatch(phase);
    } else {
      showError("RECOVERY_UNAVAILABLE", `${phase}을 완료하지 못했습니다.`, "나중에 다시 조회", "retry-evidence");
    }
  };
  async function loadCandidate(focusOnFailure = true) {
    if (evidenceForm.dataset.busy === "true") return;
    evidenceForm.dataset.busy = "true";
    clearError();
    resetEvidence();
    setBusy(loadButton, true);
    setLive("IAP 경계에서 권위 증거를 확인하고 있습니다.");
    try {
      const result = await requestJson(`${apiPrefix}/${caseId}/reconciliation/evidence`, "GET", null);
      if (result.response.status === 401 || result.response.status === 403) {
        await handleRequestFailure("증거 조회", result);
      } else if (result.response.ok && referenceIsSafe(result.payload)) {
        renderCandidate(result.payload);
      } else if (["ABSENT", "STALE", "INTEGRITY_FAILED", "UNAVAILABLE"].includes(result.payload.status)) {
        renderStop(result.payload.status);
        if (focusOnFailure) candidatePanel.focus();
      } else {
        renderStop("INTEGRITY_FAILED");
        showError("INVALID_EVIDENCE", "안전한 증거 계약을 확인할 수 없어 조작이 잠겼습니다.", "페이지에서 세션 갱신", "reload-session");
      }
    } catch (failure) {
      renderStop("UNAVAILABLE");
      if (focusOnFailure) showError("NETWORK_UNAVAILABLE", "증거 조회 연결을 완료하지 못했습니다.", "나중에 다시 조회", "retry-evidence");
    } finally {
      evidenceForm.dataset.busy = "false";
      setBusy(loadButton, false);
      if (candidatePanel.dataset.candidateState === "INTEGRITY_FAILED") loadButton.disabled = true;
    }
  }

  evidenceForm.addEventListener("submit", (event) => {
    event.preventDefault();
    loadCandidate();
  });
  previewButton.addEventListener("click", async () => {
    if (!candidate || previewButton.dataset.busy === "true") return;
    previewButton.dataset.busy = "true";
    clearError();
    setBusy(previewButton, true);
    const selected = candidate;
    try {
      const result = await requestJson(`${apiPrefix}/${caseId}/reconciliation/preview`, "POST", { evidence_reference: selected.reference });
      const exact = result.response.ok
        && JSON.stringify(result.payload.evidence_reference) === JSON.stringify(selected.reference)
        && result.payload.part_index === selected.partIndex
        && result.payload.telegram_message_id === selected.messageId;
      if (!exact) {
        if (result.response.ok) await refreshMismatch("미리보기");
        else await handleRequestFailure("미리보기", result);
        return;
      }
      approval = { confirmationToken: result.payload.confirmation_token, reference: selected.reference };
      text("[data-approval-part]", String(result.payload.part_index));
      text("[data-approval-message-id]", String(result.payload.telegram_message_id));
      reconciliationRoot.dataset.state = "APPROVAL_PENDING";
      approvalPanel.hidden = false;
      confirmButton.focus();
      setLive("증거와 일치하는 긍정 증언이 승인 대기 중입니다.");
    } catch (failure) {
      renderStop("UNAVAILABLE");
      showError("NETWORK_UNAVAILABLE", "미리보기 연결을 완료하지 못했습니다.", "후보 다시 조회", "retry-evidence");
    } finally {
      previewButton.dataset.busy = "false";
      if (candidate) setBusy(previewButton, false);
    }
  });
  confirmButton.addEventListener("click", async () => {
    if (!approval || confirmButton.dataset.busy === "true") return;
    confirmButton.dataset.busy = "true";
    clearError();
    setBusy(confirmButton, true);
    const selected = approval;
    try {
      const result = await requestJson(`${apiPrefix}/${caseId}/reconciliation/confirm`, "POST", {
        confirmation_token: selected.confirmationToken,
        evidence_reference: selected.reference,
      });
      if (result.response.ok && result.payload.status === "RECONCILED") {
        approval = null;
        window.location.reload();
        return;
      }
      await handleRequestFailure("최종 확인", result);
    } catch (failure) {
      renderStop("UNAVAILABLE");
      showError("NETWORK_UNAVAILABLE", "최종 확인 연결을 완료하지 못했습니다.", "후보 다시 조회", "retry-evidence");
    } finally {
      confirmButton.dataset.busy = "false";
      if (approval) setBusy(confirmButton, false);
    }
  });
}
