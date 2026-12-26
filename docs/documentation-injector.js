/*
 * Lightweight "Documentation" tab injector for Allure 2.46.2.
 * - Zero feedback loops (only checks when sidebar DOM is missing, never observes subtree attributes)
 * - Lazy-creates the iframe only when the user opens Documentation (zero startup overhead)
 * - Syncs dark/light theme only when the theme value actually changes
 */
(function () {
  "use strict";

  const ITEM_ID = "allure-project-docs-item";
  const LINK_ID = "allure-project-docs-link";
  const FRAME_ID = "allure-project-docs-frame";
  const HASH = "#documentation";
  const DOCS_URL = "./docs/index.html";

  let docsOpen = false;
  let lastTheme = null;
  let scheduled = false;
  let themeBound = false;

  function detectTheme() {
    const content = document.querySelector(".app__content") || document.body;
    const bg = content ? getComputedStyle(content).backgroundColor || "" : "";
    const m = bg.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
    if (!m) return "light";
    const lum = (0.299 * +m[1] + 0.587 * +m[2] + 0.114 * +m[3]) / 255;
    return lum < 0.5 ? "dark" : "light";
  }

  function syncThemeToFrame(force) {
    const frame = document.getElementById(FRAME_ID);
    if (!frame || !frame.contentWindow) return;
    const theme = detectTheme();
    if (!force && theme === lastTheme) return;
    lastTheme = theme;
    frame.style.background = theme === "dark" ? "#0b1120" : "#ffffff";
    try {
      frame.contentWindow.postMessage({ type: "allure-docs-theme", theme }, "*");
    } catch (_) {
      /* ignore */
    }
  }

  function getOrCreateFrame() {
    const host = document.querySelector(".app__content");
    if (!host) return null;

    let frame = document.getElementById(FRAME_ID);
    if (!frame) {
      const theme = detectTheme();
      lastTheme = theme;
      frame = document.createElement("iframe");
      frame.id = FRAME_ID;
      frame.src = DOCS_URL + "?theme=" + encodeURIComponent(theme);
      frame.title = "Project Documentation";
      frame.setAttribute("frameborder", "0");
      Object.assign(frame.style, {
        position: "absolute",
        inset: "0",
        width: "100%",
        height: "100%",
        border: "0",
        zIndex: "30",
        background: theme === "dark" ? "#0b1120" : "#ffffff",
        display: "none",
      });
      frame.addEventListener("load", function () {
        syncThemeToFrame(true);
      });
      host.appendChild(frame);
    }
    return frame;
  }

  function setActiveVisual(active) {
    const menu = document.querySelector("ul.side-nav__menu");
    const docsLink = document.getElementById(LINK_ID);
    if (!menu || !docsLink) return;

    if (active) {
      menu.querySelectorAll("a.side-nav__link").forEach(function (el) {
        if (el !== docsLink && el.classList.contains("side-nav__link_active")) {
          el.dataset.docsPrevActive = "1";
          el.classList.remove("side-nav__link_active");
        }
      });
      if (!docsLink.classList.contains("side-nav__link_active")) {
        docsLink.classList.add("side-nav__link_active");
        docsLink.setAttribute("aria-current", "page");
      }
    } else {
      if (docsLink.classList.contains("side-nav__link_active")) {
        docsLink.classList.remove("side-nav__link_active");
        docsLink.removeAttribute("aria-current");
      }
      menu.querySelectorAll("a.side-nav__link[data-docs-prev-active='1']").forEach(function (el) {
        el.classList.add("side-nav__link_active");
        delete el.dataset.docsPrevActive;
      });
    }
  }

  function openDocs(updateHash) {
    const frame = getOrCreateFrame();
    if (!frame) return;
    docsOpen = true;
    if (frame.style.display !== "block") {
      frame.style.display = "block";
    }
    syncThemeToFrame(false);
    setActiveVisual(true);
    if (updateHash && window.location.hash !== HASH) {
      history.pushState({ docs: true }, "", HASH);
    }
  }

  function closeDocs() {
    const frame = document.getElementById(FRAME_ID);
    if (frame && frame.style.display !== "none") {
      frame.style.display = "none";
    }
    if (docsOpen) {
      docsOpen = false;
      setActiveVisual(false);
    }
  }

  function buildDocsNavItem() {
    const li = document.createElement("li");
    li.id = ITEM_ID;
    li.className = "side-nav__item";

    const a = document.createElement("a");
    a.id = LINK_ID;
    a.className = "side-nav__link";
    a.href = HASH;
    a.title = "Project Documentation";

    const iconLane = document.createElement("span");
    iconLane.className = "side-nav__icon-lane";

    const icon = document.createElement("span");
    icon.className = "side-nav__icon";
    icon.innerHTML =
      '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" ' +
      'stroke="currentColor" stroke-width="2" stroke-linecap="round" ' +
      'stroke-linejoin="round" aria-hidden="true">' +
      '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path>' +
      '<path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path>' +
      '<line x1="9" y1="7" x2="16" y2="7"></line>' +
      '<line x1="9" y1="11" x2="14" y2="11"></line>' +
      "</svg>";

    const text = document.createElement("span");
    text.className = "side-nav__text";
    text.textContent = "Documentation";

    iconLane.appendChild(icon);
    a.appendChild(iconLane);
    a.appendChild(text);
    li.appendChild(a);

    a.addEventListener("click", function (ev) {
      ev.preventDefault();
      ev.stopPropagation();
      openDocs(true);
    });

    return li;
  }

  function bindThemeButton() {
    if (themeBound) return;
    const btn = document.querySelector(".side-nav__theme");
    if (!btn) return;
    themeBound = true;
    btn.addEventListener("click", function () {
      // Wait one frame for Allure to apply the new theme CSS
      requestAnimationFrame(function () {
        setTimeout(function () {
          syncThemeToFrame(false);
        }, 50);
      });
    });
  }

  function ensureInjected() {
    const menu = document.querySelector("ul.side-nav__menu");
    if (!menu) return false;

    if (!document.getElementById(ITEM_ID)) {
      menu.appendChild(buildDocsNavItem());
    }

    // Event delegation: single listener handles closing docs on any native Allure link click
    if (menu.dataset.docsDelegated !== "1") {
      menu.dataset.docsDelegated = "1";
      menu.addEventListener("click", function (ev) {
        const link = ev.target && ev.target.closest ? ev.target.closest("a.side-nav__link") : null;
        if (link && link.id !== LINK_ID && docsOpen) {
          closeDocs();
        }
      });
    }

    bindThemeButton();

    if (window.location.hash === HASH && !docsOpen) {
      openDocs(false);
    }
    return true;
  }

  function scheduleCheck() {
    if (scheduled) return;
    scheduled = true;
    requestAnimationFrame(function () {
      scheduled = false;
      ensureInjected();
    });
  }

  window.addEventListener("hashchange", function () {
    if (window.location.hash === HASH) {
      openDocs(false);
    } else if (docsOpen) {
      closeDocs();
    }
  });

  // Watch ONLY for structural sidebar mounts (no attribute observation -> zero loops!)
  const navObserver = new MutationObserver(function () {
    if (!document.getElementById(ITEM_ID)) {
      scheduleCheck();
    }
  });

  // Watch root theme attribute directly (no subtree!) so dark/light toggles stay synced
  const themeObserver = new MutationObserver(function () {
    if (docsOpen) {
      syncThemeToFrame(false);
    }
  });

  function start() {
    ensureInjected();
    const target = document.getElementById("content") || document.body;
    if (target) {
      navObserver.observe(target, { childList: true, subtree: true });
    }
    themeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class", "data-theme"],
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start, { once: true });
  } else {
    start();
  }
})();
