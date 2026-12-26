/*
 * Injects a native-styled "Documentation" tab into the Allure 2.46.2 sidebar.
 * Opens ./docs/index.html inside .app__content while keeping Allure's sidebar
 * and navigation fully interactive. Supports direct linking via #documentation.
 */
(function () {
  "use strict";

  const ITEM_ID = "allure-project-docs-item";
  const LINK_ID = "allure-project-docs-link";
  const FRAME_ID = "allure-project-docs-frame";
  const HASH = "#documentation";
  const DOCS_URL = "./docs/index.html";

  let docsOpen = false;

  function detectTheme() {
    const content = document.querySelector(".app__content") || document.body;
    const bg = getComputedStyle(content).backgroundColor || "";
    const m = bg.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
    if (!m) return "light";
    const r = parseInt(m[1], 10);
    const g = parseInt(m[2], 10);
    const b = parseInt(m[3], 10);
    const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
    return luminance < 0.5 ? "dark" : "light";
  }

  function syncThemeToFrame(frame) {
    if (!frame || !frame.contentWindow) return;
    const theme = detectTheme();
    try {
      frame.contentWindow.postMessage({ type: "allure-docs-theme", theme }, "*");
    } catch (_) {
      /* ignore cross-origin issues if opened from file:// */
    }
  }

  function ensureFrame() {
    const host = document.querySelector(".app__content");
    if (!host) return null;

    let frame = document.getElementById(FRAME_ID);
    if (!frame) {
      frame = document.createElement("iframe");
      frame.id = FRAME_ID;
      frame.src = DOCS_URL + "?theme=" + encodeURIComponent(detectTheme());
      frame.title = "Project Documentation";
      frame.setAttribute("frameborder", "0");
      Object.assign(frame.style, {
        position: "absolute",
        inset: "0",
        width: "100%",
        height: "100%",
        border: "0",
        zIndex: "30",
        background: detectTheme() === "dark" ? "#0b1120" : "#ffffff",
        display: "none",
      });
      frame.addEventListener("load", function () {
        syncThemeToFrame(frame);
      });
      host.appendChild(frame);
    }
    return frame;
  }

  function setActiveVisual(active) {
    const menu = document.querySelector("ul.side-nav__menu");
    if (!menu) return;
    const docsLink = document.getElementById(LINK_ID);
    if (!docsLink) return;

    if (active) {
      menu.querySelectorAll("a.side-nav__link").forEach(function (el) {
        if (el !== docsLink && el.classList.contains("side-nav__link_active")) {
          el.dataset.docsPrevActive = "1";
          el.classList.remove("side-nav__link_active");
        }
      });
      docsLink.classList.add("side-nav__link_active");
      docsLink.setAttribute("aria-current", "page");
    } else {
      docsLink.classList.remove("side-nav__link_active");
      docsLink.removeAttribute("aria-current");
      menu.querySelectorAll("a.side-nav__link[data-docs-prev-active='1']").forEach(function (el) {
        el.classList.add("side-nav__link_active");
        delete el.dataset.docsPrevActive;
      });
    }
  }

  function openDocs(updateHash) {
    const frame = ensureFrame();
    if (!frame) return;
    docsOpen = true;
    frame.style.display = "block";
    frame.style.background = detectTheme() === "dark" ? "#0b1120" : "#ffffff";
    syncThemeToFrame(frame);
    setActiveVisual(true);
    if (updateHash && window.location.hash !== HASH) {
      history.pushState({ docs: true }, "", HASH);
    }
  }

  function closeDocs() {
    const frame = document.getElementById(FRAME_ID);
    if (frame) {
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

  function injectNav() {
    const menu = document.querySelector("ul.side-nav__menu");
    if (!menu) return false;

    if (!document.getElementById(ITEM_ID)) {
      menu.appendChild(buildDocsNavItem());
    }

    // Close docs when user clicks any native Allure sidebar item
    menu.querySelectorAll("a.side-nav__link").forEach(function (el) {
      if (el.id === LINK_ID || el.dataset.docsCloseBound === "1") return;
      el.dataset.docsCloseBound = "1";
      el.addEventListener("click", function () {
        closeDocs();
      });
    });

    if (window.location.hash === HASH) {
      openDocs(false);
    } else if (docsOpen) {
      setActiveVisual(true);
    }
    return true;
  }

  window.addEventListener("hashchange", function () {
    if (window.location.hash === HASH) {
      openDocs(false);
    } else if (docsOpen) {
      closeDocs();
    }
  });

  // Watch for Allure SPA re-renders and theme changes
  const observer = new MutationObserver(function () {
    injectNav();
    const frame = document.getElementById(FRAME_ID);
    if (frame && docsOpen) {
      syncThemeToFrame(frame);
    }
  });

  function start() {
    injectNav();
    observer.observe(document.documentElement, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["class", "data-theme"],
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
