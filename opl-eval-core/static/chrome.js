(function () {
  "use strict";
  var cfg = window.__EVAL_THEME_CFG || { cookieName: "", cookieDomain: "" };
  var STORAGE_KEY = "opl-theme";
  var meta = document.querySelector('meta[name="color-scheme"]');
  var media = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

  function writeCookie(val) {
    if (!cfg.cookieName) return;
    try {
      var domPart = cfg.cookieDomain ? "; Domain=" + cfg.cookieDomain : "";
      var secPart = (cfg.cookieDomain || location.protocol === "https:") ? "; Secure" : "";
      document.cookie = cfg.cookieName + "=" + val + domPart + "; Path=/; Max-Age=31536000; SameSite=Lax" + secPart;
    } catch (_) {}
  }

  function readCookie() {
    if (!cfg.cookieName) return null;
    try {
      var re = new RegExp("(?:^|;\s*)" + cfg.cookieName + "=(light|dark|system)(?:;|$)");
      var m = (document.cookie || "").match(re);
      return m ? m[1] : null;
    } catch (_) {
      return null;
    }
  }

  function readStored() {
    var c = readCookie();
    if (c === "light" || c === "dark") {
      try { localStorage.setItem(STORAGE_KEY, c); } catch (_) {}
      return c;
    }
    if (c === "system") {
      try { localStorage.removeItem(STORAGE_KEY); } catch (_) {}
      return null;
    }
    try {
      var s = localStorage.getItem(STORAGE_KEY);
      if (s === "light" || s === "dark") return s;
    } catch (_) {}
    return null;
  }

  function persist(choice) {
    try {
      if (choice === "light" || choice === "dark") {
        localStorage.setItem(STORAGE_KEY, choice);
        writeCookie(choice);
      } else {
        localStorage.removeItem(STORAGE_KEY);
        writeCookie("system");
      }
    } catch (_) {
      writeCookie(choice || "system");
    }
  }

  function resolveEffective(stored) {
    if (stored === "light" || stored === "dark") return stored;
    return media && media.matches ? "dark" : "light";
  }

  var toggleBtn = document.getElementById("eval-theme-toggle");

  function applyTheme(stored) {
    if (meta) {
      meta.content = (stored === "light" || stored === "dark") ? stored : "light dark";
    }
    var eff = resolveEffective(stored);
    document.documentElement.dataset.theme = eff;
    if (toggleBtn) {
      var label = eff === "dark" ? "当前深色外观，点击切换为浅色" : "当前浅色外观，点击切换为深色";
      toggleBtn.setAttribute("aria-label", label);
      toggleBtn.setAttribute("title", label);
    }
  }

  applyTheme(readStored());

  if (toggleBtn) {
    toggleBtn.addEventListener("click", function () {
      var cur = readStored();
      var rendered = resolveEffective(cur);
      var target = rendered === "dark" ? "light" : "dark";
      var sysPref = media && media.matches ? "dark" : "light";
      if (target === sysPref) {
        persist(null);
        applyTheme(null);
      } else {
        persist(target);
        applyTheme(target);
      }
    });
  }

  if (media && typeof media.addEventListener === "function") {
    media.addEventListener("change", function () {
      if (!readStored()) applyTheme(null);
    });
  }

  window.addEventListener("storage", function (ev) {
    if (ev.key === STORAGE_KEY) {
      applyTheme(readStored());
    }
  });

  // 9-dot app switcher keyboard & outside-click controller
  var switchers = document.querySelectorAll("[data-eval-switcher]");
  for (var i = 0; i < switchers.length; i++) {
    (function (container) {
      var btn = container.querySelector(".opl-switcher__btn");
      var panel = container.querySelector(".opl-switcher__panel");
      if (!btn || !panel) return;
      var links = Array.prototype.slice.call(panel.querySelectorAll("a[href]"));

      function closePanel(restoreFocus) {
        if (panel.hidden) return;
        panel.hidden = true;
        btn.setAttribute("aria-expanded", "false");
        if (restoreFocus) btn.focus();
      }

      function openPanel(focusFirst) {
        panel.hidden = false;
        btn.setAttribute("aria-expanded", "true");
        if (focusFirst && links.length) links[0].focus();
      }

      btn.addEventListener("click", function (ev) {
        ev.stopPropagation();
        if (panel.hidden) openPanel(false);
        else closePanel(false);
      });

      btn.addEventListener("keydown", function (ev) {
        if (ev.key === "ArrowDown" || ev.key === "Enter" || ev.key === " ") {
          if (panel.hidden) {
            ev.preventDefault();
            openPanel(true);
          }
        } else if (ev.key === "Escape") {
          closePanel(true);
        }
      });

      panel.addEventListener("keydown", function (ev) {
        if (ev.key === "Escape") {
          ev.preventDefault();
          closePanel(true);
          return;
        }
        var idx = links.indexOf(document.activeElement);
        if (idx === -1) return;
        var next = -1;
        if (ev.key === "ArrowRight") next = (idx + 1) % links.length;
        else if (ev.key === "ArrowLeft") next = (idx - 1 + links.length) % links.length;
        else if (ev.key === "ArrowDown") next = Math.min(links.length - 1, idx + 2);
        else if (ev.key === "ArrowUp") next = Math.max(0, idx - 2);
        if (next >= 0 && next !== idx) {
          ev.preventDefault();
          links[next].focus();
        }
      });

      document.addEventListener("pointerdown", function (ev) {
        if (!panel.hidden && ev.target instanceof Node && !container.contains(ev.target)) {
          closePanel(false);
        }
      });
    })(switchers[i]);
  }
})();
