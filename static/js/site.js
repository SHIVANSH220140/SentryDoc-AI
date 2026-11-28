// Shared by every page: theme (light/dark), language (English/Hindi) and the responsive navigation bar.
// Loaded in <head> so the saved theme is applied before first paint. Preferences live in localStorage only.
(function () {
  "use strict";
  var root = document.documentElement, DICT = window.SD_I18N || { en: {} };
  var LANGS = ["en", "hi"], listeners = [];

  function read(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function write(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* storage blocked: choice lasts for this page view */ } }

  // ----- theme -----
  var theme = read("sd_theme");
  if (theme !== "light" && theme !== "dark") {
    theme = window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  root.setAttribute("data-theme", theme);

  // ----- language -----
  var lang = read("sd_lang");
  if (LANGS.indexOf(lang) < 0) lang = (navigator.language || "").toLowerCase().indexOf("hi") === 0 ? "hi" : "en";
  root.setAttribute("lang", lang);

  function t(key, vars) {
    var s = (DICT[lang] && DICT[lang][key]) || (DICT.en && DICT.en[key]) || key;
    if (vars) Object.keys(vars).forEach(function (k) { s = s.split("{" + k + "}").join(String(vars[k])); });
    return s;
  }
  function locale() { return lang === "hi" ? "hi-IN" : undefined; }
  function fmtDate(ts, withTime) {
    var d = new Date(ts * 1000);
    return withTime ? d.toLocaleString(locale()) : d.toLocaleDateString(locale(), { year: "numeric", month: "short", day: "numeric" });
  }
  function fmtTime(ts) { return new Date(ts * 1000).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" }); }
  function serverMsg(msg) { return lang === "hi" && window.SD_SERVER_MSG_HI && window.SD_SERVER_MSG_HI[msg] || msg; }

  function applyStatic() {
    var n, i, list;
    list = document.querySelectorAll("[data-i18n]");
    for (i = 0; i < list.length; i++) { n = list[i]; n.textContent = t(n.getAttribute("data-i18n")); }
    list = document.querySelectorAll("[data-i18n-html]");
    for (i = 0; i < list.length; i++) { n = list[i]; n.innerHTML = t(n.getAttribute("data-i18n-html")); } // our own trusted strings
    list = document.querySelectorAll("[data-i18n-attr]");
    for (i = 0; i < list.length; i++) {
      n = list[i];
      n.getAttribute("data-i18n-attr").split(";").forEach(function (pair) {
        var p = pair.split(":"); if (p.length === 2) n.setAttribute(p[0].trim(), t(p[1].trim()));
      });
    }
    root.setAttribute("lang", lang);
    var btns = document.querySelectorAll("[data-lang]");
    for (i = 0; i < btns.length; i++) btns[i].setAttribute("aria-pressed", String(btns[i].getAttribute("data-lang") === lang));
    var note = document.getElementById("legal-note"); if (note) note.hidden = lang === "en";
    paintThemeButton();
  }

  function setLang(next, fromUser) {
    if (LANGS.indexOf(next) < 0 || next === lang) return;
    lang = next; write("sd_lang", lang); applyStatic();
    listeners.forEach(function (cb) { try { cb(lang, !!fromUser); } catch (e) { /* a view failing to redraw must not break the others */ } });
  }

  function paintThemeButton() {
    var b = document.getElementById("theme-toggle"); if (!b) return;
    var dark = theme === "dark";
    b.setAttribute("aria-label", t(dark ? "theme.toLight" : "theme.toDark"));
    b.setAttribute("title", t(dark ? "theme.toLight" : "theme.toDark"));
    var ic = b.querySelector(".ticon") || b.querySelector("span"); if (ic) ic.textContent = dark ? "☀" : "☾";
    var lb = b.querySelector(".tlabel"); if (lb) lb.textContent = t(dark ? "theme.toLight" : "theme.toDark");
  }
  function setTheme(next) { theme = next === "dark" ? "dark" : "light"; root.setAttribute("data-theme", theme); write("sd_theme", theme); paintThemeButton(); }

  window.SD = {
    t: t, fmtDate: fmtDate, fmtTime: fmtTime, serverMsg: serverMsg, applyStatic: applyStatic,
    getLang: function () { return lang; }, setLang: setLang, getTheme: function () { return theme; }, setTheme: setTheme,
    onLang: function (cb) { listeners.push(cb); }
  };

  document.addEventListener("DOMContentLoaded", function () {
    applyStatic();
    var tt = document.getElementById("theme-toggle");
    if (tt) tt.addEventListener("click", function () { setTheme(theme === "dark" ? "light" : "dark"); });
    Array.prototype.forEach.call(document.querySelectorAll("[data-lang]"), function (b) {
      b.addEventListener("click", function () { setLang(b.getAttribute("data-lang"), true); });
    });
    // ----- sliding navigation drawer -----
    var tog = document.getElementById("nav-toggle"), nav = document.getElementById("site-nav"),
        scrim = document.getElementById("nav-scrim"), closeBtn = document.getElementById("nav-close");
    if (tog && nav && scrim) {
      var behind = Array.prototype.slice.call(document.querySelectorAll("header.site, main, footer.site, #cookie-notice"));
      var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches, timer = null;
      var isOpen = function () { return nav.classList.contains("open"); };
      var openNav = function () {
        if (isOpen()) return;
        clearTimeout(timer); nav.hidden = false; scrim.hidden = false;
        void nav.offsetWidth; // let the browser register the closed state so the slide animates
        nav.classList.add("open"); scrim.classList.add("show"); document.body.classList.add("nav-open");
        tog.setAttribute("aria-expanded", "true");
        behind.forEach(function (n) { n.inert = true; });
        (closeBtn || nav).focus();
      };
      var closeNav = function (returnFocus) {
        if (!isOpen()) return;
        nav.classList.remove("open"); scrim.classList.remove("show"); document.body.classList.remove("nav-open");
        tog.setAttribute("aria-expanded", "false");
        behind.forEach(function (n) { n.inert = false; });
        timer = setTimeout(function () { nav.hidden = true; scrim.hidden = true; }, reduce ? 0 : 320);
        if (returnFocus !== false) tog.focus();
      };
      window.SD.closeNav = closeNav;
      tog.addEventListener("click", function () { isOpen() ? closeNav() : openNav(); });
      if (closeBtn) closeBtn.addEventListener("click", function () { closeNav(); });
      scrim.addEventListener("click", function () { closeNav(); });
      document.addEventListener("keydown", function (e) { if (e.key === "Escape" && isOpen()) { e.preventDefault(); closeNav(); } });
      nav.addEventListener("click", function (e) { // choosing a destination or signing out closes the drawer
        if (e.target.closest("a[href], .navlink, .signout")) closeNav(false);
      });
      // touch: swipe left on the drawer closes it; swipe right from the left edge opens it
      var sx = null, sy = 0;
      document.addEventListener("touchstart", function (e) { var p = e.touches[0]; sx = p.clientX; sy = p.clientY; }, { passive: true });
      document.addEventListener("touchend", function (e) {
        if (sx === null) return; var p = e.changedTouches[0], dx = p.clientX - sx, dy = Math.abs(p.clientY - sy);
        if (dy < 60) { if (isOpen() && dx < -70) closeNav(); else if (!isOpen() && sx < 24 && dx > 80) openNav(); }
        sx = null;
      }, { passive: true });
    }
    // mark the current page link
    var here = location.pathname.replace(/\/+$/, "") || "/";
    Array.prototype.forEach.call(document.querySelectorAll("#site-nav a[href]"), function (a) {
      if ((a.getAttribute("href").replace(/\/+$/, "") || "/") === here) a.setAttribute("aria-current", "page");
    });
  });
})();
