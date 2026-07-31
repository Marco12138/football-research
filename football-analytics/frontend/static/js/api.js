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
  const label = {
    queued: "等待中",
    running: "分析中",
    completed: "已完成",
    failed: "失败",
  }[status] || status;
  return `<span class="status-pill ${status}">${label}</span>`;
}

function formatRate(value) {
  return value === null || value === undefined ? "数据不足" : `${(value * 100).toFixed(1)}%`;
}

function formatDate(value) {
  return value ? new Date(value).toLocaleString("zh-CN") : "数据不足";
}
