const worldCupMessage = document.getElementById("worldcup-message");

async function loadWorldCup() {
  try {
    const payload = await apiFetch("/api/football/world-cup-2026");
    document.getElementById("worldcup-summary").innerHTML = [
      ["本地状态", payload.downloaded ? "已下载" : "未下载"],
      ["比赛数", payload.match_count],
      ["事件数据", "数据不足"],
      ["连续位置", "数据不足"],
    ].map(([label, value]) =>
      `<div class="definition"><span>${label}</span><strong>${value}</strong></div>`,
    ).join("");
    const rows = payload.matches.slice(0, 12);
    document.getElementById("worldcup-matches").innerHTML = rows.length
      ? rows.map((match) => {
        const score = match.score?.ft ? match.score.ft.join("–") : "待赛";
        return `<tr><td>${match.date || ""}</td><td>${match.round || ""}</td><td>${match.team1 || ""} vs ${match.team2 || ""}</td><td>${score}</td><td>${match.ground || ""}</td></tr>`;
      }).join("")
      : '<tr><td colspan="5" class="muted">下载小型 CC0 元数据后即可显示比赛。</td></tr>';
  } catch (error) {
    worldCupMessage.textContent = error.message;
  }
}

document.getElementById("download-worldcup").addEventListener("click", async (event) => {
  event.currentTarget.disabled = true;
  worldCupMessage.textContent = "正在下载 CC0 赛程与赛果元数据…";
  try {
    await apiFetch("/api/football/datasets/openfootball-world-cup-2026/download", {
      method: "POST",
    });
    worldCupMessage.textContent = "开放元数据已下载并通过校验。";
    await loadWorldCup();
  } catch (error) {
    worldCupMessage.textContent = error.message;
    event.currentTarget.disabled = false;
  }
});

document.getElementById("analyze-historical-proxy").addEventListener("click", async (event) => {
  event.currentTarget.disabled = true;
  worldCupMessage.textContent = "正在创建 2022 世界杯历史演示复盘…";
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

loadWorldCup();
