(function () {
  "use strict";
  var SD = window.SD, t = SD.t;
  var $ = function (id) { return document.getElementById(id); };
  var csrf = null, cfg = null, cur = null, page = 1, selected = null, cooldownTimer = null, expiryTimer = null, pendingEmail = "";
  var view = "login", history = null, docs = [];

  // ---------- helpers ----------
  function el(tag, attrs, kids) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === "text") n.textContent = attrs[k]; else n.setAttribute(k, attrs[k]);
    });
    (kids || []).forEach(function (c) { n.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
    return n;
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function say(msg) { $("status").textContent = msg || ""; }
  function fail(msg) { $("alert").textContent = msg || ""; }
  function lsGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }

  async function api(path, opts) {
    opts = opts || {};
    var headers = {};
    if (csrf) headers["X-CSRF-Token"] = csrf;
    if (opts.json) headers["Content-Type"] = "application/json";
    var r;
    try {
      r = await fetch(path, { method: opts.method || "GET", credentials: "same-origin", headers: headers,
        body: opts.json ? JSON.stringify(opts.json) : opts.form });
    } catch (e) { throw new Error(t("err.network")); }
    var data = null;
    try { data = await r.json(); } catch (e) { /* non-JSON */ }
    if (!r.ok) {
      if (r.status === 401 && cfg) { cfg = null; csrf = null; setSignedIn(false); show("login"); }
      throw new Error((data && typeof data.detail === "string" && SD.serverMsg(data.detail)) || t("err.request", { n: r.status }));
    }
    return data;
  }

  var SHELL_VIEWS = ["dashboard", "upload", "work", "settings"];
  function setSignedIn(on) {
    Array.prototype.forEach.call(document.querySelectorAll(".app-only"), function (n) { n.hidden = !on; });
    Array.prototype.forEach.call(document.querySelectorAll(".guest-only"), function (n) { n.hidden = on; });
  }
  function show(name) {
    fail(""); say(""); view = name;
    $("view-login").hidden = name !== "login";
    $("view-otp").hidden = name !== "otp";
    $("shell").hidden = SHELL_VIEWS.indexOf(name) < 0;
    SHELL_VIEWS.forEach(function (v) { $("view-" + v).hidden = v !== name; });
    var navFor = { dashboard: "nav-dashboard", upload: "nav-upload", settings: "nav-settings" };
    Object.keys(navFor).forEach(function (v) {
      var b = $(navFor[v]); if (name === v) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
    });
    var h = $("h-" + (name === "dashboard" ? "dash" : name)); if (h) h.focus();
  }

  // ---------- auth ----------
  $("form-email").addEventListener("submit", async function (e) {
    e.preventDefault(); fail("");
    var email = $("email").value.trim();
    if (!email) { fail(t("login.needEmail")); $("email").focus(); return; }
    if (!$("accept-terms").checked || !$("confirm-adult").checked) { fail(t("login.needConsent")); return; }
    $("btn-send").disabled = true;
    try {
      var r = await api("/api/auth/request-otp", { method: "POST", json: { email: email, accept_terms: true, confirm_adult: true } });
      pendingEmail = email; $("otp-info").textContent = sentText(r); show("otp"); startCooldown(r.cooldown_seconds || 60); $("otp").focus();
    } catch (err) { fail(err.message); } finally { $("btn-send").disabled = false; }
  });
  function sentText(r) { return r.expires_minutes ? t("otp.sent", { n: r.expires_minutes }) : r.message; }
  function startCooldown(sec) {
    clearInterval(cooldownTimer); var left = sec; var b = $("btn-resend"); b.disabled = true;
    function tick() { $("resend-hint").textContent = left > 0 ? t("otp.cooldown", { n: left }) : ""; if (left <= 0) { b.disabled = false; clearInterval(cooldownTimer); } left--; }
    tick(); cooldownTimer = setInterval(tick, 1000);
  }
  $("btn-resend").addEventListener("click", async function () {
    try { var r = await api("/api/auth/request-otp", { method: "POST", json: { email: pendingEmail, accept_terms: true, confirm_adult: true } }); say(sentText(r)); startCooldown(r.cooldown_seconds || 60); } catch (err) { fail(err.message); }
  });
  $("btn-back").addEventListener("click", function () { show("login"); $("email").focus(); });
  $("form-otp").addEventListener("submit", async function (e) {
    e.preventDefault(); fail("");
    var code = $("otp").value.trim();
    if (!/^\d{6}$/.test(code)) { fail(t("otp.invalid")); $("otp").focus(); return; }
    $("btn-verify").disabled = true;
    try {
      var r = await api("/api/auth/verify-otp", { method: "POST", json: { email: pendingEmail, code: code } });
      csrf = r.csrf_token; $("otp").value = ""; await boot(); say(t("signedIn"));
    } catch (err) { fail(err.message); $("otp").select(); } finally { $("btn-verify").disabled = false; }
  });
  $("btn-logout").addEventListener("click", async function () {
    try { await api("/api/auth/logout", { method: "POST" }); } catch (e) { /* cookie cleared server-side when possible */ }
    csrf = null; cfg = null; cur = null; history = null; clearInterval(expiryTimer); setSignedIn(false); show("login"); say(t("signedOut"));
  });

  // ---------- boot ----------
  async function boot() {
    try { cfg = await api("/api/auth/me"); } catch (e) { cfg = null; setSignedIn(false); show("login"); return; }
    csrf = cfg.csrf_token; setSignedIn(true);
    // language: this browser's saved choice wins; otherwise adopt the account's saved choice
    if (!lsGet("sd_lang") && cfg.language) SD.setLang(cfg.language);
    else if (cfg.language !== SD.getLang()) saveLang();
    [$("model"), $("pref-model")].forEach(function (sel) {
      clear(sel); cfg.models.forEach(function (m) { var o = el("option", { value: m, text: m }); if (m === cfg.preferred_model) o.selected = true; sel.appendChild(o); });
    });
    paintUploadText();
    await openDashboard();
  }
  function saveLang() { if (cfg) api("/api/privacy/preferences", { method: "PUT", json: { language: SD.getLang() } }).catch(function () {}); }
  function paintUploadText() {
    if (!cfg) return;
    $("upload-limits").textContent = t("up.limits", { mb: cfg.max_upload_mb, pages: cfg.max_pages });
    $("upload-notice").innerHTML = t("up.notice", { n: Math.round(cfg.doc_ttl_seconds / 60) }); // trusted dictionary string
  }

  $("nav-upload").addEventListener("click", function () { show("upload"); });
  $("btn-dash-new").addEventListener("click", function () { show("upload"); });
  $("nav-dashboard").addEventListener("click", function () { openDashboard(); });

  // ---------- dashboard ----------
  var CATS = ["low", "moderate", "elevated", "high", "inconclusive"];
  async function openDashboard() {
    show("dashboard");
    $("avatar").textContent = (cfg.email.charAt(0) || "?").toUpperCase();
    $("dash-email").textContent = cfg.email;
    $("drawer-email").textContent = cfg.email; $("drawer-avatar").textContent = (cfg.email.charAt(0) || "?").toUpperCase();
    try { history = await api("/api/history"); } catch (e) { history = { items: [], stats: null }; fail(e.message); }
    try {
      var a = await api("/api/account"); cfg.created_at = a.created_at;
    } catch (e) { /* optional */ }
    await loadDocs();
    renderDashboard();
  }
  function stat(value, label) { return el("div", { class: "stat" }, [el("div", { class: "v", text: value }), el("div", { class: "l", text: label })]); }
  function renderDashboard() {
    if (!history || !cfg) return;
    $("dash-since").textContent = cfg.created_at ? t("dash.memberSince", { d: SD.fmtDate(cfg.created_at) }) : "";
    var st = history.stats || { total: 0, average_score: null, flagged: 0, by_category: {} }, items = history.items || [];
    var s = $("stats"); clear(s);
    s.appendChild(stat(String(st.total), t("dash.total")));
    s.appendChild(stat(st.average_score === null || st.average_score === undefined ? "–" : st.average_score + "/100", t("dash.avg")));
    s.appendChild(stat(String(st.flagged), t("dash.flagged")));
    s.appendChild(stat(items.length ? SD.fmtDate(items[0].created_at) : t("dash.none"), t("dash.last")));
    var d = $("dist"); clear(d);
    var max = Math.max.apply(null, CATS.map(function (c) { return st.by_category[c] || 0; }).concat([1]));
    CATS.forEach(function (c) {
      var n = st.by_category[c] || 0, fill = el("div", { class: "fill" });
      fill.style.width = (n / max * 100) + "%";
      d.appendChild(el("div", { class: "row c-" + c }, [el("span", { class: "name", text: t("risk." + c) }), el("div", { class: "track", "aria-hidden": "true" }, [fill]), el("span", { class: "n", text: String(n) })]));
    });
    // filter (keep the current choice across redraws)
    var f = $("hist-filter"), keep = f.value || "all"; clear(f);
    f.appendChild(el("option", { value: "all", text: t("dash.all") }));
    CATS.forEach(function (c) { f.appendChild(el("option", { value: c, text: t("risk." + c) })); });
    f.value = keep;
    renderHistoryList();
    $("btn-hist-clear").hidden = !items.length;
    renderDocList();
  }
  function renderHistoryList() {
    var ul = $("hist"); clear(ul);
    var items = (history && history.items) || [], f = $("hist-filter").value;
    var shown = f && f !== "all" ? items.filter(function (i) { return i.risk_category === f; }) : items;
    if (!shown.length) { ul.appendChild(el("li", { class: "hint", text: items.length ? t("dash.emptyFiltered") : t("dash.empty") })); return; }
    shown.forEach(function (i) {
      var badge = el("span", { class: "badge risk-" + i.risk_category, text: t("risk." + i.risk_category) + (i.risk_category === "inconclusive" ? "" : " · " + t("dash.score", { s: i.risk_score })) });
      var del = el("button", { type: "button", class: "danger", "aria-label": t("dash.deleteAria", { f: i.filename }), text: t("dash.delete") });
      del.addEventListener("click", async function () {
        try { await api("/api/history/" + i.id, { method: "DELETE" }); history = await api("/api/history"); renderDashboard(); say(t("dash.removed")); } catch (e) { fail(e.message); }
      });
      ul.appendChild(el("li", { class: "hi" }, [
        el("div", {}, [el("div", { class: "fn", text: i.filename }),
          el("div", { class: "sub", text: SD.fmtDate(i.created_at, true) + " · " + i.document_type }),
          el("div", { class: "sub", text: t("dash.meta", { p: i.page_count, n: i.finding_count, m: i.model }) })]),
        el("div", { class: "side" }, [badge, del]),
        el("p", { class: "sum", text: i.summary })]));
    });
  }
  $("hist-filter").addEventListener("change", renderHistoryList);
  $("btn-hist-clear").addEventListener("click", async function () {
    if (!window.confirm(t("dash.confirmClear"))) return;
    try { await api("/api/history", { method: "DELETE" }); history = await api("/api/history"); renderDashboard(); say(t("dash.cleared")); } catch (e) { fail(e.message); }
  });

  // ---------- account & privacy ----------
  async function openSettings(stay) {
    if (!stay) show("settings");
    try {
      var a = await api("/api/account"), dl = $("acct"); clear(dl);
      [[t("set.email"), a.email], [t("set.created"), SD.fmtDate(a.created_at, true)],
       [t("set.terms"), a.terms_version], [t("set.open"), String(a.open_documents)], [t("set.history"), String(a.history_count)],
       [t("set.held"), SD.getLang() === "en" ? a.data_held.join("; ") : t("set.heldList")]]
        .forEach(function (p) { dl.appendChild(el("dt", { text: p[0] })); dl.appendChild(el("dd", { text: p[1] })); });
    } catch (e) { fail(e.message); }
  }
  $("nav-settings").addEventListener("click", function () { openSettings(); });
  $("btn-pref").addEventListener("click", async function () {
    try { await api("/api/privacy/preferences", { method: "PUT", json: { preferred_model: $("pref-model").value } }); say(t("set.saved")); } catch (e) { fail(e.message); }
  });
  $("btn-del-all").addEventListener("click", async function () {
    await loadDocs();
    for (var i = 0; i < docs.length; i++) { try { await api("/api/session/" + encodeURIComponent(docs[i].session_id), { method: "DELETE" }); } catch (e) { /* already gone */ } }
    cur = null; await loadDocs(); say(t("set.delDocsDone"));
  });
  $("btn-del-hist").addEventListener("click", async function () {
    if (!window.confirm(t("dash.confirmClear"))) return;
    try { await api("/api/history", { method: "DELETE" }); history = null; say(t("dash.cleared")); openSettings(true); } catch (e) { fail(e.message); }
  });
  var dlg = $("dlg-delete");
  $("btn-del-account").addEventListener("click", function () { $("confirm-text").value = ""; dlg.showModal(); $("confirm-text").focus(); });
  $("btn-cancel-delete").addEventListener("click", function () { dlg.close(); $("btn-del-account").focus(); });
  $("form-delete").addEventListener("submit", async function (e) {
    e.preventDefault();
    if ($("confirm-text").value !== "DELETE") { fail(t("dlg.mismatch")); return; }
    try {
      await api("/api/account", { method: "DELETE", json: { confirm: "DELETE" } });
      dlg.close(); csrf = null; cfg = null; cur = null; history = null; setSignedIn(false); show("login"); say(t("dlg.done"));
    } catch (err) { dlg.close(); fail(err.message); }
  });

  // ---------- upload / analyse ----------
  async function loadDocs() {
    try { docs = (await api("/api/session")).sessions; } catch (e) { docs = []; }
    renderDocList();
  }
  function renderDocList() {
    var ul = $("doc-list"); clear(ul);
    if (!docs.length) { ul.appendChild(el("li", { class: "hint", text: t("up.noOpen") })); return; }
    docs.forEach(function (d, i) {
      var b = el("button", { type: "button", class: "secondary", text: t("up.openItem", { i: i + 1, p: d.page_count, t: SD.fmtTime(d.expires_at) }) });
      b.addEventListener("click", async function () {
        try { cur = await api("/api/session/" + encodeURIComponent(d.session_id)); openResults(); } catch (e) { fail(e.message); loadDocs(); }
      });
      ul.appendChild(el("li", {}, [b]));
    });
  }
  $("form-upload").addEventListener("submit", async function (e) {
    e.preventDefault(); fail("");
    var f = $("file").files[0];
    if (!f) { fail(t("up.needFile")); $("file").focus(); return; }
    if (!$("confirm-auth").checked) { fail(t("up.needAuth")); return; }
    var fd = new FormData(); fd.append("file", f); fd.append("confirm_authorized", "true"); fd.append("model", $("model").value); fd.append("language", SD.getLang());
    $("btn-analyze").disabled = true; $("busy").hidden = false; say(t("up.busyShort"));
    try { cur = await api("/api/analyze", { method: "POST", form: fd }); $("file").value = ""; history = null; await loadDocs(); openResults(); say(t("up.done")); }
    catch (err) { fail(err.message); say(""); }
    finally { $("btn-analyze").disabled = false; $("busy").hidden = true; }
  });

  // ---------- results ----------
  var ICON = { low: "✔", moderate: "▲", elevated: "▲", high: "⚠", inconclusive: "?" };
  function openResults() { page = 1; selected = null; show("work"); renderResults(); }
  function renderResults() {
    var r = cur.report, card = $("risk-card"); clear(card);
    card.appendChild(el("h2", { text: t("res.risk") }));
    var label = t("res.riskSignal", { c: t("risk." + r.risk_category) }) + (r.risk_category === "inconclusive" ? "" : " — " + r.risk_score + "/100");
    card.appendChild(el("div", { class: "risk risk-" + r.risk_category }, [el("span", { "aria-hidden": "true", text: ICON[r.risk_category] || "?" }), el("span", { text: label })]));
    if (r.risk_category !== "inconclusive") { var bar = el("div", { class: "bar", "aria-hidden": "true" }, [el("div", {})]); bar.firstChild.style.width = r.risk_score + "%"; card.appendChild(bar); }
    card.appendChild(el("p", { class: "warn", text: t("res.riskWarn", { t: r.document_type, q: t("q." + r.image_quality) }) }));
    card.appendChild(el("p", { text: r.summary }));
    renderFindings(); renderFields(); renderMeta(); renderLimits(); renderChat(); drawPage(); tickExpiry();
  }
  function renderFindings() {
    var host = $("findings"); clear(host); var fs = cur.report.findings;
    if (!fs.length) { host.appendChild(el("p", { text: t("res.noFindings") })); return; }
    var ol = el("ol", { class: "findings" });
    fs.forEach(function (f) {
      var b = el("button", { type: "button", class: "finding", "aria-pressed": String(selected === f.id), "data-id": String(f.id) }, [
        el("span", { class: "n", text: String(f.id) }),
        el("strong", { text: f.title }),
        el("div", { class: "meta", text: t("res.pageShort", { p: f.page }) + " · " + t("sev." + f.severity) + " · " + t("cat." + f.category) + (f.bbox ? "" : " · " + t("res.noLocation")) })]);
      var more = el("div", { class: "more" }, [el("p", { text: f.description }), el("p", {}, [el("b", { text: t("res.evidence") }), document.createTextNode(f.evidence)])]);
      more.hidden = selected !== f.id;
      b.addEventListener("click", function () { select(f.id); });
      ol.appendChild(el("li", {}, [b, more]));
    });
    host.appendChild(ol);
  }
  function select(id) {
    selected = selected === id ? null : id;
    var f = cur.report.findings.find(function (x) { return x.id === id; });
    if (selected && f && f.page !== page) page = f.page;
    document.querySelectorAll(".finding").forEach(function (b) {
      var on = Number(b.getAttribute("data-id")) === selected;
      b.setAttribute("aria-pressed", on ? "true" : "false");
      b.nextSibling.hidden = !on;
    });
    drawPage();
  }
  function drawPage() {
    $("page-label").textContent = t("res.pageOf", { p: page, n: cur.page_count });
    $("prev").disabled = page <= 1; $("next").disabled = page >= cur.page_count;
    var img = $("page-img");
    img.alt = t("res.pageAlt", { p: page });
    var src = "/api/session/" + encodeURIComponent(cur.session_id) + "/page/" + page;
    if (img.getAttribute("src") !== src) img.src = src;
    var host = $("preview"); host.querySelectorAll(".bbox").forEach(function (n) { n.remove(); });
    cur.report.findings.forEach(function (f) {
      if (f.page !== page || !f.bbox) return;
      var y0 = f.bbox[0], x0 = f.bbox[1], y1 = f.bbox[2], x1 = f.bbox[3]; // 0-1000 normalised => percentages, independent of display size
      var b = el("button", { type: "button", class: "bbox", "aria-pressed": String(selected === f.id), "aria-label": t("res.findingLabel", { n: f.id, t: f.title }) }, [el("span", { "aria-hidden": "true", text: String(f.id) })]);
      b.style.top = y0 / 10 + "%"; b.style.left = x0 / 10 + "%"; b.style.height = (y1 - y0) / 10 + "%"; b.style.width = (x1 - x0) / 10 + "%";
      b.addEventListener("click", function () { select(f.id); });
      host.appendChild(b);
    });
  }
  $("prev").addEventListener("click", function () { if (page > 1) { page--; drawPage(); } });
  $("next").addEventListener("click", function () { if (page < cur.page_count) { page++; drawPage(); } });
  function table(head, rows) {
    var tb = el("table"), tr = el("tr");
    head.forEach(function (h) { tr.appendChild(el("th", { scope: "col", text: h })); });
    tb.appendChild(el("thead", {}, [tr])); var body = el("tbody");
    rows.forEach(function (r) { var row = el("tr"); r.forEach(function (c) { row.appendChild(el("td", { text: c })); }); body.appendChild(row); });
    tb.appendChild(body); return tb;
  }
  function renderFields() {
    var h = $("fields"); clear(h); var fs = cur.report.extracted_fields;
    h.appendChild(fs.length ? table([t("res.colField"), t("res.colValue"), t("res.colPage")], fs.map(function (f) { return [f.name, f.value, f.page ? String(f.page) : "–"]; })) : el("p", { text: t("res.noFields") }));
  }
  function renderMeta() {
    var h = $("meta"); clear(h);
    h.appendChild(table([t("res.colObs"), t("res.colVal"), t("res.colWhy")], cur.metadata.map(function (m) { return [m.label + (m.severity === "note" ? " (" + t("res.note") + ")" : ""), m.value, m.explanation]; })));
  }
  function renderLimits() {
    var h = $("limits"); clear(h);
    [[t("res.limitations"), cur.report.limitations], [t("res.nextSteps"), cur.report.next_steps]].forEach(function (g) {
      h.appendChild(el("h3", { text: g[0] })); var ul = el("ul");
      (g[1].length ? g[1] : [t("res.none")]).forEach(function (x) { ul.appendChild(el("li", { text: x })); }); h.appendChild(ul);
    });
    h.appendChild(el("p", { class: "hint", text: t("res.boxNote") }));
  }
  function tickExpiry() {
    clearInterval(expiryTimer);
    function tick() {
      if (!cur) return;
      var left = Math.round(cur.expires_at - Date.now() / 1000);
      if (left <= 0) { $("expiry").textContent = t("res.expired"); clearInterval(expiryTimer); return; }
      $("expiry").textContent = t("res.expiry", { t: SD.fmtTime(cur.expires_at), m: Math.ceil(left / 60) });
    }
    tick(); expiryTimer = setInterval(tick, 30000);
  }

  // ---------- chat ----------
  function addMsg(role, text) { var log = $("chatlog"); log.appendChild(el("div", { class: "msg" }, [el("b", { text: role === "user" ? t("res.you") : t("res.ai") }), document.createTextNode(text)])); log.scrollTop = log.scrollHeight; }
  var chatLocal = [];
  function renderChat() { clear($("chatlog")); chatLocal = (cur.chat || []).slice(); chatLocal.forEach(function (m) { addMsg(m.role, m.content); }); }
  $("form-chat").addEventListener("submit", async function (e) {
    e.preventDefault(); fail("");
    var q = $("chat-q").value.trim(); if (!q) { fail(t("res.needQ")); $("chat-q").focus(); return; }
    $("btn-chat").disabled = true; addMsg("user", q); chatLocal.push({ role: "user", content: q }); $("chat-q").value = "";
    try { var r = await api("/api/chat", { method: "POST", json: { session_id: cur.session_id, message: q } }); addMsg("assistant", r.answer); chatLocal.push({ role: "assistant", content: r.answer }); cur.chat = chatLocal.slice(); }
    catch (err) { fail(err.message); } finally { $("btn-chat").disabled = false; $("chat-q").focus(); }
  });

  // ---------- delete / report ----------
  $("btn-delete-doc").addEventListener("click", async function () {
    try { await api("/api/session/" + cur.session_id, { method: "DELETE" }); } catch (e) { /* already gone */ }
    cur = null; clearInterval(expiryTimer); await openDashboard(); say(t("res.deleted"));
  });
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  $("btn-report").addEventListener("click", function () {
    var r = cur.report, L = SD.getLang();
    var h = "<!doctype html><html lang='" + L + "'><meta charset=utf-8><title>" + esc(t("rep.title")) + "</title><body style='font-family:system-ui,\"Noto Sans Devanagari\",Arial,sans-serif;max-width:50rem;margin:2rem auto;padding:0 1rem'>";
    h += "<h1>" + esc(t("rep.title")) + "</h1><p><strong>" + esc(t("rep.generated")) + "</strong> " + esc(new Date().toLocaleString(L === "hi" ? "hi-IN" : undefined)) + "</p>";
    h += "<p><em>" + esc(t("rep.disclaimer")) + "</em></p>";
    h += "<h2>" + esc(t("rep.risk")) + ": " + esc(t("risk." + r.risk_category)) + (r.risk_category === "inconclusive" ? "" : " (" + r.risk_score + "/100)") + "</h2><p>" + esc(t("rep.docType")) + ": " + esc(r.document_type) + " · " + esc(t("rep.quality")) + ": " + esc(t("q." + r.image_quality)) + "</p><p>" + esc(r.summary) + "</p>";
    h += "<h2>" + esc(t("res.findings")) + "</h2>" + (r.findings.length ? "<ol>" + r.findings.map(function (f) { return "<li><strong>" + esc(f.title) + "</strong> (" + esc(t("rep.pageWord")) + " " + f.page + ", " + esc(t("sev." + f.severity)) + ", " + esc(t("cat." + f.category)) + (f.bbox ? ", " + esc(t("rep.region")) + " " + esc(f.bbox.join(", ")) : "") + ")<br>" + esc(f.description) + "<br><em>" + esc(t("res.evidence")) + "</em>" + esc(f.evidence) + "</li>"; }).join("") + "</ol>" : "<p>" + esc(t("res.none")) + "</p>");
    h += "<h2>" + esc(t("res.fields")) + "</h2><ul>" + r.extracted_fields.map(function (f) { return "<li>" + esc(f.name) + ": " + esc(f.value) + "</li>"; }).join("") + "</ul>";
    h += "<h2>" + esc(t("rep.metaCtx")) + "</h2><ul>" + cur.metadata.map(function (m) { return "<li>" + esc(m.label) + ": " + esc(m.value) + " — " + esc(m.explanation) + "</li>"; }).join("") + "</ul>";
    h += "<h2>" + esc(t("res.limitations")) + "</h2><ul>" + r.limitations.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul><h2>" + esc(t("res.nextSteps")) + "</h2><ul>" + r.next_steps.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul></body></html>";
    var a = el("a", { download: "sentrydoc-report.html", href: URL.createObjectURL(new Blob([h], { type: "text/html" })) });
    document.body.appendChild(a); a.click(); a.remove(); say(t("res.downloaded"));
  });

  // ---------- language switch: redraw whatever is on screen ----------
  SD.onLang(function (lang, fromUser) {
    if (fromUser) saveLang();
    paintUploadText();
    if (view === "dashboard") renderDashboard();
    else if (view === "work" && cur) { renderResults(); }
    else if (view === "settings") openSettings(true);
    if (view === "otp") { /* message text was set from the server response; keep it */ }
    fail(""); say("");
  });

  boot();
})();
