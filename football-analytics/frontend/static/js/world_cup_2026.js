const worldCupMessage = document.getElementById("worldcup-message");

async function loadWorldCup() {
  try {
    const payload = await apiFetch("/api/football/world-cup-2026");
    document.getElementById("worldcup-summary").innerHTML = [
      [
        t("wc.localStatus"),
        payload.downloaded ? t("wc.statusDownloaded") : t("wc.statusNotDownloaded"),
      ],
      [t("wc.matchCount"), payload.match_count],
      [t("wc.eventData"), t("common.insufficientData")],
      [t("wc.tracking"), t("common.insufficientData")],
    ].map(([label, value]) =>
      `<div class="definition"><span>${label}</span><strong>${value}</strong></div>`,
    ).join("");
    const rows = payload.matches.slice(0, 12);
    document.getElementById("worldcup-matches").innerHTML = rows.length
      ? rows.map((match) => {
        const score = match.score?.ft ? match.score.ft.join("–") : t("wc.pending");
        return `<tr><td>${match.date || ""}</td><td>${match.round || ""}</td><td>${match.team1 || ""} vs ${match.team2 || ""}</td><td>${score}</td><td>${match.ground || ""}</td></tr>`;
      }).join("")
      : `<tr><td colspan="5" class="muted">${t("wc.emptyBeforeDownload")}</td></tr>`;
  } catch (error) {
    worldCupMessage.textContent = error.message;
  }
}

document.getElementById("download-worldcup").addEventListener("click", async (event) => {
  event.currentTarget.disabled = true;
  worldCupMessage.textContent = t("wc.downloading");
  try {
    await apiFetch("/api/football/datasets/openfootball-world-cup-2026/download", {
      method: "POST",
    });
    worldCupMessage.textContent = t("wc.downloadOk");
    await loadWorldCup();
  } catch (error) {
    worldCupMessage.textContent = error.message;
    event.currentTarget.disabled = false;
  }
});

document.getElementById("analyze-historical-proxy").addEventListener("click", async (event) => {
  event.currentTarget.disabled = true;
  worldCupMessage.textContent = t("wc.creatingProxy");
  try {
    const result = await apiFetch(
      "/api/football/datasets/statsbomb-world-cup-2022/analyses",
      { method: "POST" },
    );
    window.location.href = result.links.detail_page;
  } catch (error) {
    worldCupMessage.textContent = error.message;
    event.currentTarget.disabled = false;
  }
});

window.addEventListener("i18n:changed", loadWorldCup);

loadWorldCup();
