/*
 * Lightweight "Run Summary" + "Previous Runs" + "Documentation" tab injector for Allure 2.46.2.
 * - Zero feedback loops (only checks when sidebar DOM is missing, never observes subtree attributes)
 * - Lazy-creates iframes only when a panel is opened (zero startup overhead)
 * - Syncs dark/light theme only when the theme value actually changes
 * - Works from the live report (/allure/) and from archived reports (/allure/archive/<run>/)
 */
(function () {
  "use strict";

  const DOCS_HASH = "#documentation";
  const RUNS_HASH = "#previous-runs";
  const SUMMARY_HASH = "#run-summary";

  const PANELS = {
    summary: {
      itemId: "allure-run-summary-item",
      linkId: "allure-run-summary-link",
      frameId: "allure-run-summary-frame",
      hash: SUMMARY_HASH,
      title: "Run Summary (date/time, runtime, pass %, build details, software versions)",
      label: "Run Summary",
      path: "docs/run-summary.html",
      icon:
        '<line x1="18" y1="20" x2="18" y2="10"></line>' +
        '<line x1="12" y1="20" x2="12" y2="4"></line>' +
        '<line x1="6" y1="20" x2="6" y2="14"></line>',
    },
    runs: {
      itemId: "allure-previous-runs-item",
      linkId: "allure-previous-runs-link",
      frameId: "allure-previous-runs-frame",
      hash: RUNS_HASH,
      title: "Previous Runs (Last 7 Days)",
      label: "Previous Runs",
      path: "docs/previous-runs.html",
      icon:
        '<circle cx="12" cy="12" r="9"></circle>' +
        '<polyline points="12 7 12 12 15.5 14"></polyline>',
    },
    docs: {
      itemId: "allure-project-docs-item",
      linkId: "allure-project-docs-link",
      frameId: "allure-project-docs-frame",
      hash: DOCS_HASH,
      title: "Project Documentation",
      label: "Documentation",
      path: "docs/index.html",
      icon:
        '<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path>' +
        '<path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path>' +
        '<line x1="9" y1="7" x2="16" y2="7"></line>' +
        '<line x1="9" y1="11" x2="14" y2="11"></line>',
    },
  };

  let activePanel = null;
  let lastTheme = null;
  let scheduled = false;
  let themeBound = false;

  function getReportRoot() {
    const scripts = document.querySelectorAll("script[src]");
    for (let i = 0; i < scripts.length; i += 1) {
      const src = scripts[i].getAttribute("src") || "";
      if (/(?:^|\/)docs\/documentation-injector\.js(?:\?|$)/.test(src)) {
        try {
          const abs = new URL(src, window.location.href).href;
          return abs.replace(/docs\/documentation-injector\.js(?:\?.*)?$/, "");
        } catch (_) {
          /* ignore */
        }
      }
    }
    try {
      return new URL("./", window.location.href).href;
    } catch (_) {
      return "./";
    }
  }

  function detectTheme() {
    const content = document.querySelector(".app__content") || document.body;
    const bg = content ? getComputedStyle(content).backgroundColor || "" : "";
    const m = bg.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
    if (!m) return "light";
    const lum = (0.299 * +m[1] + 0.587 * +m[2] + 0.114 * +m[3]) / 255;
    return lum < 0.5 ? "dark" : "light";
  }

  function buildPanelUrl(name, theme) {
    const panel = PANELS[name];
    const root = getReportRoot();
    let url = root + panel.path;
    const query = ["theme=" + encodeURIComponent(theme)];
    if (name === "runs" || name === "summary") {
      // Archived reports live at <root>/archive/<run>/, but the manifest is shared at <root>/archive/runs.json.
      let base = root;
      const match = root.match(/^(.*\/)archive\/\d+\/$/);
      if (match) base = match[1];
      const viewingMatch = window.location.pathname.match(/\/archive\/(\d+)\//);
      query.push("base=" + encodeURIComponent(base));
      if (viewingMatch) query.push("viewing=" + encodeURIComponent(viewingMatch[1]));
    }
    return url + "?" + query.join("&");
  }

  function syncThemeToFrames(force) {
    const theme = detectTheme();
    if (!force && theme === lastTheme) return;
    lastTheme = theme;
    Object.keys(PANELS).forEach(function (name) {
      const frame = document.getElementById(PANELS[name].frameId);
      if (!frame) return;
      frame.style.background = theme === "dark" ? "#0b1120" : "#ffffff";
      if (!frame.src) return;
      try {
        frame.contentWindow.postMessage({ type: "allure-docs-theme", theme }, "*");
      } catch (_) {
        /* ignore */
      }
    });
  }

  function getOrCreateFrame(name) {
    const panel = PANELS[name];
    const host = document.querySelector(".app__content");
    if (!host) return null;

    let frame = document.getElementById(panel.frameId);
    if (!frame) {
      const theme = detectTheme();
      lastTheme = theme;
      frame = document.createElement("iframe");
      frame.id = panel.frameId;
      frame.src = buildPanelUrl(name, theme);
      frame.title = panel.title;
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
        syncThemeToFrames(true);
      });
      host.appendChild(frame);
    }
    return frame;
  }

  function setActiveVisual(activeName) {
    const menu = document.querySelector("ul.side-nav__menu");
    if (!menu) return;

    const ourLinks = Object.keys(PANELS)
      .map(function (name) {
        return document.getElementById(PANELS[name].linkId);
      })
      .filter(Boolean);

    if (activeName) {
      menu.querySelectorAll("a.side-nav__link").forEach(function (el) {
        if (ourLinks.indexOf(el) === -1 && el.classList.contains("side-nav__link_active")) {
          el.dataset.docsPrevActive = "1";
          el.classList.remove("side-nav__link_active");
        }
      });
      const target = document.getElementById(PANELS[activeName].linkId);
      if (target) {
        if (!target.classList.contains("side-nav__link_active")) {
          target.classList.add("side-nav__link_active");
          target.setAttribute("aria-current", "page");
        }
      }
    } else {
      ourLinks.forEach(function (link) {
        if (link.classList.contains("side-nav__link_active")) {
          link.classList.remove("side-nav__link_active");
          link.removeAttribute("aria-current");
        }
      });
      menu.querySelectorAll("a.side-nav__link[data-docs-prev-active='1']").forEach(function (el) {
        el.classList.add("side-nav__link_active");
        delete el.dataset.docsPrevActive;
      });
    }
  }

  function openPanel(name, updateHash) {
    const panel = PANELS[name];
    const frame = getOrCreateFrame(name);
    if (!frame) return;

    Object.keys(PANELS).forEach(function (other) {
      if (other === name) return;
      const otherFrame = document.getElementById(PANELS[other].frameId);
      if (otherFrame && otherFrame.style.display !== "none") {
        otherFrame.style.display = "none";
      }
    });

    activePanel = name;
    if (frame.style.display !== "block") {
      frame.style.display = "block";
    }
    syncThemeToFrames(true);
    setActiveVisual(name);
    if (updateHash && window.location.hash !== panel.hash) {
      history.pushState({ injectorPanel: name }, "", panel.hash);
    }
  }

  function closeActive() {
    if (!activePanel) return;
    const frame = document.getElementById(PANELS[activePanel].frameId);
    if (frame && frame.style.display !== "none") {
      frame.style.display = "none";
    }
    activePanel = null;
    setActiveVisual(null);
  }

  function buildNavItem(name) {
    const panel = PANELS[name];
    const li = document.createElement("li");
    li.id = panel.itemId;
    li.className = "side-nav__item";

    const a = document.createElement("a");
    a.id = panel.linkId;
    a.className = "side-nav__link";
    a.href = panel.hash;
    a.title = panel.title;

    const iconLane = document.createElement("span");
    iconLane.className = "side-nav__icon-lane";

    const icon = document.createElement("span");
    icon.className = "side-nav__icon";
    icon.innerHTML =
      '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" ' +
      'stroke="currentColor" stroke-width="2" stroke-linecap="round" ' +
      'stroke-linejoin="round" aria-hidden="true">' +
      panel.icon +
      "</svg>";

    const text = document.createElement("span");
    text.className = "side-nav__text";
    text.textContent = panel.label;

    iconLane.appendChild(icon);
    a.appendChild(iconLane);
    a.appendChild(text);
    li.appendChild(a);

    a.addEventListener("click", function (ev) {
      ev.preventDefault();
      ev.stopPropagation();
      openPanel(name, true);
    });

    return li;
  }

  function panelForHash(hash) {
    return Object.keys(PANELS).find(function (name) {
      return PANELS[name].hash === hash;
    });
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
          syncThemeToFrames(false);
        }, 50);
      });
    });
  }

  function ensureInjected() {
    const menu = document.querySelector("ul.side-nav__menu");
    if (!menu) return false;

    Object.keys(PANELS).forEach(function (name) {
      if (!document.getElementById(PANELS[name].itemId)) {
        menu.appendChild(buildNavItem(name));
      }
    });

    // Event delegation: single listener handles closing panels on any native Allure link click
    if (menu.dataset.docsDelegated !== "1") {
      menu.dataset.docsDelegated = "1";
      menu.addEventListener("click", function (ev) {
        const link = ev.target && ev.target.closest ? ev.target.closest("a.side-nav__link") : null;
        if (!link) return;
        const isOurs = Object.keys(PANELS).some(function (name) {
          return link.id === PANELS[name].linkId;
        });
        if (!isOurs && activePanel) {
          closeActive();
        }
      });
    }

    bindThemeButton();

    const fromHash = panelForHash(window.location.hash);
    if (fromHash && activePanel !== fromHash) {
      openPanel(fromHash, false);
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
    const fromHash = panelForHash(window.location.hash);
    if (fromHash) {
      openPanel(fromHash, false);
    } else if (activePanel) {
      closeActive();
    }
  });

  // Watch ONLY for structural sidebar mounts (no attribute observation -> zero loops!)
  const navObserver = new MutationObserver(function () {
    if (
      !document.getElementById(PANELS.docs.itemId) ||
      !document.getElementById(PANELS.runs.itemId) ||
      !document.getElementById(PANELS.summary.itemId)
    ) {
      scheduleCheck();
    }
  });

  // Watch root theme attribute directly (no subtree!) so dark/light toggles stay synced
  const themeObserver = new MutationObserver(function () {
    if (activePanel) {
      syncThemeToFrames(false);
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
