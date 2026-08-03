const historyBody = document.getElementById("history-body");
const homeMessage = document.getElementById("home-message");

async function loadHistory() {
  try {
    const payload = await apiFetch("/api/football/analyses");
    if (!payload.analyses.length) {
      historyBody.innerHTML =
        `<tr><td colspan="6" class="muted">${t("home.history.empty")}</td></tr>`;
      return;
    }
    historyBody.innerHTML = payload.analyses.map((item) => {
      const match = item.match?.home_team
        ? `${item.match.home_team} vs ${item.match.away_team}`
        : t("home.history.waitingMatch");
      return `<tr>
        <td>${match}</td>
        <td>${statusPill(item.status)}</td>
        <td>${item.revision}</td>
        <td>${item.source}</td>
        <td>${formatDate(item.updated_at)}</td>
        <td><a href="${item.links.detail_page}">${t("home.history.open")}</a></td>
      </tr>`;
    }).join("");
  } catch (error) {
    homeMessage.textContent = error.message;
  }
}

document.getElementById("refresh-history").addEventListener("click", loadHistory);
async function openSample(button, targetHash = "") {
  homeMessage.textContent = t("home.preparingSample");
  button.disabled = true;
  const form = new FormData();
  form.append("sample_id", button.dataset.sampleId);
  try {
    const payload = await apiFetch("/api/football/analyses", { method: "POST", body: form });
    window.location.href = `${payload.links.detail_page}${targetHash}`;
  } catch (error) {
    homeMessage.textContent = error.message;
    button.disabled = false;
  }
}

document.getElementById("open-sample").addEventListener(
  "click",
  (event) => openSample(event.currentTarget),
);
document.getElementById("open-player-sample").addEventListener(
  "click",
  (event) => openSample(event.currentTarget, "#player-view"),
);
window.addEventListener("i18n:changed", loadHistory);

loadHistory();
