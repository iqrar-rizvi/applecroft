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
    "mail": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
    "linkedin": '<rect x="3" y="3" width="18" height="18" rx="4"/><path d="M8 10.5V16M8 7.6v.1M12 16v-5.5M12 13c0-1.6 1-2.5 2.3-2.5S16.5 11.4 16.5 13v3"/>',
    "instagram": '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><path d="M17.5 6.5v.01"/>',
    "x": '<path fill="currentColor" stroke="none" d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z"/>',
    "github": '<path d="M9 19c-4.3 1.4-4.3-2.5-6-3m12 5v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 00-1.3-3.2 4.2 4.2 0 00-.1-3.2s-1.1-.3-3.5 1.3a12.3 12.3 0 00-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 00-.1 3.2A4.6 4.6 0 004 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21"/>',
}


def _icon(name, href, label):
    return (f'<a href="{href}" target="_blank" rel="noopener" aria-label="{label} (opens in a new tab)" title="{label}">'
            f'<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">{ICON[name]}</svg></a>')


# One quick sum shows the address, as on the portfolio. The address is not in the page, only in the script, encoded.
MAILBOX = ('<div class="mailbox" id="mailbox" hidden aria-live="polite">\n'
           '<p class="check-why" id="check-why">One quick sum shows my email address and keeps spam bots out.</p>\n'
           '<form id="mcheck" class="mcheck" aria-describedby="check-why"><label for="mans" id="mq">What is 4 + 3?</label>'
           '<input id="mans" inputmode="numeric" autocomplete="off" aria-describedby="merr"><button class="mbtn" type="submit">Verify</button>'
           '<span id="merr" class="merr" role="alert"></span></form>\n'
           '<div class="mreveal" id="mreveal" hidden><span class="maddr" id="maddr"></span><button class="mbtn" id="mcopy" type="button">Copy</button></div>\n'
           '</div>\n<div class="toast" id="toast" role="status"></div>')


def header():
    mail = ('<button id="showmail" type="button" aria-expanded="false" aria-controls="mailbox" aria-label="Show email address" title="Email">'
            f'<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">{ICON["mail"]}</svg></button>\n')
    return ('<header class="site"><div class="hr"><a class="brand big" href="' + PORTFOLIO + '">Iqrar Rizvi</a>\n'
            '<div class="hicons">\n' + mail
            + _icon("linkedin", "https://www.linkedin.com/in/iqrar-rizvi", "LinkedIn") + "\n"
            + _icon("instagram", "https://www.instagram.com/iqrar.rizvi.ai/", "Instagram") + "\n"
            + _icon("x", "https://x.com/iqrar_rizvi_ai", "X") + "\n"
            + _icon("github", "https://github.com/rizvihiqrar", "GitHub") + "\n"
            '<button id="theme" type="button" aria-label="Switch to Dark Mode" title="Switch to Dark Mode"></button>\n'
            '</div></div>\n' + MAILBOX + '</header>')


def rail():
    items = []
    for key, name in MENU:
        cur = ' aria-current="true"' if key == CURRENT else ""
        items.append(f'<a class="item"{cur} href="{PORTFOLIO}#{key}">{name}</a>')
    return '<nav class="rail" id="rail" aria-label="Sections">' + "".join(items) + "</nav>"


def crumb(page):
    """Dashboard, SOPs, Reports, Cross-Check, Morning Brief, Renewals, Print Preview, Billing Check and Equipment Map are pages of one case study, so they sit side by side as buttons. page is dashboard, sops, reports, cross, brief, renewals, printform, billing or equipment."""
    pages = [("dashboard", "Dashboard", "index.html"), ("sops", "SOPs", "sops/"), ("reports", "Reports", "reports/"), ("cross", "Cross-Check", "crosscheck/"), ("brief", "Morning Brief", "brief/"), ("renewals", "Renewals", "renewals/"), ("printform", "Print Preview", "printform/"), ("billing", "Billing Check", "billing-check/"), ("equipment", "Equipment Map", "equipment/")]

    def btn(key, text, href):
        cur = ' aria-current="page"' if key == page else ""
        if page != "dashboard":
            href = "../index.html" if key == "dashboard" else ("index.html" if key == page else "../" + href)
        return f'<a class="pb"{cur} href="{href}">{text}</a>'
    return ('<nav class="crumb" aria-label="Pages in this case study">' + "".join(btn(*p) for p in pages)
            + f'<a class="pb alt" id="gh" href="{REPO}" target="_blank" rel="noopener">Code, data and tests <span aria-hidden="true">\u2197</span>'
              '<span class="sr"> (opens in a new tab)</span></a>'
            + '<button class="pb alt" id="aboutBtn" type="button" aria-haspopup="dialog" aria-controls="drawer">About this page</button></nav>')


def open_shell(page):
    return ('<a class="skip" href="#main">Skip to Content</a>\n' + header() + '\n<div class="layout">\n' + rail()
            + '\n<div class="content" id="main">\n' + crumb(page))


CLOSE_SHELL = '</div>\n</div>\n<footer class="site"><span>\u00a9 2026 Iqrar Rizvi. All rights reserved.</span></footer>'

CSS = """/* The portfolio's header and left list, copied so Applecroft opens as part of the same site. Written by shell.py. */
:root{--hh:72px}
.skip{position:absolute;left:16px;top:-60px;background:var(--text);color:var(--bg);padding:8px 14px;border-radius:6px;z-index:90}.skip:focus{top:12px}
header.site{position:sticky;top:0;z-index:50;background:var(--bg)}
.hr{max-width:1160px;margin:0 auto;padding:0 24px;min-height:64px;display:flex;align-items:center;gap:0 18px}
.brand.big{display:block;margin-right:auto;padding:10px 0;font-weight:700;font-size:clamp(28px,4.2vw,42px);letter-spacing:-.02em;line-height:1.15;text-decoration:none;color:var(--text)}
.hicons{display:flex;gap:2px;flex:none}
.hicons a,.hicons button{box-sizing:border-box;width:44px;height:44px;border:1px solid transparent;background:none;border-radius:10px;display:grid;place-items:center;color:var(--text-2);cursor:pointer;padding:0;transition:border-color .15s,background-color .15s}
.hicons a:hover,.hicons button:hover,.hicons a:focus-visible,.hicons button:focus-visible{border-color:var(--accent);background:var(--card);color:var(--text)}
.hicons svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}
@media(prefers-reduced-motion:reduce){.hicons a,.hicons button{transition:none}}
@media(max-width:560px){.hr{padding:0 12px 0 16px}.brand.big{font-size:22px}.hicons a,.hicons button{width:38px;height:44px}}
.layout{max-width:1160px;margin:0 auto;padding:0 24px;display:grid;grid-template-columns:190px minmax(0,1fr);gap:40px}
.rail{position:sticky;top:90px;align-self:start;padding-top:24px;font-size:16px}
.rail a.item{display:block;color:var(--text-2);text-decoration:none;padding:5px 0;line-height:1.6}
.rail a.item:hover{color:var(--text)}
.rail a.item[aria-current=true]{color:var(--accent);font-weight:600}
@media(max-width:820px){.layout{grid-template-columns:minmax(0,1fr);gap:0}.rail{display:none}}
@media(max-width:480px){.layout{padding:0 16px}}
.content{min-width:0;padding:46px 0 0}
@media(max-width:700px){.content{padding-top:24px}}
.crumb{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:0 0 14px}
/* the buttons copy the portfolio's .ap-btn: a filled coral one for where you are, thin outlined ones for the rest */
.pb{display:inline-flex;align-items:center;gap:8px;height:38px;padding:0 18px;border-radius:999px;box-sizing:border-box;border:1px solid transparent;background:var(--accent);color:#fff;font:inherit;font-size:15px;font-weight:700;text-decoration:none;cursor:pointer;transition:filter .2s,transform .2s}
:root[data-theme=dark] .pb{color:var(--bg)}
.pb:hover{filter:brightness(1.15);transform:translateY(-1px)}
.pb.alt,.pb:not([aria-current=page]){background:transparent;color:var(--text);border-color:var(--line)}
:root[data-theme=dark] .pb.alt,:root[data-theme=dark] .pb:not([aria-current=page]){color:var(--text)}
.pb.alt:hover,.pb:not([aria-current=page]):hover{background:var(--card);filter:none}
@media(prefers-reduced-motion:reduce){.pb{transition:none}.pb:hover{transform:none}}
.mailbox{max-width:1160px;margin:0 auto;padding:0 24px 14px}
.check-why{margin:0 0 8px;font-size:14px;color:var(--text-2)}
.mcheck{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.mcheck label{color:var(--text-2)}
.mcheck input{height:38px;width:84px;border:1px solid var(--line-2);border-radius:999px;padding:0 14px;background:var(--bg);color:var(--text);font:inherit}
.mbtn{height:38px;padding:0 16px;border-radius:999px;border:1px solid var(--line-2);background:var(--card);color:var(--text);font:inherit;font-weight:500;cursor:pointer}
.merr{color:var(--accent);font-size:14px}
.mreveal{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.maddr{font:15px ui-monospace,Consolas,monospace;padding:8px 14px;border:1px solid var(--line);border-radius:10px;background:var(--bg)}
.toast{position:fixed;left:50%;bottom:28px;transform:translateX(-50%);background:var(--text);color:var(--bg);padding:8px 16px;border-radius:999px;font-size:14px;z-index:90;opacity:0;pointer-events:none;transition:opacity .2s}.toast.on{opacity:1}
@media(max-width:480px){.mailbox{padding:0 16px 14px}}
html{overflow-y:scroll}  /* always show the scrollbar, as the tall portfolio does, so the page never shifts sideways between the two sites */
.totop{position:fixed;right:24px;bottom:90px;z-index:50;display:inline-flex;align-items:center;gap:6px;height:38px;padding:0 16px;border-radius:999px;border:1px solid var(--line);background:var(--card);color:var(--text);font:inherit;font-size:14.5px;font-weight:500;cursor:pointer;opacity:0;visibility:hidden;transition:opacity .2s,visibility .2s}
.totop.on{opacity:1;visibility:visible}.totop:hover{background:var(--surface-2)}
@media(prefers-reduced-motion:reduce){.totop{transition:none}}
@media print{.totop{display:none}.hicons{display:none}}
#main:focus{outline:none}
footer.site{display:flex;justify-content:flex-end;max-width:1160px;margin:0 auto;padding:24px;font-size:13px;color:var(--text-3)}
"""

JS = """/* Email: shown only after a sum is answered, so the address is not in the page. Written by shell.py. */
(function(){var sm=document.getElementById('showmail');if(!sm)return;
 var box=document.getElementById('mailbox'),f=document.getElementById('mcheck'),q=document.getElementById('mq'),ans=document.getElementById('mans'),err=document.getElementById('merr'),rev=document.getElementById('mreveal'),addr=document.getElementById('maddr'),cp=document.getElementById('mcopy'),tt=document.getElementById('toast'),x=0,y=0,ok=false;
 function newQ(){x=2+Math.floor(Math.random()*7);y=2+Math.floor(Math.random()*7);q.textContent='What is '+x+' + '+y+'?';ans.value=''}
 sm.onclick=function(){var open=box.hidden;box.hidden=!open;sm.setAttribute('aria-expanded',open);if(open&&!ok){newQ();ans.focus()}};
 f.onsubmit=function(e){e.preventDefault();if(parseInt(ans.value,10)===x+y){ok=true;err.textContent='';f.hidden=true;addr.textContent=atob("aXFyYXIuaC5yaXp2aStwb3J0Zm9saW9AZ21haWwuY29t");rev.hidden=false;cp.focus()}else{err.textContent='Not quite. Try again.';newQ();ans.focus()}};
 cp.onclick=function(){var t=addr.textContent;function say(m){tt.textContent=m;tt.classList.add('on');setTimeout(function(){tt.classList.remove('on')},2500)}try{navigator.clipboard.writeText(t).then(function(){say('Email copied')},function(){say('Copy blocked. Select the address and press Ctrl+C.')})}catch(e){say('Copy blocked. Select the address and press Ctrl+C.')}};
})();
/* Theme, shared with the portfolio (same key, same address). Written by shell.py. */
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
/* A small button back to the top, shown once the bottom of the page is reached; the same as the portfolio's. */
document.addEventListener('DOMContentLoaded', function () {
  var footer = document.querySelector('footer.site'), main = document.getElementById('main'), last = document.getElementById('theme');
  if (!footer || !main || !last) return;
  var b = document.createElement('button');
  b.type = 'button';
  b.className = 'totop';
  b.setAttribute('aria-label', 'Back to top');
  b.innerHTML = '<span aria-hidden="true">\\u2191</span> Top';
  document.body.insertBefore(b, footer);
  function check() {
    var page = document.documentElement;
    var on = scrollY > 0 && innerHeight + scrollY >= page.scrollHeight - 6;
    b.style.bottom = footer.offsetHeight - parseFloat(getComputedStyle(footer).paddingTop) + 8 + 'px';
    b.style.right = page.clientWidth - last.getBoundingClientRect().right + 'px';
    b.classList.toggle('on', on);
  }
  b.addEventListener('click', function () {
    main.setAttribute('tabindex', '-1');
    main.focus({ preventScroll: true });
    scrollTo({ top: 0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
  });
  addEventListener('scroll', check, { passive: true });
  addEventListener('resize', check);
  if (window.ResizeObserver) new ResizeObserver(check).observe(document.body);
  check();
});
"""
