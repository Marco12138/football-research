const historyBody = document.getElementById("history-body");
const homeMessage = document.getElementById("home-message");

async function loadHistory() {
  try {
    const payload = await apiFetch("/api/football/analyses");
    if (!payload.analyses.length) {
      historyBody.innerHTML = '<tr><td colspan="6" class="muted">No analyses yet.</td></tr>';
      return;
    }
    historyBody.innerHTML = payload.analyses.map((item) => {
      const match = item.match?.home_team
        ? `${item.match.home_team} vs ${item.match.away_team}`
        : "Pending metadata";
      return `<tr>
        <td>${match}</td>
        <td>${statusPill(item.status)}</td>
        <td>${item.revision}</td>
        <td>${item.source}</td>
        <td>${formatDate(item.updated_at)}</td>
        <td><a href="${item.links.detail_page}">Open</a></td>
      </tr>`;
    }).join("");
  } catch (error) {
    homeMessage.textContent = error.message;
  }
}

document.getElementById("refresh-history").addEventListener("click", loadHistory);
document.getElementById("open-sample").addEventListener("click", async (event) => {
  homeMessage.textContent = "Preparing the pinned public sample…";
  event.currentTarget.disabled = true;
  const form = new FormData();
  form.append("sample_id", event.currentTarget.dataset.sampleId);
  try {
    const payload = await apiFetch("/api/football/analyses", { method: "POST", body: form });
    window.location.href = payload.links.detail_page;
  } catch (error) {
    homeMessage.textContent = error.message;
    event.currentTarget.disabled = false;
  }
});

loadHistory();
