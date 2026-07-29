async function apiFetch(url, options = {}) {
  const response = await fetch(url, options);
  const contentType = response.headers.get("content-type") || "";
  const payload = contentType.includes("application/json")
    ? await response.json()
    : await response.text();
  if (!response.ok) {
    const message = payload?.error?.message || payload?.detail || payload || `HTTP ${response.status}`;
    throw new Error(message);
  }
  return payload;
}

function statusPill(status) {
  return `<span class="status-pill ${status}">${status}</span>`;
}

function formatRate(value) {
  return value === null || value === undefined ? "Unavailable" : `${(value * 100).toFixed(1)}%`;
}

function formatDate(value) {
  return value ? new Date(value).toLocaleString() : "Unavailable";
}
