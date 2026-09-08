const catalogRows = [...document.querySelectorAll(".catalog-row")];
const catalogPreview = document.getElementById("catalog-preview");
const catalogSearch = document.getElementById("catalog-search");
const catalogType = document.getElementById("catalog-type");
const catalogHistory = new Map();
const catalogJobs = new Map();
let catalogSource = "all";
let catalogSelected = null;
let catalogRequest = 0;

function detailUrl(result) {
  return result.links.detail_page + "?lang=" + encodeURIComponent(window.currentLang?.() || "zh-CN");
}

function filterCatalog() {
  const query = catalogSearch.value.trim().toLowerCase();
  const visible = catalogRows.filter((row) => {
    row.hidden = !((catalogSource === "all" || row.dataset.source === catalogSource)
      && (catalogType.value === "all" || row.dataset.type === catalogType.value)
      && (row.textContent + " " + row.dataset.datasetId).toLowerCase().includes(query));
    return !row.hidden;
  });
  document.getElementById("catalog-count").textContent = t("catalog.count", {count: visible.length});
  document.getElementById("catalog-empty").hidden = visible.length > 0;
  if (!visible.some((row) => row.dataset.datasetId === catalogSelected)) {
    if (visible.length) selectCatalog(visible[0]);
    else {
      catalogRequest += 1;
      catalogSelected = null;
      catalogRows.forEach((row) => row.setAttribute("aria-pressed", "false"));
      catalogPreview.textContent = t("catalog.empty");
    }
  }
}

function updateCatalogAction() {
  const button = catalogPreview.querySelector(".catalog-import");
  if (!button) return;
  const existing = catalogHistory.get(catalogSelected);
  const link = catalogPreview.querySelector(".catalog-open");
  const job = catalogJobs.get(catalogSelected);
  link.hidden = !existing;
  if (existing) {
    link.href = detailUrl(existing);
    link.textContent = t("catalog.open");
  }
  if (job) {
    button.disabled = job.pending;
    button.textContent = t(job.pending ? "catalog.importing" : "catalog.retry");
    catalogPreview.querySelector(".catalog-progress").textContent = job.message;
  }
}

async function selectCatalog(row) {
  catalogSelected = row.dataset.datasetId;
  const request = ++catalogRequest;
  catalogRows.forEach((item) => item.setAttribute("aria-pressed", String(item === row)));
  catalogPreview.replaceChildren(document.getElementById("preview-" + catalogSelected).content.cloneNode(true));
  catalogPreview.querySelector(".catalog-import").addEventListener("click", importCatalog);
  updateCatalogAction();
  const url = new URL(window.location.href);
  url.searchParams.set("dataset", catalogSelected);
  history.replaceState(null, "", url);
  try {
    const manifest = await apiFetch("/api/football/datasets/" + catalogSelected + "/files");
    if (request !== catalogRequest) return;
    const list = catalogPreview.querySelector(".catalog-file-list");
    for (const file of manifest.files) {
      const item = document.createElement("li");
      const link = document.createElement("a");
      link.href = file.github_url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = file.filename;
      item.append(link);
      list.append(item);
    }
    catalogPreview.querySelector(".catalog-version").textContent = t("catalog.version", {version: manifest.source_version.slice(0, 12)});
  } catch (error) {
    if (request === catalogRequest) catalogPreview.querySelector(".catalog-file-list").textContent = error.message;
  }
}

async function importCatalog(event) {
  const id = event.currentTarget.dataset.datasetId;
  if (catalogJobs.get(id)?.pending) return;
  catalogJobs.set(id, {pending: true, message: t("catalog.importingMessage")});
  updateCatalogAction();
  try {
    const result = await apiFetch("/api/football/datasets/" + id + "/analyses", {method: "POST"});
    if (result.status === "failed") throw new Error(result.error || t("catalog.failed"));
    // The existing analysis page polls queued local jobs by their durable ID.
    window.location.assign(detailUrl(result));
  } catch (error) {
    catalogJobs.set(id, {pending: false, message: t("catalog.failed") + " " + error.message});
    if (catalogSelected === id) updateCatalogAction();
  }
}

document.querySelectorAll(".catalog-sources button").forEach((button) => {
  button.addEventListener("click", () => {
    catalogSource = button.dataset.source;
    document.querySelectorAll(".catalog-sources button").forEach((item) => item.setAttribute("aria-pressed", String(item === button)));
    filterCatalog();
  });
});
catalogRows.forEach((row) => row.addEventListener("click", () => {
  selectCatalog(row);
  if (window.matchMedia("(max-width: 850px)").matches) catalogPreview.scrollIntoView({behavior: "smooth", block: "start"});
}));
catalogSearch.addEventListener("input", filterCatalog);
catalogType.addEventListener("change", filterCatalog);

document.getElementById("github-match-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = event.currentTarget.querySelector("button");
  const message = document.getElementById("github-match-message");
  button.disabled = true;
  message.dataset.state = "pending";
  message.textContent = t("catalog.resolving");
  try {
    const manifest = await apiFetch("/api/football/datasets/resolve-github?url=" + encodeURIComponent(document.getElementById("github-match-url").value.trim()));
    catalogSource = manifest.provider_id;
    document.querySelectorAll(".catalog-sources button").forEach((item) => item.setAttribute("aria-pressed", String(item.dataset.source === catalogSource)));
    catalogSearch.value = "";
    catalogType.value = "all";
    filterCatalog();
    const row = catalogRows.find((item) => item.dataset.datasetId === manifest.dataset_id);
    if (!row) throw new Error(t("catalog.empty"));
    await selectCatalog(row);
    message.textContent = t("catalog.resolved", {title: manifest.title});
    message.dataset.state = "success";
    catalogPreview.focus({preventScroll: true});
    catalogPreview.scrollIntoView({behavior: "smooth", block: "start"});
  } catch (error) {
    message.dataset.state = "error";
    message.textContent = t("catalog.resolveFailed") + " " + error.message;
  } finally {
    button.disabled = false;
  }
});

async function loadCatalogHistory() {
  try {
    const {analyses} = await apiFetch("/api/football/analyses");
    for (const record of analyses || []) {
      const id = record.source?.replace(/^catalog:/, "");
      if (record.status === "completed" && !catalogHistory.has(id)) catalogHistory.set(id, record);
    }
    for (const row of catalogRows) {
      if (catalogHistory.has(row.dataset.datasetId)) row.querySelector(".catalog-row-status").textContent = t("catalog.completed");
    }
    updateCatalogAction();
  } catch (error) {
    document.getElementById("catalog-history-message").textContent = t("catalog.historyFailed") + " " + error.message;
  }
}

const initialId = new URL(window.location.href).searchParams.get("dataset");
const initialRow = catalogRows.find((row) => row.dataset.datasetId === initialId);
if (initialRow) selectCatalog(initialRow);
filterCatalog();
loadCatalogHistory();
window.addEventListener("i18n:changed", () => window.location.reload());
