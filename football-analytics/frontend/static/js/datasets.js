const datasetsMessage = document.getElementById("datasets-message");

document.querySelectorAll(".download-dataset").forEach((button) => {
  button.addEventListener("click", async () => {
    button.disabled = true;
    datasetsMessage.textContent = t("datasets.downloading");
    try {
      const result = await apiFetch(
        `/api/football/datasets/${button.dataset.datasetId}/download`,
        { method: "POST" },
      );
      datasetsMessage.textContent = t("datasets.ready", {
        downloaded: result.downloaded.length,
        reused: result.reused.length,
      });
      window.setTimeout(() => window.location.reload(), 700);
    } catch (error) {
      datasetsMessage.textContent = error.message;
      button.disabled = false;
    }
  });
});

document.querySelectorAll(".analyze-dataset").forEach((button) => {
  button.addEventListener("click", async () => {
    button.disabled = true;
    datasetsMessage.textContent = t("datasets.creating");
    try {
      const result = await apiFetch(
        `/api/football/datasets/${button.dataset.datasetId}/analyses`,
        { method: "POST" },
      );
      window.location.href = result.links.detail_page;
    } catch (error) {
      datasetsMessage.textContent = error.message;
      button.disabled = false;
    }
  });
});

// Dataset cards are server-rendered from the catalog; reload to re-render
// them in the new language (the URL lang parameter is already updated).
window.addEventListener("i18n:changed", () => window.location.reload());
