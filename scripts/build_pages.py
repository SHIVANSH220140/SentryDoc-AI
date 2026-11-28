"""Wrap content/*.html fragments in the shared layout -> static/*.html (no JS needed for navigation)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

HEAD_SCRIPTS = '<script src="/static/js/i18n.js"></script><script src="/static/js/site.js"></script>'

HEADER = """<a class="skip" href="#main" data-i18n="skip">Skip to main content</a>
<svg class="sprite" aria-hidden="true" focusable="false"><defs>
<symbol id="i-home" viewBox="0 0 24 24"><path d="M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10"/></symbol>
<symbol id="i-shield" viewBox="0 0 24 24"><path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM9 12l2 2 4-4"/></symbol>
<symbol id="i-dash" viewBox="0 0 24 24"><path d="M4 4h7v9H4zM13 4h7v5h-7zM13 11h7v9h-7zM4 15h7v5H4z"/></symbol>
<symbol id="i-upload" viewBox="0 0 24 24"><path d="M12 16V4m0 0l-4 4m4-4l4 4M4 20h16"/></symbol>
<symbol id="i-user" viewBox="0 0 24 24"><path d="M12 12a4 4 0 100-8 4 4 0 000 8zM4 21c0-4 4-6 8-6s8 2 8 6"/></symbol>
<symbol id="i-lock" viewBox="0 0 24 24"><path d="M6 11h12v9H6zM8 11V8a4 4 0 018 0v3"/></symbol>
<symbol id="i-doc" viewBox="0 0 24 24"><path d="M7 3h8l4 4v14H7zM15 3v4h4M10 12h6M10 16h6"/></symbol>
<symbol id="i-cookie" viewBox="0 0 24 24"><path d="M12 3a9 9 0 109 9 4 4 0 01-4-4 4 4 0 01-5-5zM9 12h.01M14 15h.01M10 16h.01"/></symbol>
<symbol id="i-card" viewBox="0 0 24 24"><path d="M3 6h18v12H3zM3 10h18M7 15h3"/></symbol>
<symbol id="i-access" viewBox="0 0 24 24"><path d="M12 7a1.5 1.5 0 100-3 1.5 1.5 0 000 3zM5 9h14M12 9v5m0 0l-3 6m3-6l3 6"/></symbol>
<symbol id="i-info" viewBox="0 0 24 24"><path d="M12 21a9 9 0 100-18 9 9 0 000 18zM12 11v6M12 7.5h.01"/></symbol>
<symbol id="i-out" viewBox="0 0 24 24"><path d="M10 4H5v16h5M15 8l4 4-4 4M19 12H9"/></symbol>
<symbol id="i-x" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></symbol>
<symbol id="i-globe" viewBox="0 0 24 24"><path d="M12 21a9 9 0 100-18 9 9 0 000 18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/></symbol>
<symbol id="i-theme" viewBox="0 0 24 24"><path d="M20 14.5A8 8 0 019.5 4 8 8 0 1020 14.5z"/></symbol>
</defs></svg>
<header class="site topbar"><div class="wrap">
<button type="button" class="menu-btn" id="nav-toggle" aria-expanded="false" aria-controls="site-nav" aria-haspopup="dialog" data-i18n-attr="aria-label:nav.menu"><span class="burger" aria-hidden="true"><i></i><i></i><i></i></span><span class="menu-label" data-i18n="nav.menu">Menu</span></button>
<a class="brand" href="/"><img src="/static/favicon.svg" alt="" width="28" height="28">SentryDoc AI</a>
<span class="spacer"></span>
<a class="btn cta guest-only" href="/app" data-i18n="nav.app">Open the app</a>
</div></header>
<div class="scrim" id="nav-scrim" hidden></div>
<aside id="site-nav" class="drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-title" hidden>
<div class="drawer-head">
<div class="drawer-brand"><img src="/static/favicon.svg" alt="" width="34" height="34"><div><strong id="drawer-title">SentryDoc AI</strong><span class="tag-line" data-i18n="nav.tagline">Document risk assessment</span></div></div>
<button type="button" class="drawer-close" id="nav-close" data-i18n-attr="aria-label:nav.close"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-x"/></svg></button>
</div>
<div class="drawer-user app-only" hidden><span class="avatar sm" id="drawer-avatar" aria-hidden="true">?</span><div><span class="tag-line" data-i18n="nav.signedInAs">Signed in as</span><strong id="drawer-email"></strong></div></div>
<div class="drawer-body">
<nav aria-label="Primary" data-i18n-attr="aria-label:nav.primary">
<h2 class="sec" data-i18n="nav.sec.main">Navigate</h2>
<ul>
<li><a href="/"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-home"/></svg><span data-i18n="nav.home">Home</span></a></li>
<li class="guest-only"><a href="/app"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-shield"/></svg><span data-i18n="nav.app">Open the app</span></a></li>
<li class="app-only" hidden><button type="button" class="navlink" id="nav-dashboard"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-dash"/></svg><span data-i18n="nav.dashboard">Dashboard</span></button></li>
<li class="app-only" hidden><button type="button" class="navlink" id="nav-upload"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-upload"/></svg><span data-i18n="nav.analyze">New analysis</span></button></li>
<li class="app-only" hidden><button type="button" class="navlink" id="nav-settings"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-user"/></svg><span data-i18n="nav.account">Account &amp; privacy</span></button></li>
</ul>
<h2 class="sec" data-i18n="nav.sec.legal">Legal &amp; info</h2>
<ul>
<li><a href="/privacy"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-lock"/></svg><span data-i18n="footer.privacy">Privacy Policy</span></a></li>
<li><a href="/terms"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-doc"/></svg><span data-i18n="footer.terms">Terms of Service</span></a></li>
<li><a href="/cookies"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-cookie"/></svg><span data-i18n="footer.cookies">Cookie Policy</span></a></li>
<li><a href="/refunds"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-card"/></svg><span data-i18n="footer.refunds">Refund Policy</span></a></li>
<li><a href="/accessibility"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-access"/></svg><span data-i18n="footer.accessibility">Accessibility</span></a></li>
<li><a href="/about"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-info"/></svg><span data-i18n="footer.about">About &amp; contact</span></a></li>
</ul>
</nav>
<h2 class="sec" data-i18n="nav.sec.prefs">Preferences</h2>
<div class="pref-row"><span class="pref-name"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-globe"/></svg><span data-i18n="nav.language">Language</span></span>
<div class="lang" role="group" data-i18n-attr="aria-label:nav.language"><button type="button" data-lang="en" lang="en" aria-pressed="true">EN</button><button type="button" data-lang="hi" lang="hi" aria-pressed="false">हिन्दी</button></div></div>
<div class="pref-row"><span class="pref-name"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-theme"/></svg><span data-i18n="nav.theme">Theme</span></span>
<button type="button" class="theme-btn" id="theme-toggle" aria-label="Switch to dark theme"><span class="ticon" aria-hidden="true">&#9790;</span><span class="tlabel"></span></button></div>
</div>
<div class="drawer-foot">
<button type="button" class="signout app-only" id="btn-logout" hidden><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><use href="#i-out"/></svg><span data-i18n="nav.signout">Sign out</span></button>
<p data-i18n="footer.note">AI-generated risk signals only. Not a certification of authenticity.</p>
</div>
</aside>"""

FOOTER = """<footer class="site"><div class="wrap"><ul><li><a href="/privacy" data-i18n="footer.privacy">Privacy Policy</a></li><li><a href="/terms" data-i18n="footer.terms">Terms of Service</a></li><li><a href="/cookies" data-i18n="footer.cookies">Cookie Policy</a></li><li><a href="/refunds" data-i18n="footer.refunds">Refund Policy</a></li><li><a href="/accessibility" data-i18n="footer.accessibility">Accessibility</a></li><li><a href="/about" data-i18n="footer.about">About &amp; contact</a></li></ul>
<p data-i18n="footer.noteSite">SentryDoc AI provides AI-generated risk signals only. It does not certify that any document is genuine or forged.</p></div></footer>
<div id="cookie-notice" role="region" aria-label="Cookie notice" data-i18n-attr="aria-label:cookie.aria" hidden><div class="wrap"><p data-i18n-html="cookie.text">SentryDoc AI uses one strictly necessary sign-in cookie and no analytics or advertising cookies. Your theme and language choice are kept in your browser only. <a href="/cookies">Cookie Policy</a></p><button type="button" id="cookie-ok" data-i18n="cookie.ok">OK</button></div></div>
<script src="/static/js/notice.js"></script>"""

LAYOUT = """<!doctype html>
<html lang="en" data-theme="light"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title{title_attr}>{title}</title><meta name="description" content="{desc}">
<link rel="icon" href="/static/favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="/static/css/styles.css">
{head_scripts}</head>
<body>{header}
<main id="main" class="wrap {cls}" tabindex="-1">
{note}{body}
</main>
{footer}</body></html>
"""
NOTE = '<p id="legal-note" class="notice lang-note" data-i18n="legal.note" hidden>This legal page is available in English only. The rest of the site follows your language choice.</p>\n'

PAGES = {
    "index": ("Home – SentryDoc AI", "AI-assisted document risk assessment with evidence you can inspect.", "", ' data-i18n="home.title"'),
    "privacy": ("Privacy Policy – SentryDoc AI", "How SentryDoc AI handles your data.", "legal", ""),
    "terms": ("Terms of Service – SentryDoc AI", "Terms for using SentryDoc AI.", "legal", ""),
    "cookies": ("Cookie Policy – SentryDoc AI", "Cookies and browser storage used by SentryDoc AI.", "legal", ""),
    "refunds": ("Refund Policy – SentryDoc AI", "Refund policy for SentryDoc AI.", "legal", ""),
    "accessibility": ("Accessibility statement – SentryDoc AI", "Accessibility of SentryDoc AI.", "legal", ""),
    "about": ("About & contact – SentryDoc AI", "About SentryDoc AI and how to contact us.", "legal", ""),
}
if __name__ == "__main__":
    for name, (title, desc, cls, title_attr) in PAGES.items():
        body = (ROOT / "content" / f"{name}.html").read_text()
        html = LAYOUT.format(title=title, desc=desc, cls=cls, body=body, title_attr=title_attr, header=HEADER, footer=FOOTER,
                             head_scripts=HEAD_SCRIPTS, note=NOTE if cls == "legal" else "")
        (ROOT / "static" / f"{name}.html").write_text(html)
    print("built", len(PAGES), "pages")
