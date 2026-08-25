"use strict";

const auditRoot = document.querySelector("[data-audit-repair-root]");
const recoveryRoot = document.querySelector("[data-recovery-root]");

if (auditRoot && recoveryRoot) {
  const form = auditRoot.querySelector('[data-audit-repair-action="load-candidate"]');
  const loadButton = form.querySelector("button");
  const candidatePanel = auditRoot.querySelector("[data-audit-repair-candidate]");
  const previewButton = auditRoot.querySelector("[data-audit-repair-preview]");
  const approvalPanel = auditRoot.querySelector("[data-audit-repair-approval]");
  const confirmButton = auditRoot.querySelector("[data-audit-repair-confirm]");
  const resultPanel = auditRoot.querySelector("[data-audit-repair-result]");
  const stop = auditRoot.querySelector("[data-audit-repair-stop]"), statusBadge = auditRoot.querySelector("[data-audit-repair-status]");
  const live = document.querySelector("[data-recovery-live]");
  const error = document.querySelector("[data-recovery-error]");
  const api = `${recoveryRoot.dataset.apiPrefix}/${recoveryRoot.dataset.caseId}/audit-repair`;
  let candidate = null;
  let approval = null;

  const csrf = () => form.querySelector('input[name="csrf_token"]').value;
  const text = (selector, value) => {
    auditRoot.querySelector(selector).textContent = value;
  };
  const setLive = (message) => {
    live.textContent = message;
  };
  const setStatus = (label, tone) => {
    statusBadge.className = `recovery-state recovery-state-${tone}`;
    statusBadge.textContent = label;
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
  const clearError = () => {
    error.hidden = true;
    error.replaceChildren();
    delete error.dataset.errorKind;
  };
  const resetApproval = () => {
    approval = null;
    approvalPanel.hidden = true;
  };
  const discardCandidate = () => {
    candidate = null;
    resetApproval();
    previewButton.disabled = true;
    candidatePanel.hidden = true;
  };
  const showError = (kind, message, actionLabel, action) => {
    error.replaceChildren(document.createTextNode(`${message} `));
    error.dataset.errorKind = kind;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "button-secondary";
    button.dataset.auditRepairErrorAction = action;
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
      options.headers["X-CSRF-Token"] = csrf();
      options.body = JSON.stringify(body);
    }
    const response = await fetch(url, options);
    return { response, payload: await response.json() };
  };
  const candidateIsSafe = (payload) => {
    const digests = [
      payload.candidate_reference,
      payload.source_audit_event_id,
      payload.source_sha256,
      payload.failure_id,
      payload.failure_sha256,
      payload.repair_audit_event_id,
      payload.receipt_id,
    ];
    return payload.status === "CANDIDATE"
      && payload.case_id === recoveryRoot.dataset.caseId
      && digests.every((value) => typeof value === "string" && /^[0-9a-f]{64}$/.test(value))
      && typeof payload.source_generation === "string" && payload.source_generation.length > 0
      && typeof payload.failure_generation === "string" && payload.failure_generation.length > 0
      && ["UNAVAILABLE", "VERIFIED"].includes(payload.integrity);
  };
  const renderCandidate = (payload) => {
    candidate = { reference: payload.candidate_reference, repairId: payload.repair_audit_event_id, receiptId: payload.receipt_id };
    resetApproval();
    candidatePanel.hidden = false;
    auditRoot.querySelector("[data-audit-repair-facts]").hidden = false;
    stop.hidden = true;
    const appended = payload.integrity === "VERIFIED";
    candidatePanel.dataset.state = appended ? "EVENT_APPENDED" : "CANDIDATE";
    auditRoot.dataset.state = appended ? "EVENT_APPENDED" : "CANDIDATE";
    text("[data-audit-source-id]", payload.source_audit_event_id);
    text("[data-audit-source-generation]", payload.source_generation);
    text("[data-audit-failure-id]", payload.failure_id);
    text("[data-audit-failure-generation]", payload.failure_generation);
    text("[data-audit-repair-id]", payload.repair_audit_event_id);
    text("[data-audit-receipt-id]", payload.receipt_id);
    text("[data-audit-missing-kind]", "AUDIT_FAILURE_REMNANT");
    text("[data-audit-integrity]", `${payload.integrity} · CURRENT`);
    previewButton.disabled = false;
    setStatus(appended ? "receipt 재개 필요" : "정확한 후보", appended ? "warning" : "success");
    setLive("현재 감사 세대에 결합된 후보를 확인했습니다.");
  };
  const renderStop = (state, message, locked) => {
    discardCandidate();
    candidatePanel.hidden = false;
    candidatePanel.dataset.state = state;
    auditRoot.dataset.state = state;
    auditRoot.querySelector("[data-audit-repair-facts]").hidden = true;
    stop.textContent = message;
    stop.hidden = false;
    loadButton.disabled = locked;
    if (state === "ABSENT") form.hidden = true;
    setStatus(state, locked ? "error" : "warning");
    setLive(`${state} · 감사 조작 차단`);
  };
  const handleFailure = (result, phase) => {
    discardCandidate();
    const status = result.response.status;
    if (status === 401) {
      showError("AUTHENTICATION_REQUIRED", "IAP 세션이 필요합니다.", "세션 다시 확인", "reload-session");
    } else if (status === 403) {
      showError("REQUEST_FORBIDDEN", "세션 또는 CSRF 확인이 만료됐습니다.", "페이지에서 세션 갱신", "reload-session");
    } else if (status === 404) {
      renderStop("ABSENT", "정확한 감사 복구 후보가 없어 조작을 제공하지 않습니다.", true);
    } else if (status === 422) {
      renderStop("INTEGRITY_UNREPAIRABLE", "감사 무결성을 안전하게 복구할 수 없어 잠금 상태입니다.", true);
    } else if (status === 409) {
      showError("STALE_CONFLICT", `${phase} 후보가 현재 감사 세대와 다릅니다.`, "후보 새로 조회", "refresh-candidate");
    } else {
      renderStop("UNAVAILABLE", "감사 저장소를 사용할 수 없어 조회 전용입니다.", false);
      showError("RECOVERY_UNAVAILABLE", `${phase}을 완료하지 못했습니다.`, "다시 시도", "retry-candidate");
    }
  };
  async function loadCandidate() {
    if (form.dataset.busy === "true") return;
    form.dataset.busy = "true";
    clearError();
    discardCandidate();
    resultPanel.hidden = true;
    setBusy(loadButton, true);
    setLive("IAP 경계에서 감사 후보를 확인하고 있습니다.");
    try {
      const result = await requestJson(api, "GET", null);
      if (result.response.ok && candidateIsSafe(result.payload)) renderCandidate(result.payload);
      else handleFailure(result, "후보 조회");
    } catch (failure) {
      renderStop("UNAVAILABLE", "감사 후보 연결을 완료하지 못해 조회 전용입니다.", false);
      showError("NETWORK_UNAVAILABLE", "감사 후보 연결을 완료하지 못했습니다.", "다시 시도", "retry-candidate");
    } finally {
      form.dataset.busy = "false";
      if (!["ABSENT", "INTEGRITY_UNREPAIRABLE"].includes(auditRoot.dataset.state)) setBusy(loadButton, false);
    }
  }

  form.addEventListener("submit", (event) => {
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
      const result = await requestJson(`${api}/preview`, "POST", { candidate_reference: selected.reference });
      const exact = result.response.ok && result.payload.candidate_reference === selected.reference
        && result.payload.repair_audit_event_id === selected.repairId
        && result.payload.receipt_id === selected.receiptId
        && result.payload.operation_kind === "REPAIR_AUDIT_STATUS"
        && result.payload.telegram_call_performed === false;
      if (!exact) {
        handleFailure(result, "미리보기");
        return;
      }
      approval = { token: result.payload.confirmation_token, reference: selected.reference };
      text("[data-audit-operation]", result.payload.operation_kind);
      text("[data-audit-approval-repair]", selected.repairId);
      text("[data-audit-approval-receipt]", selected.receiptId);
      auditRoot.dataset.state = "APPROVAL_PENDING";
      recoveryRoot.dataset.state = "APPROVAL_PENDING";
      approvalPanel.hidden = false; setBusy(confirmButton, false);
      confirmButton.focus();
      setStatus("승인 대기", "warning");
    } catch (failure) {
      renderStop("UNAVAILABLE", "미리보기 연결을 완료하지 못해 조회 전용입니다.", false);
      showError("NETWORK_UNAVAILABLE", "미리보기 연결을 완료하지 못했습니다.", "후보 새로 조회", "retry-candidate");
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
      const result = await requestJson(`${api}/confirm`, "POST", {
        confirmation_token: selected.token,
        candidate_reference: selected.reference,
      });
      approval = null;
      if (result.response.status === 202 && result.payload.status === "RECEIPT_PENDING") {
        discardCandidate();
        approvalPanel.hidden = true;
        resultPanel.hidden = false;
        resultPanel.dataset.state = "RECEIPT_PENDING";
        resultPanel.textContent = `RECEIPT_PENDING · REPAIR 이벤트는 추가됐지만 receipt ${result.payload.receipt_id}가 없습니다. Telegram 0회. 새 후보부터 다시 확인하세요.`;
        auditRoot.dataset.state = "RECEIPT_PENDING";
        recoveryRoot.dataset.state = "RECEIPT_PENDING";
        setStatus("receipt 대기", "warning");
        resultPanel.focus();
      } else if (result.response.ok && ["REPAIRED", "ALREADY_REPAIRED"].includes(result.payload.status)) {
        await window.refreshAuditRepairProjection(result.payload.status, result.payload.receipt_id, resultPanel, auditRoot, recoveryRoot);
      } else {
        handleFailure(result, "최종 확인");
      }
    } catch (failure) {
      discardCandidate();
      showError("NETWORK_UNAVAILABLE", "최종 확인 결과를 확정할 수 없습니다.", "후보 새로 조회", "retry-candidate");
    } finally {
      confirmButton.dataset.busy = "false";
      if (approval) setBusy(confirmButton, false);
    }
  });
  auditRoot.dataset.auditRepairEnhanced = "true";
}
