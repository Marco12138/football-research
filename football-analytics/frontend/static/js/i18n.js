/* Shared bilingual UI runtime.
 *
 * The dictionary is injected by the server as window.I18N_BOOTSTRAP from
 * frontend/static/i18n/messages.json (single source of truth).
 * Language resolution: ?lang= URL parameter > localStorage > zh-CN default.
 */
(function () {
  const STORAGE_KEY = "fa-lang";
  const DEFAULT_LANG = "zh-CN";
  const SUPPORTED = ["zh-CN", "en"];
  const messages = window.I18N_BOOTSTRAP || {};

  function normalizeLang(value) {
    if (!value || typeof value !== "string") return null;
    const lower = value.toLowerCase();
    if (lower.startsWith("en")) return "en";
    if (lower.startsWith("zh")) return "zh-CN";
    return null;
  }

  function resolveLang() {
    const fromUrl = normalizeLang(
      new URLSearchParams(window.location.search).get("lang"),
    );
    if (fromUrl) return fromUrl;
    try {
      const stored = normalizeLang(window.localStorage.getItem(STORAGE_KEY));
      if (stored) return stored;
    } catch (_) {
      // localStorage may be unavailable (e.g. strict privacy modes).
    }
    return normalizeLang(document.documentElement.lang) || DEFAULT_LANG;
  }

  let lang = resolveLang();

  function currentLang() {
    return lang;
  }

  function t(key, params) {
    const entry = messages[key];
    let text = key;
    if (entry) text = entry[lang] || entry[DEFAULT_LANG] || key;
    if (params) {
      for (const [name, value] of Object.entries(params)) {
        text = text.replaceAll(`{${name}}`, String(value));
      }
    }
    return text;
  }

  function applyStatic() {
    document.documentElement.lang = lang;
    document.querySelectorAll("[data-i18n]").forEach((element) => {
      element.textContent = t(element.dataset.i18n);
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((element) => {
      element.setAttribute("placeholder", t(element.dataset.i18nPlaceholder));
    });
    document.querySelectorAll("[data-i18n-title]").forEach((element) => {
      element.setAttribute("title", t(element.dataset.i18nTitle));
    });
    document.querySelectorAll("[data-i18n-aria-label]").forEach((element) => {
      element.setAttribute("aria-label", t(element.dataset.i18nAriaLabel));
    });
    document.querySelectorAll("[data-lang]").forEach((button) => {
      const active = button.dataset.lang === lang;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", active ? "true" : "false");
    });
    const titleKey = document.body?.dataset.i18nTitleKey;
    if (titleKey) document.title = t(titleKey);
  }

  function syncUrl() {
    const url = new URL(window.location.href);
    url.searchParams.set("lang", lang);
    window.history.replaceState(null, "", url.toString());
  }

  function setLang(next) {
    const normalized = normalizeLang(next);
    if (!normalized || !SUPPORTED.includes(normalized)) return;
    lang = normalized;
    try {
      window.localStorage.setItem(STORAGE_KEY, lang);
    } catch (_) {
      // Persistence is best-effort; the URL parameter still carries the choice.
    }
    syncUrl();
    applyStatic();
    window.dispatchEvent(new CustomEvent("i18n:changed", {detail: {lang}}));
  }

  function initialize() {
    if (resolveLang() !== lang) lang = resolveLang();
    // Persist a URL-driven choice so later navigation keeps the language.
    try {
      window.localStorage.setItem(STORAGE_KEY, lang);
    } catch (_) {}
    syncUrl();
    applyStatic();
    document.querySelectorAll("[data-lang]").forEach((button) => {
      button.addEventListener("click", () => setLang(button.dataset.lang));
    });
  }

  window.t = t;
  window.currentLang = currentLang;
  window.setLang = setLang;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initialize);
  } else {
    initialize();
  }
})();
