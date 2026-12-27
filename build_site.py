#!/usr/bin/env python3
"""Builds everything the page needs in site/.

Run the checks first (python check.py <db> --json output/checks_problem.json, and the same for the
fixed database), then:

    python build_site.py

It does two things:
  1. rebuilds output/view_model.json through view_model.py and copies it next to site/index.html
  2. turns the five sops/*.md runbooks into one page, site/sops/index.html (plain HTML, no libraries).
     Each runbook is an <article id="sop-<slug>">. The sidebar and a #sop-<slug> link choose which one shows,
     so the Proof panel on the dashboard can link straight to one.

The dashboard, site/index.html, is plain HTML, CSS and JavaScript that fetches view_model.json.
"""
import html
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
site = root / "site"


def tokens():
    """The colour and font variables of the dashboard, copied from site/index.html so the two cannot drift."""
    text = (site / "index.html").read_text(encoding="utf-8")
    return "\n".join(m.group(0) for m in re.finditer(r"^:root(?:\[data-theme=\"dark\"\])?\{.*\}$", text, re.M))


SUN = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'
MOON = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>'
INFO = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></svg>'

CSS = """
@font-face{font-family:"Roboto";font-style:normal;font-weight:100 900;font-display:swap;src:url(../fonts/roboto.woff2) format("woff2")}
__TOKENS__
*{box-sizing:border-box}
html{scroll-padding-top:calc(var(--hh) + 16px)}
body,button,code,pre{font-family:var(--font)}
body{margin:0;background:var(--bg);color:var(--text);font-size:15px;line-height:1.5}
:focus-visible{outline:3px solid var(--focus);outline-offset:2px;border-radius:6px}
a{color:inherit}
.col{width:100%;max-width:1280px;margin:0 auto;padding:0 24px}
@media(max-width:480px){.col{padding:0 16px}}
.bar{position:sticky;top:0;z-index:50;height:var(--hh);background:var(--bg);border-bottom:1px solid var(--line)}
.bar .col{height:100%;display:flex;align-items:center;gap:12px}
.brand{margin:0 auto 0 0;display:flex;align-items:baseline;gap:8px;font-size:15px;line-height:1.2;white-space:nowrap;min-width:0}
.brand a{text-decoration:none;color:var(--text-2)}.brand a:hover{color:var(--text)}
.brand .first{font-weight:600;color:var(--text)}
.brand .sep{color:var(--text-3);font-weight:300}.brand .here{font-weight:600;color:var(--text);overflow:hidden;text-overflow:ellipsis}
.util{display:flex;align-items:center;gap:8px;flex:none}
.tool{display:inline-flex;align-items:center;justify-content:center;gap:8px;border:1px solid var(--line-2);background:var(--card);color:var(--text);font:inherit;font-size:14px;height:36px;min-width:36px;padding:0 12px;border-radius:8px;cursor:pointer;text-decoration:none}
.tool.sq{padding:0;width:36px}.tool:hover{background:var(--surface-2)}
@media(max-width:560px){.tool .lbl{display:none}.tool{padding:0;width:36px}.hide-sm{display:none}}
.shell{display:grid;grid-template-columns:minmax(0,1fr);gap:20px;padding:20px 0 56px}
@media(min-width:900px){.shell{grid-template-columns:230px minmax(0,1fr);gap:40px}}
/* sidebar */
.side{font-size:14.5px}
@media(min-width:900px){.side{position:sticky;top:calc(var(--hh) + 20px);align-self:start}}
.side .dash{display:inline-flex;align-items:center;gap:6px;color:var(--text-2);text-decoration:none;font-weight:500;padding:4px 0 10px}
.side .dash:hover{color:var(--text)}
.side h2{font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--text-3);font-weight:600;margin:6px 0 4px;padding-top:10px;border-top:1px solid var(--line)}
.side ul{list-style:none;margin:0;padding:0}
.side li a{display:grid;grid-template-columns:18px 1fr;gap:6px;padding:5px 0;line-height:1.3;color:var(--text-2);text-decoration:none}
.side li a b{font-weight:500;color:var(--text-3);font-variant-numeric:tabular-nums}
.side li a:hover{color:var(--text)}
.side li a span{text-wrap:balance}
.side li a[aria-current=true]{color:var(--accent);font-weight:700}.side li a[aria-current=true] b{color:var(--accent)}
@media(max-width:899px){.side ul{display:flex;flex-wrap:wrap;gap:2px 18px}.side li a{grid-template-columns:auto auto}}
/* runbook */
.sop[hidden]{display:none}
.sophead h1{font-size:28px;line-height:1.2;margin:0 0 6px;font-weight:700}
@media(max-width:480px){.sophead h1{font-size:24px}}
.sophead p.sum{margin:0;color:var(--text-2);font-size:16px}
.chips{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin:12px 0 0}
.pl{display:inline-flex;align-items:center;gap:6px;font-size:13px;font-weight:500;border-radius:999px;padding:2px 10px;border:1px solid var(--line);color:var(--text-3);white-space:nowrap}
.pl.prov{background:var(--surface-2)}
.pl.delta b{font-weight:600}.pl.delta .r{color:var(--fail)}.pl.delta .g{color:var(--pass)}
.pl.delta{background:var(--surface-2)}
.pl.delta .arrow{color:var(--text);font-weight:700;font-size:15px;line-height:1;padding:0 3px}
.meta{display:grid;grid-template-columns:repeat(4,minmax(0,auto));justify-content:start;margin:16px 0 0;border:1px solid var(--line);border-radius:var(--r);overflow:hidden}
.meta div{padding:9px 16px;border-left:1px solid var(--line);min-width:0;display:flex;flex-direction:column;justify-content:flex-start;gap:2px}
.meta div:first-child{border-left:0}
.meta dt{font-size:12px;color:var(--text-3);margin:0}
.meta dd{margin:0;font-weight:500;font-size:14.5px;line-height:22px}
.meta code{font-size:13px;line-height:1.3;display:inline-block;vertical-align:middle}
@media(max-width:899px){.meta{grid-template-columns:repeat(2,minmax(0,1fr))}.meta div:nth-child(3){grid-column:1/-1;border-left:0}.meta div:nth-child(4){grid-column:1/-1;border-left:0}.meta div:nth-child(n+3){border-top:1px solid var(--line)}.meta code{overflow-wrap:anywhere}}
.sop h2{font-size:15px;font-weight:600;margin:0 0 8px;color:var(--text)}
.sop section{padding:16px 0 14px;border-top:1px solid var(--line);margin-top:16px}
.sop section p,.sop section li{color:var(--text-2);font-size:15px;line-height:1.6;margin:0 0 6px}
.split{display:grid;grid-template-columns:minmax(0,1fr);gap:0}
@media(min-width:760px){.split{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}.split>div+div{border-left:1px solid var(--line);padding-left:24px;margin-left:24px}}
@media(max-width:759px){.split>div+div{border-top:1px solid var(--line);margin-top:14px;padding-top:14px}}
.split section,.foot section{padding:0;border:0;margin:0}
.checklist{list-style:none;margin:0;padding:0}
.checklist li{display:flex;gap:10px}
.checklist li::before{content:"";flex:none;width:6px;height:6px;margin:10px 7px 0 5px;border-radius:50%;background:var(--text-3)}
.steps{list-style:none;margin:0;padding:0;counter-reset:s}
.steps li{counter-increment:s;display:flex;align-items:flex-start;gap:12px;margin:0 0 8px}
.steps li>span{flex:1;min-width:0}
.steps li::before{content:counter(s);flex:none;width:22px;height:22px;border-radius:50%;background:var(--surface-2);border:1px solid var(--line);color:var(--text-2);font-size:12.5px;font-weight:600;display:inline-flex;align-items:center;justify-content:center;margin-top:2px}
.sop ul.plain{margin:0;padding-left:20px}.sop ul.plain li::marker{color:var(--text-3)}
.foot{display:grid;grid-template-columns:minmax(0,1fr);gap:14px;border-top:1px solid var(--line);padding-top:18px;margin-top:18px}
@media(min-width:760px){.foot{grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:24px}.foot>div+div{border-left:1px solid var(--line);padding-left:24px}}
code.chk{font-family:Consolas,"Cascadia Mono","SF Mono",Menlo,monospace;font-size:.9em;font-weight:500;background:var(--surface-2);border:1px solid var(--line);border-radius:6px;padding:1px 6px}
.term{border:1px solid #3c3c3c;border-radius:10px;overflow:hidden;background:#1e1e1e;margin:8px 0 10px}
.termbar{display:flex;align-items:center;gap:6px;background:#252526;border-bottom:1px solid #3c3c3c;padding:6px 8px 6px 12px;color:#9da0a6;font-size:13px}
.termbar i{width:10px;height:10px;border-radius:50%;flex:none}
.termbar i:nth-child(1){background:#ff5f57}.termbar i:nth-child(2){background:#febc2e}.termbar i:nth-child(3){background:#28c840}
.termbar span{margin-left:8px;flex:1;font-family:Consolas,"Cascadia Mono",Menlo,monospace}
pre.cmd{margin:0;padding:12px 14px;font-family:Consolas,"Cascadia Mono","SF Mono",Menlo,monospace;font-size:14px;line-height:1.6;color:#d4d4d4;white-space:pre-wrap;overflow-wrap:anywhere;background:#1e1e1e}
pre.cmd .ex{color:#9da0a6;user-select:none}pre.cmd .pr{color:#6a9955;user-select:none}pre.cmd .py{color:#4ec9b0}pre.cmd .fn{color:#dcdcaa}pre.cmd .st{color:#ce9178}
.copy{flex:none;border:1px solid #4a4a4a;background:#2d2d2d;color:#d4d4d4;border-radius:6px;font:inherit;font-size:13px;padding:3px 12px;cursor:pointer}
.copy:hover{background:#3a3a3a}
.foot a{color:var(--accent);text-underline-offset:3px}
footer.note{color:var(--text-3);font-size:13.5px;padding:28px 0 40px}
/* About drawer, same as the dashboard */
.ov{position:fixed;inset:0;background:var(--overlay);z-index:60}
.drawer{position:fixed;top:0;right:0;bottom:0;width:min(440px,100%);background:var(--card);border-left:1px solid var(--line);z-index:70;display:flex;flex-direction:column}
.dhead{display:flex;align-items:center;justify-content:space-between;padding:12px 20px;border-bottom:1px solid var(--line);min-height:var(--hh)}
.dhead h2{margin:0;font-size:18px;font-weight:600}
.dbody{padding:4px 20px 28px;overflow:auto}
.dbody p,.dbody li{font-size:15px;color:var(--text-2);margin:12px 0 0}
.dbody ul{padding-left:20px;margin:0}.dbody b{color:var(--text)}
[hidden]{display:none!important}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
"""

SCRIPT = """
(function(){
var SUN='__SUN__',MOON='__MOON__';
var $=function(s){return document.querySelector(s)};
var b=$('#theme');
function setTheme(t,save){document.documentElement.dataset.theme=t;var to=t==='dark'?'light':'dark';b.innerHTML=t==='dark'?SUN:MOON;b.setAttribute('aria-label','Switch to '+to+' theme');b.title='Switch to '+to+' theme';if(save)try{localStorage.setItem('ar-theme',t)}catch(e){}}
var saved=null;try{saved=localStorage.getItem('ar-theme')}catch(e){}
var h=(location.hash||'').replace('#','').split('&');
setTheme(h.indexOf('light')>-1?'light':h.indexOf('dark')>-1?'dark':saved||(matchMedia('(prefers-color-scheme: light)').matches?'light':'dark'),false);
b.onclick=function(){setTheme(document.documentElement.dataset.theme==='dark'?'light':'dark',true)};
// choose which runbook shows from #sop-<slug>
var arts=[].slice.call(document.querySelectorAll('article.sop')),links=[].slice.call(document.querySelectorAll('.side li a'));
function pick(scroll){
  var id=(location.hash.match(/sop-[a-z0-9-]+/)||[arts[0].id])[0];
  if(!arts.some(function(a){return a.id===id}))id=arts[0].id;
  arts.forEach(function(a){a.hidden=a.id!==id});
  links.forEach(function(l){if(l.getAttribute('href')==='#'+id)l.setAttribute('aria-current','true');else l.removeAttribute('aria-current')});
  document.title=$('#'+id+' h1').textContent+' · SOPs · Applecroft';
  if(scroll)window.scrollTo(0,0);
}
window.addEventListener('hashchange',function(){pick(true)});pick(false);
// copy buttons
[].forEach.call(document.querySelectorAll('.copy'),function(c){c.onclick=function(){var t=c.dataset.cmd;
 function say(m){c.textContent=m;setTimeout(function(){c.textContent='Copy'},1500)}
 function old(){var a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();var ok=false;try{ok=document.execCommand('copy')}catch(e){}document.body.removeChild(a);say(ok?'Copied \\u2713':'Copy failed')}
 if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(t).then(function(){say('Copied \\u2713')},old);else old()}});
// About drawer
var last;
function openD(){last=document.activeElement;$('#ov').hidden=false;$('#drawer').hidden=false;$('#dclose').focus()}
function closeD(){$('#ov').hidden=true;$('#drawer').hidden=true;if(last)last.focus()}
$('#aboutBtn').onclick=openD;$('#dclose').onclick=closeD;$('#ov').onclick=closeD;
document.addEventListener('keydown',function(e){if($('#drawer').hidden)return;if(e.key==='Escape'){closeD();return}
 if(e.key==='Tab'){var f=$('#drawer').querySelectorAll('button,a[href]');var a=f[0],z=f[f.length-1];if(e.shiftKey&&document.activeElement===a){e.preventDefault();z.focus()}else if(!e.shiftKey&&document.activeElement===z){e.preventDefault();a.focus()}}});
})();
""".replace("__SUN__", SUN.replace("'", "\\'")).replace("__MOON__", MOON.replace("'", "\\'"))

PAGE = """<!DOCTYPE html>
<html lang="en-CA" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SOPs · Applecroft</title>
<style>{css}</style>
</head>
<body>
<header class="bar"><div class="col">
 <p class="brand"><a class="first" href="https://iqrar-rizvi.github.io/">Iqrar Rizvi</a><span class="sep hide-sm" aria-hidden="true">/</span><a class="hide-sm" href="https://iqrar-rizvi.github.io/workbench/">Workbench</a><span class="sep" aria-hidden="true">/</span><a href="../index.html">Applecroft</a><span class="sep" aria-hidden="true">/</span><span class="here" aria-current="page">SOPs</span></p>
 <div class="util"><a class="tool sq" id="gh" href="https://github.com/iqrar-rizvi/applecroft" target="_blank" rel="noopener" aria-label="Code, data and tests on GitHub (opens in a new tab)" title="Code, data and tests on GitHub"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 19c-4.3 1.4-4.3-2.5-6-3m12 5v-3.5c0-1 .1-1.4-.5-2 2.8-.3 5.5-1.4 5.5-6a4.6 4.6 0 00-1.3-3.2 4.2 4.2 0 00-.1-3.2s-1.1-.3-3.5 1.3a12.3 12.3 0 00-6.2 0C6.5 2.8 5.4 3.1 5.4 3.1a4.2 4.2 0 00-.1 3.2A4.6 4.6 0 004 9.5c0 4.6 2.7 5.7 5.5 6-.6.6-.6 1.2-.5 2V21"/></svg></a><button class="tool sq" id="theme" aria-label="Switch to light theme"></button>
 <button class="tool" id="aboutBtn" aria-haspopup="dialog" aria-controls="drawer">{info}<span class="lbl">About</span></button></div>
</div></header>
<div class="col">
<div class="shell">
<nav class="side" aria-label="SOP notes">
 <a class="dash" href="../index.html"><span aria-hidden="true">\u2190</span> Dashboard</a>
 <h2>Five seeded faults</h2>
 <ul>
{nav}
 </ul>
</nav>
<main>
<noscript><p>All five runbooks are shown below. Turn on JavaScript to see one at a time.</p></noscript>
{articles}
<footer class="note">Sample company with generated records, made for a portfolio. Causes and workflows are illustrative.</footer>
</main>
</div>
</div>
<div class="ov" id="ov" hidden></div>
<aside class="drawer" id="drawer" role="dialog" aria-modal="true" aria-labelledby="dtitle" hidden>
 <div class="dhead"><h2 id="dtitle">About the SOPs</h2><button class="tool" id="dclose" aria-label="Close About"><span class="lbl">Close</span><span aria-hidden="true">\u2715</span></button></div>
 <div class="dbody">
  <p>Each seeded fault has one short runbook: who does it, when, the steps, and the check that proves it worked.</p>
  <ul>
   <li><b>Illustrative:</b> the workflows and causes show how a team would work, not verified findings.</li>
   <li><b>Provable:</b> every runbook names a check you can run yourself. The raw and after-cleanup counts come from those checks.</li>
   <li><b>Sample data:</b> one fictional company and one year, with the faults seeded on purpose.</li>
  </ul>
 </div>
</aside>
<script>{script}</script>
</body>
</html>
"""


def inline(text):
    text = html.escape(text, quote=False)
    text = re.sub(r"`([^`]+)`", r'<code class="chk">\1</code>', text)
    return re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)


def terminal(code, expected=None):
    """A VS Code style terminal window, with the command coloured and a Copy button."""
    out = []
    for line in code.splitlines():
        esc = html.escape(line)
        esc = re.sub(r"^python ", '<span class="py">python</span> ', esc)
        esc = re.sub(r"(check\.py)", r'<span class="fn">\1</span>', esc)
        esc = re.sub(r"(&lt;[a-z ]+&gt;)", r'<span class="st">\1</span>', esc)
        out.append('<span class="pr">$ </span>' + esc)
    if expected:
        out.append('<span class="ex"># Expected: ' + html.escape(expected) + '</span>')
    cmd = html.escape(code.strip(), quote=True)
    return (f'<div class="term"><div class="termbar"><i></i><i></i><i></i><span>Terminal</span>'
            f'<button class="copy" data-cmd="{cmd}">Copy</button></div><pre class="cmd">' + "\n".join(out) + "</pre></div>")


def blocks(lines, list_class, expected=None):
    """Paragraphs, lists and code blocks (the small part of Markdown the SOP notes use)."""
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            out.append(terminal("\n".join(lines[i + 1:j]), expected))
            i = j + 1
        elif re.match(r"(\d+\.|-) ", line):
            numbered = line[0].isdigit()
            items = []
            while i < len(lines) and re.match(r"(\d+\.|-) ", lines[i]):
                items.append("<li><span>" + inline(re.sub(r"^(\d+\.|-) ", "", lines[i])) + "</span></li>")
                i += 1
            tag = "ol" if numbered else "ul"
            out.append(f'<{tag} class="{"steps" if numbered else list_class}">' + "".join(items) + f"</{tag}>")
        elif line.strip():
            out.append("<p>" + inline(line) + "</p>")
            i += 1
        else:
            i += 1
    return "\n".join(out)


def parse(md):
    lines = md.splitlines()
    title = lines[0].lstrip("# ").strip()
    head, sections, cur = [], {}, None
    for line in lines[1:]:
        if line.startswith("## "):
            cur = line[3:].strip().lower()
            sections[cur] = []
        elif cur is None:
            head.append(line)
        else:
            sections[cur].append(line)
    htext = "\n".join(head)
    fault = re.search(r"\*\*Fault (\d): ([^.*]+)\.\*\*\s*(.*)", htext)
    meta = re.search(r"\*\*Owner:\*\* ([^.]+)\. \*\*When:\*\* ([^\n]+?)\.?\s*$", htext, re.M)
    return title, sections, fault, meta


def article(stem, md, found, faults):
    title, sec, fault, meta = parse(md)
    check = re.search(r"`([a-z0-9_]+)`", md).group(1)
    anomaly, _, cause = fault.group(3).partition(". ")
    words = len(re.sub(r"[#*`]", "", md).split())
    minutes = max(1, round(words / 200))
    before, after = found
    owner = html.escape(meta.group(1))
    short = re.split(r"[,;]", meta.group(2))[0].strip()
    cadence = html.escape(short[:1].upper() + short[1:])

    def part(name, css="plain", expected=None):
        return blocks(sec[name], css, expected)

    def related():
        # "Fault 1, Revenue leak" becomes a link to that runbook on this page.
        def link(m):
            no = int(m.group(1))
            return f'<a href="#sop-{faults[no]}">{m.group(0)}</a>' if no in faults else m.group(0)
        text = re.sub(r"Fault (\d), [^:<]+", link, part("related"))
        unknown = [n for n in re.findall(r"Fault (\d)", re.sub(r"<a [^>]*>.*?</a>", "", text)) if int(n) not in faults]
        assert not unknown, f"{stem}: Related names Fault {unknown[0]}, which has no runbook"
        return text

    return f"""<article class="sop" id="sop-{stem}">
<div class="sophead"><h1>{html.escape(title)}</h1>
<p class="sum">{inline(anomaly)}.</p>
<div class="chips"><span class="pl prov">Sample workflow</span>
<span class="pl delta" title="Failing records in the raw data, and after cleanup"><span class="sr">Raw records: </span><b class="r">{before} found</b> <span class="arrow" aria-hidden="true">\u2192</span> <b class="g">{after} after cleanup</b></span></div></div>
<dl class="meta"><div><dt>Owner</dt><dd>{owner}</dd></div><div><dt>Cadence</dt><dd>{cadence}</dd></div><div><dt>Check code</dt><dd><code class="chk">{check}</code></dd></div><div><dt>Read time</dt><dd>About {minutes} minute{"s" if minutes != 1 else ""}</dd></div></dl>
<section><div class="split"><div><h2>Problem</h2><p>{inline(cause)}</p></div><div><h2>Purpose</h2>{part("purpose")}</div></div></section>
<section><h2>Before you start</h2>{part("before you start", "checklist")}</section>
<section><h2>Steps</h2>{part("steps")}</section>
<section><h2>How to know it worked</h2>{part("how to know it worked", expected=f"{check} == 0 -> PASSED")}</section>
<div class="foot"><div><h2>Escalation &amp; exceptions</h2>{part("escalation & exceptions")}</div><div><h2>Related</h2>{related()}</div></div>
</article>"""


def build_sops():
    target = site / "sops"
    target.mkdir(exist_ok=True)
    for old in target.glob("*.html"):
        old.unlink()
    model = json.loads((site / "view_model.json").read_text(encoding="utf-8"))
    counts = {c["check_name"]: (c["before"]["count"], c["after"]["count"]) for c in model["checks"]}
    items = []
    for md in (root / "sops").glob("*.md"):
        text = md.read_text(encoding="utf-8")
        title, _, fault, _ = parse(text)
        check = re.search(r"`([a-z0-9_]+)`", text).group(1)
        items.append((int(fault.group(1)), md.stem, title, text, counts[check]))
    items.sort()
    nav = "\n".join(f'  <li><a href="#sop-{stem}"><b>{no}</b><span>{html.escape(title)}</span></a></li>' for no, stem, title, _, _ in items)
    faults = {no: stem for no, stem, _, _, _ in items}
    articles = "\n".join(article(stem, text, found, faults) for _, stem, _, text, found in items)
    page = PAGE.format(css=CSS.replace("__TOKENS__", tokens()), script=SCRIPT, nav=nav, articles=articles, info=INFO)
    (target / "index.html").write_text(page, encoding="utf-8")
    return len(items)


subprocess.run([sys.executable, "-I", str(root / "view_model.py")], check=True, cwd=root, stdout=subprocess.DEVNULL)
shutil.copyfile(root / "output" / "view_model.json", site / "view_model.json")
print("wrote", site / "view_model.json")
print("wrote", build_sops(), "SOP runbooks in", site / "sops" / "index.html")
