const uploadForm = document.getElementById("upload-form");
const uploadMessage = document.getElementById("upload-message");
const quickImportMessage = document.getElementById("quick-import-message");

document.querySelectorAll(".quick-analyze-dataset").forEach((button) => {
  button.addEventListener("click", async () => {
    button.disabled = true;
    quickImportMessage.textContent =
      "正在从 StatsBomb 下载并分析，通常需要 30–90 秒，请保持页面打开…";
    try {
      const payload = await apiFetch(
        `/api/football/datasets/${button.dataset.datasetId}/analyses`,
        {method: "POST"},
      );
      if (payload.status === "failed") {
        throw new Error(payload.error || "公开比赛分析失败");
      }
      window.location.href = payload.links.detail_page;
    } catch (error) {
      quickImportMessage.textContent = error.message;
      button.disabled = false;
    }
  });
});

uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  uploadMessage.textContent = t("upload.uploading");
  const form = new FormData(uploadForm);
  for (const key of ["match_id", "start_second", "end_second", "possession_id"]) {
    if (!form.get(key)) form.delete(key);
  }
  try {
    const payload = await apiFetch("/api/football/analyses", { method: "POST", body: form });
    window.location.href = payload.links.detail_page;
  } catch (error) {
    uploadMessage.textContent = error.message;
  }
});
