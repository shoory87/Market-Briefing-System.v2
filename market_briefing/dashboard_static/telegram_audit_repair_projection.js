"use strict";

Object.defineProperty(window, "refreshAuditRepairProjection", {
  writable: false,
  value: async (status, receiptId, resultPanel, auditRoot, recoveryRoot) => {
    const response = await fetch(window.location.href, {
      method: "GET",
      credentials: "same-origin",
      headers: { Accept: "text/html" },
    });
    if (!response.ok) throw new Error("projection_refresh_failed");
    const documentCopy = new DOMParser().parseFromString(await response.text(), "text/html");
    const refreshedRoot = documentCopy.querySelector("[data-recovery-root]");
    const integrity = documentCopy.querySelector(".recovery-facts dl div:first-child dd");
    if (!refreshedRoot || refreshedRoot.dataset.state === "INTEGRITY_UNAVAILABLE" || integrity?.textContent !== "검증됨") {
      throw new Error("projection_not_verified");
    }
    const currentIntegrity = document.querySelector(".recovery-facts dl div:first-child dd");
    if (currentIntegrity) currentIntegrity.textContent = "검증됨";
    const refreshedBadge = refreshedRoot.querySelector(".recovery-state");
    const currentBadge = recoveryRoot.querySelector(".recovery-state");
    currentBadge.className = refreshedBadge.className;
    currentBadge.innerHTML = refreshedBadge.innerHTML;
    recoveryRoot.dataset.state = refreshedRoot.dataset.state;
    auditRoot.dataset.state = status;
    auditRoot.querySelector('[data-audit-repair-action="load-candidate"]').hidden = true;
    const statusBadge = auditRoot.querySelector("[data-audit-repair-status]");
    statusBadge.className = "recovery-state recovery-state-success";
    statusBadge.textContent = "복구 완료";
    auditRoot.querySelector("[data-audit-repair-candidate]").hidden = true;
    auditRoot.querySelector("[data-audit-repair-approval]").hidden = true;
    resultPanel.hidden = false;
    resultPanel.dataset.state = status;
    resultPanel.textContent = `${status} · receipt ${receiptId} · 감사 무결성 VERIFIED · Telegram 0회`;
    resultPanel.focus();
  },
});
