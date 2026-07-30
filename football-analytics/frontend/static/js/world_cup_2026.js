const worldCupMessage = document.getElementById("worldcup-message");

async function loadWorldCup() {
  try {
    const payload = await apiFetch("/api/football/world-cup-2026");
    document.getElementById("worldcup-summary").innerHTML = [
      ["Local status", payload.downloaded ? "Downloaded" : "Not downloaded"],
      ["Matches", payload.match_count],
      ["Events", "Unavailable"],
      ["Tracking", "Unavailable"],
    ].map(([label, value]) =>
      `<div class="definition"><span>${label}</span><strong>${value}</strong></div>`,
    ).join("");
    const rows = payload.matches.slice(0, 12);
    document.getElementById("worldcup-matches").innerHTML = rows.length
      ? rows.map((match) => {
        const score = match.score?.ft ? match.score.ft.join("–") : "Scheduled";
        return `<tr><td>${match.date || ""}</td><td>${match.round || ""}</td><td>${match.team1 || ""} vs ${match.team2 || ""}</td><td>${score}</td><td>${match.ground || ""}</td></tr>`;
      }).join("")
      : '<tr><td colspan="5" class="muted">Download the small CC0 metadata file to display matches.</td></tr>';
  } catch (error) {
    worldCupMessage.textContent = error.message;
  }
}

document.getElementById("download-worldcup").addEventListener("click", async (event) => {
  event.currentTarget.disabled = true;
  worldCupMessage.textContent = "Downloading CC0 schedule and results metadata…";
  try {
    await apiFetch("/api/football/datasets/openfootball-world-cup-2026/download", {
      method: "POST",
    });
    worldCupMessage.textContent = "Open metadata downloaded and validated.";
    await loadWorldCup();
  } catch (error) {
    worldCupMessage.textContent = error.message;
    event.currentTarget.disabled = false;
  }
});

document.getElementById("analyze-historical-proxy").addEventListener("click", async (event) => {
  event.currentTarget.disabled = true;
  worldCupMessage.textContent = "Creating the World Cup 2022 historical proxy analysis…";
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
