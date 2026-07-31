const datasetsMessage = document.getElementById("datasets-message");

document.querySelectorAll(".download-dataset").forEach((button) => {
  button.addEventListener("click", async () => {
    button.disabled = true;
    datasetsMessage.textContent = "正在下载并校验所选公开文件…";
    try {
      const result = await apiFetch(
        `/api/football/datasets/${button.dataset.datasetId}/download`,
        { method: "POST" },
      );
      datasetsMessage.textContent =
        `数据已就绪：新下载 ${result.downloaded.length} 个文件，复用 ${result.reused.length} 个有效缓存。`;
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
      "正在创建复盘。首次下载公开数据可能需要几分钟…";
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
