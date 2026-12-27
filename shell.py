"""The page shell Applecroft shares with the portfolio: the header with the name and icons, the one text list
on the left, and a row of buttons under it. build_site.py writes it into site/index.html (between the
shell markers), into every generated page, and into site/shell.css and site/shell.js, so the pages cannot drift
apart. The look copies rizvihiqrar.github.io: same header, same left list, same theme choice (the browser
stores it under the key "theme", the same key the portfolio uses, because both sites share one address).
"""
PORTFOLIO = "https://iqrar-rizvi.github.io/"
REPO = "https://github.com/iqrar-rizvi/applecroft"
# The Data Validation Suite card sits under QA Automation on the portfolio, so that is the item marked here.
MENU = [("about", "About Me"), ("operations", "Operations"), ("enablement", "Enablement"),
        ("qa", "QA Automation"), ("training", "Training"), ("try", "Projects"), ("art", "Art")]
CURRENT = "qa"

ICON = {
    "linkedin": '<rect x="3" y="3" width="18" height="18" rx="4"/><path d="M8 10.5V16M8 7.6v.1M12 16v-5.5M12 13c0-1.6 1-2.5 2.3-2.5S16.5 11.4 16.5 13v3"/>',
    "instagram": '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><path d="M17.5 6.5v.01"/>',
    "x": '<path fill="currentColor" stroke="none" d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"/>',
    "github": '<path d="M9 19c-4.3 1.4-4.3-2.5-6-3m12 5v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 00-1.3-3.2 4.2 4.2 0 00-.1-3.2s-1.1-.3-3.5 1.3a12.3 12.3 0 00-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 00-.1 3.2A4.6 4.6 0 004 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21"/>',
}


def _icon(name, href, label):
    return (f'<a href="{href}" target="_blank" rel="noopener" aria-label="{label} (opens in a new tab)" title="{label}">'
            f'<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">{ICON[name]}</svg></a>')


def header():
    return ('<header class="site"><div class="hr"><a class="brand big" href="' + PORTFOLIO + '">Iqrar Rizvi</a>\n'
            '<div class="hicons">\n'
            + _icon("linkedin", "https://www.linkedin.com/in/iqrar-rizvi", "LinkedIn") + "\n"
            + _icon("instagram", "https://www.instagram.com/iqrar.rizvi.ai/", "Instagram") + "\n"
            + _icon("x", "https://x.com/iqrar_rizvi_ai", "X") + "\n"
            + _icon("github", "https://github.com/rizvihiqrar", "GitHub") + "\n"
            '<button id="theme" type="button" aria-label="Switch to Dark Mode" title="Switch to Dark Mode"></button>\n'
            '</div></div></header>')


def rail():
    items = []
    for key, name in MENU:
        cur = ' aria-current="true"' if key == CURRENT else ""
        items.append(f'<a class="item"{cur} href="{PORTFOLIO}#{key}">{name}</a>')
    return '<nav class="rail" id="rail" aria-label="Sections">' + "".join(items) + "</nav>"


def crumb(page):
    """Dashboard and SOPs are two pages of one case study, so they sit side by side as buttons. page is dashboard or sops."""
    def btn(key, href, text):
        cur = ' aria-current="page"' if key == page else ""
        return f'<a class="pb"{cur} href="{href}">{text}</a>'
    return ('<p class="crumb">' + btn("dashboard", "../index.html" if page == "sops" else "index.html", "Dashboard")
            + btn("sops", "sops/" if page == "dashboard" else "index.html", "SOPs")
            + f'<a class="pb alt" id="gh" href="{REPO}" target="_blank" rel="noopener">Code, data and tests <span aria-hidden="true">\u2197</span>'
              '<span class="sr"> (opens in a new tab)</span></a>'
            + '<button class="pb alt" id="aboutBtn" type="button" aria-haspopup="dialog" aria-controls="drawer">About this page</button></p>')


def open_shell(page):
    return ('<a class="skip" href="#main">Skip to Content</a>\n' + header() + '\n<div class="layout">\n' + rail()
            + '\n<div class="content" id="main">\n' + crumb(page))


CLOSE_SHELL = '</div>\n</div>\n<footer class="site"><span>\u00a9 2026 Iqrar Rizvi. All rights reserved.</span></footer>'

CSS = """/* The portfolio's header and left list, copied so Applecroft opens as part of the same site. Written by shell.py. */
:root{--hh:72px}
.skip{position:absolute;left:16px;top:-60px;background:var(--text);color:var(--bg);padding:8px 14px;border-radius:6px;z-index:90}.skip:focus{top:12px}
header.site{position:sticky;top:0;z-index:50;background:var(--bg)}
.hr{max-width:1280px;margin:0 auto;padding:0 24px;min-height:64px;display:flex;align-items:center;gap:0 18px}
.brand.big{display:block;margin-right:auto;padding:10px 0;font-weight:700;font-size:clamp(28px,4.2vw,42px);letter-spacing:-.02em;line-height:1.15;text-decoration:none;color:var(--text)}
.hicons{display:flex;gap:2px;flex:none}
.hicons a,.hicons button{box-sizing:border-box;width:44px;height:44px;border:1px solid transparent;background:none;border-radius:10px;display:grid;place-items:center;color:var(--text-2);cursor:pointer;padding:0;transition:border-color .15s,background-color .15s}
.hicons a:hover,.hicons button:hover,.hicons a:focus-visible,.hicons button:focus-visible{border-color:var(--accent);background:var(--card);color:var(--text)}
.hicons svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}
@media(prefers-reduced-motion:reduce){.hicons a,.hicons button{transition:none}}
@media(max-width:560px){.hr{padding:0 12px 0 16px}.brand.big{font-size:22px}.hicons a,.hicons button{width:38px;height:44px}}
.layout{max-width:1280px;margin:0 auto;padding:0 24px;display:grid;grid-template-columns:190px minmax(0,1fr);gap:40px}
.rail{position:sticky;top:90px;align-self:start;padding-top:24px;font-size:16px}
.rail a.item{display:block;color:var(--text-2);text-decoration:none;padding:5px 0}
.rail a.item:hover{color:var(--text)}
.rail a.item[aria-current=true]{color:var(--accent);font-weight:600}
@media(max-width:820px){.layout{grid-template-columns:minmax(0,1fr);gap:0}.rail{display:none}}
@media(max-width:480px){.layout{padding:0 16px}}
.content{min-width:0;padding:16px 0 0}
.crumb{display:flex;flex-wrap:wrap;gap:8px 10px;margin:8px 0 6px}
.pb{display:inline-flex;align-items:center;gap:6px;height:38px;padding:0 18px;border-radius:999px;border:1px solid var(--line-2);background:var(--card);color:var(--text);font:inherit;font-size:14.5px;font-weight:500;text-decoration:none;cursor:pointer}
.pb:hover{background:var(--surface-2)}
.pb[aria-current=page]{background:var(--text);color:var(--bg);border-color:var(--text)}
.pb.alt{background:transparent}.pb.alt:hover{background:var(--surface-2)}
footer.site{display:flex;justify-content:flex-end;max-width:1280px;margin:0 auto;padding:24px;font-size:13px;color:var(--text-3)}
"""

JS = """/* Theme, shared with the portfolio (same key, same address). Written by shell.py. */
(function(){
var SUN='<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',MOON='<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M20 14.5A8 8 0 019.5 4 8 8 0 1020 14.5z"/></svg>';
var r=document.documentElement,saved=null;try{saved=localStorage.getItem('theme')}catch(e){}
var h=(location.hash||'').replace('#','').split('&');
function set(t){r.setAttribute('data-theme',t);var b=document.getElementById('theme');if(!b)return;var d=t==='dark',l=d?'Switch to Light Mode':'Switch to Dark Mode';b.innerHTML=d?SUN:MOON;b.setAttribute('aria-label',l);b.title=l}
set(h.indexOf('light')>-1?'light':h.indexOf('dark')>-1?'dark':saved||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'));
document.addEventListener('DOMContentLoaded',function(){
 set(r.getAttribute('data-theme'));
 document.getElementById('theme').onclick=function(){var n=r.getAttribute('data-theme')==='dark'?'light':'dark';set(n);try{localStorage.setItem('theme',n)}catch(e){}};
});
})();
"""
