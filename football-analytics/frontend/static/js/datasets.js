const datasetsMessage = document.getElementById("datasets-message");

document.querySelectorAll(".download-dataset").forEach((button) => {
  button.addEventListener("click", async () => {
    button.disabled = true;
    datasetsMessage.textContent = "Downloading and validating the selected public files…";
    try {
      const result = await apiFetch(
        `/api/football/datasets/${button.dataset.datasetId}/download`,
        { method: "POST" },
      );
      datasetsMessage.textContent =
        `Ready: ${result.downloaded.length} downloaded, ${result.reused.length} valid cached file(s).`;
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
    datasetsMessage.textContent =
      "Creating analysis. A first-time public dataset download may take several minutes…";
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
