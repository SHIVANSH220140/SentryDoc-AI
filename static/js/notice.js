// Informational cookie notice. SentryDoc AI sets only one strictly necessary cookie (see /cookies),
// so no consent is required. This script remembers dismissal in localStorage (not a cookie).
(function () {
  var KEY = "sd_notice_v1";
  try { if (localStorage.getItem(KEY)) return; } catch (e) { /* storage unavailable: show every time */ }
  var box = document.getElementById("cookie-notice");
  if (!box) return;
  box.hidden = false;
  document.getElementById("cookie-ok").addEventListener("click", function () {
    try { localStorage.setItem(KEY, JSON.stringify({ at: new Date().toISOString(), version: "2026-11-28-draft" })); } catch (e) {}
    box.hidden = true;
  });
})();
