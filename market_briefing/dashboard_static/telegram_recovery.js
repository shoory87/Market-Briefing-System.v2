"use strict";

document.documentElement.classList.add("js");

const root = document.querySelector("[data-recovery-root]");

if (root) {
  const apiPrefix = root.dataset.apiPrefix;
  const caseId = root.dataset.caseId;
  const live = document.querySelector("[data-recovery-live]");
  const error = document.querySelector("[data-recovery-error]");
  const previewForm = document.querySelector('[data-recovery-action="preview"]');
  const confirmButton = document.querySelector("[data-confirm-recovery]");
  let confirmationToken = null;

  const csrfToken = () => {
    const input = document.querySelector('input[name="csrf_token"]');
    return input ? input.value : "";
  };

  const setLive = (message) => {
    if (live) live.textContent = message;
  };

  const showError = (message, field) => {
    if (!error) return;
    error.replaceChildren(document.createTextNode(message + " "));
    const refresh = document.createElement("a");
    refresh.href = window.location.href;
    refresh.textContent = "서버 상태 새로 고침";
    error.append(refresh);
    error.hidden = false;
    if (field) field.focus();
    else error.focus();
  };

  const clearError = () => {
    if (error) {
      error.hidden = true;
      error.replaceChildren();
    }
  };

  const setBusy = (button, busy) => {
    if (!button) return;
    if (busy) {
      button.dataset.idleLabel = button.textContent;
      button.textContent = button.dataset.busyLabel;
      button.disabled = true;
      button.setAttribute("aria-busy", "true");
    } else {
      button.textContent = button.dataset.idleLabel || button.textContent;
      button.disabled = false;
      button.removeAttribute("aria-busy");
    }
  };

  const requestJson = async (path, body) => {
    const response = await fetch(path, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "X-CSRF-Token": csrfToken(),
      },
      body: JSON.stringify(body),
    });
    const payload = await response.json();
    if (!response.ok) {
      const failure = new Error(payload.error || "request_failed");
      failure.code = response.status;
      throw failure;
    }
    return payload;
  };

  if (previewForm) {
    previewForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (previewForm.dataset.busy === "true") return;
      previewForm.dataset.busy = "true";
      clearError();
      const button = previewForm.querySelector("button");
      setBusy(button, true);
      setLive("서버에서 승인 가능한 범위를 확인하고 있습니다.");
      try {
        const preview = await requestJson(`${apiPrefix}/${caseId}/request`, {});
        confirmationToken = preview.confirmation_token;
        const panel = document.querySelector("[data-approval-panel]");
        document.querySelector("[data-suffix-parts]").textContent = preview.suffix_part_indexes.join(", ");
        document.querySelector("[data-authorized-part]").textContent = String(preview.authorized_part_index);
        root.dataset.state = "APPROVAL_PENDING";
        panel.hidden = false;
        confirmButton.focus();
        setLive("승인 범위가 준비됐습니다. 위험 경고를 확인하세요.");
      } catch (failure) {
        showError("범위를 준비하지 못했습니다. 상태가 바뀌었거나 저장소를 사용할 수 없습니다.");
        setLive("승인 범위 확인 실패");
      } finally {
        previewForm.dataset.busy = "false";
        setBusy(button, false);
      }
    });
  }

  if (confirmButton) {
    confirmButton.addEventListener("click", async () => {
      if (!confirmationToken || confirmButton.dataset.busy === "true") return;
      confirmButton.dataset.busy = "true";
      clearError();
      setBusy(confirmButton, true);
      setLive("서버가 단일 승인과 Telegram 호출 결과를 확인하고 있습니다.");
      try {
        await requestJson(`${apiPrefix}/${caseId}/confirm`, {
          confirmation_token: confirmationToken,
        });
        confirmationToken = null;
        window.location.reload();
      } catch (failure) {
        confirmationToken = null;
        showError("확인이 만료되었거나 충돌했습니다. 최신 서버 상태를 다시 읽으세요.");
        setLive("확인 실패 · 새로 고침 필요");
        setBusy(confirmButton, false);
        confirmButton.dataset.busy = "false";
      }
    });
  }
}
