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
sys.path.insert(0, str(root))  # the tests run this with -I, which leaves the script folder off the path
import renewals  # noqa: E402
import shell  # noqa: E402
site = root / "site"


def tokens():
    """The colour and font variables of the dashboard, copied from site/index.html so the two cannot drift."""
    text = (site / "index.html").read_text(encoding="utf-8")
    return "\n".join(m.group(0) for m in re.finditer(r"^:root(?:\[data-theme=\"dark\"\])?\{.*\}$", text, re.M))



CSS = """
@font-face{font-family:"Roboto";font-style:normal;font-weight:100 900;font-display:swap;src:url(../fonts/roboto.woff2) format("woff2")}
__TOKENS__
*{box-sizing:border-box}
html{scroll-padding-top:calc(var(--hh) + 16px)}
body,button,code,pre{font-family:var(--font)}
body{margin:0;background:var(--bg);color:var(--text);font-size:15px;line-height:1.5}
:focus-visible{outline:3px solid var(--focus);outline-offset:2px;border-radius:6px}
a{color:inherit}
.tool{display:inline-flex;align-items:center;justify-content:center;gap:8px;border:1px solid var(--line-2);background:var(--card);color:var(--text);font:inherit;font-size:14px;height:36px;min-width:36px;padding:0 12px;border-radius:8px;cursor:pointer;text-decoration:none}
.tool.sq{padding:0;width:36px}.tool:hover{background:var(--surface-2)}
@media(max-width:560px){.tool .lbl{display:none}.tool{padding:0;width:36px}}
/* the five runbooks as one row of numbered pills; on a phone the row scrolls sideways */
.side{margin:12px 0 18px}
.side ul{list-style:none;margin:0;padding:2px 0 6px;display:flex;flex-wrap:nowrap;gap:8px;overflow-x:auto;scroll-behavior:smooth;scrollbar-width:thin}
.side li{flex:none}
.side li a{display:inline-flex;align-items:center;gap:6px;height:36px;padding:0 14px;border-radius:999px;border:1px solid var(--line);color:var(--text-2);text-decoration:none;font-size:14.5px;font-weight:500;white-space:nowrap}
.side li a b{font-weight:500;color:var(--text-3);font-variant-numeric:tabular-nums}
.side li a:hover{color:var(--text);background:var(--surface-2)}
.side li a[aria-current=true]{color:var(--accent);font-weight:600;border-color:color-mix(in srgb,var(--accent) 40%,transparent);background:color-mix(in srgb,var(--accent) 10%,transparent)}.side li a[aria-current=true] b{color:var(--accent)}
@media(prefers-reduced-motion:reduce){.side ul{scroll-behavior:auto}}
.step-nav{display:flex;justify-content:space-between;gap:16px;border-top:1px solid var(--line);margin-top:22px;padding-top:14px;font-size:14.5px}
.step-nav a{color:var(--text-2);text-decoration:none;max-width:48%}.step-nav a:hover{color:var(--accent)}
.step-nav .nx{margin-left:auto;text-align:right}
@media(max-width:560px){.step-nav{flex-direction:column}.step-nav a{max-width:none}.step-nav .nx{margin-left:0;text-align:left}}
/* runbook */
.sop[hidden]{display:none}
.sophead h1{font-size:38px;line-height:1.15;margin:0 0 6px;font-weight:700;text-wrap:balance}
@media(max-width:560px){.sophead h1{font-size:30px}}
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
var $=function(s){return document.querySelector(s)};
// choose which runbook shows from #sop-<slug>
var arts=[].slice.call(document.querySelectorAll('article.sop')),links=[].slice.call(document.querySelectorAll('.side li a'));
function pick(scroll){
  var id=(location.hash.match(/sop-[a-z0-9-]+/)||[arts[0].id])[0];
  if(!arts.some(function(a){return a.id===id}))id=arts[0].id;
  arts.forEach(function(a){a.hidden=a.id!==id});
  links.forEach(function(l){if(l.getAttribute('href')==='#'+id){l.setAttribute('aria-current','true');if(l.scrollIntoView)l.scrollIntoView({inline:'nearest',block:'nearest'})}else l.removeAttribute('aria-current')});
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
"""

PAGE = """<!DOCTYPE html>
<html lang="en-CA" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>SOPs \u00b7 Applecroft | Iqrar Rizvi</title>
<meta name="color-scheme" content="dark light">
<style>{css}</style>
<link rel="stylesheet" href="../shell.css">
<script src="../shell.js"></script>
</head>
<body>
<!-- shell:start -->
{shell}
<!-- shell:end -->
<nav class="side" aria-label="Runbooks">
 <ul>
{nav}
 </ul>
</nav>
<main>
<noscript><p>All five runbooks are shown below. Turn on JavaScript to see one at a time.</p></noscript>
{articles}
<footer class="note">Sample company with generated records, made for a portfolio. Causes and workflows are illustrative.</footer>
</main>
{close}
<div class="ov" id="ov" hidden></div>
<aside class="drawer" id="drawer" role="dialog" aria-modal="true" aria-labelledby="dtitle" hidden>
 <div class="dhead"><h2 id="dtitle">About the SOPs</h2><button class="tool" id="dclose" aria-label="Close About"><span class="lbl">Close</span><span aria-hidden="true">\u2715</span></button></div>
 <div class="dbody">
  <p>Each built-in fault has one short runbook: who does it, when, the steps, and the check that proves it worked.</p>
  <ul>
   <li><b>Illustrative:</b> the workflows and causes show how a team would work, not verified findings.</li>
   <li><b>Provable:</b> every runbook names a check you can run yourself. The raw and after-cleanup counts come from those checks.</li>
   <li><b>Sample data:</b> one mock company and one year, with the faults built in on purpose.</li>
  </ul>
 </div>
</aside>
<script>{script}</script>
</body>
</html>
"""


# The short label on each pill. The full title is the tooltip and the accessible name.
SHORT = {1: "Invoice", 2: "Margins", 3: "Overdue", 4: "Time entry", 5: "Close-out"}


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


def article(stem, md, found, faults, prev=None, nxt=None):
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
{steps(prev, nxt)}
</article>"""


def steps(prev, nxt):
    """Previous and next runbook, with their full titles, under the last section."""
    def link(item, cls, text):
        no, stem, title = item
        return f'<a class="{cls}" href="#sop-{stem}">{text.format(no=no, title=html.escape(title))}</a>'
    left = link(prev, "pv", "\u2190 {no} {title}") if prev else ""
    right = link(nxt, "nx", "{no} {title} \u2192") if nxt else ""
    return f'<nav class="step-nav" aria-label="Previous and next runbook">{left}{right}</nav>'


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
    assert {no for no, *_ in items} == set(SHORT), "every runbook needs a short pill label in SHORT"
    nav = "\n".join(f'  <li><a href="#sop-{stem}" title="{html.escape(title)}" aria-label="{no} {html.escape(title)}"><b aria-hidden="true">{no}</b><span aria-hidden="true">{SHORT[no]}</span></a></li>' for no, stem, title, _, _ in items)
    order = [(no, stem, title) for no, stem, title, _, _ in items]
    faults = {no: stem for no, stem, _, _, _ in items}
    articles = "\n".join(article(stem, text, found, faults, order[i - 1] if i else None, order[i + 1] if i + 1 < len(order) else None)
                         for i, (_, stem, _, text, found) in enumerate(items))
    page = PAGE.format(css=CSS.replace("__TOKENS__", tokens()), script=SCRIPT, nav=nav, articles=articles, shell=shell.open_shell("sops"), close=shell.CLOSE_SHELL)
    (target / "index.html").write_text(page, encoding="utf-8")
    return len(items)


REPORTS_CSS = """
.rhead{margin-top:18px}
.rhead h1{font-size:38px;line-height:1.15;margin:0 0 6px;font-weight:700;text-wrap:balance}
.rhead p{margin:0 0 10px;color:var(--text-2);font-size:16px;max-width:70ch}
.rep{border-top:1px solid var(--line);margin-top:26px;padding-top:20px}
.rep h2{font-size:22px;margin:0 0 4px}
.rep .q{margin:0 0 6px;color:var(--text-2)}
.rep .sum{margin:0 0 14px;font-weight:500}
.rep h3{font-size:15px;font-weight:600;margin:18px 0 8px}
.wrap{overflow-x:auto;border:1px solid var(--line);border-radius:10px}
.wrap:focus-visible{outline:3px solid var(--focus)}
table.rt{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}
table.rt th,table.rt td{padding:7px 12px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}
table.rt th{background:var(--surface-2);font-weight:600;white-space:nowrap}
table.rt tr:last-child td{border-bottom:0}
table.rt td.n,table.rt th.n{text-align:right}
.st{display:inline-flex;align-items:center;gap:6px;font-weight:600;white-space:nowrap}
.st.ok{color:var(--ok,#2e7d4f)}.st.bad{color:var(--accent)}
:root[data-theme=dark] .st.ok{color:#5ccf8a}
.more{margin:8px 0 0;color:var(--text-3);font-size:14px}
.more a{color:var(--accent);text-underline-offset:3px}
"""

REPORTS_PAGE = """<!DOCTYPE html>
<html lang="en-CA" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Reports \u00b7 Applecroft | Iqrar Rizvi</title>
<meta name="color-scheme" content="dark light">
<style>{css}</style>
<link rel="stylesheet" href="../shell.css">
<script src="../shell.js"></script>
</head>
<body>
<!-- shell:start -->
{shell}
<!-- shell:end -->
<main>
<div class="rhead"><h1>Report Library</h1>
<p>The first four reports for Applecroft, each tied out to the database: every total in a report is compared with the same total taken straight from the data. Fixed data balances. The problem data shows where the built-in faults reach these reports.</p></div>
{reports}
{checker}
<footer class="note">Sample company with generated records, made for a portfolio. Built with Claude and reviewed by me. Nothing here comes from a real system.</footer>
</main>
{close}
<div class="ov" id="ov" hidden></div>
<aside class="drawer" id="drawer" role="dialog" aria-modal="true" aria-labelledby="dtitle" hidden>
 <div class="dhead"><h2 id="dtitle">About the Reports</h2><button class="tool" id="dclose" aria-label="Close About"><span class="lbl">Close</span><span aria-hidden="true">\u2715</span></button></div>
 <div class="dbody">
  <p>A report library is a set of named reports that anyone can run the same way. Each one here has tie-outs so you can trust the total.</p>
  <ul>
   <li><b>Tie-out:</b> the report total next to the database total. Equal means Balanced; different means Unbalanced.</li>
   <li><b>Fixed and problem data:</b> the same business with and without the five built-in faults.</li>
   <li><b>Run it yourself:</b> <code class="chk">python reports.py data/fixed/applecroft_fixed.sqlite</code></li>
  </ul>
 </div>
</aside>
<script>{script}</script>
</body>
</html>
"""

REPORTS_SCRIPT = """
(function(){
var $=function(s){return document.querySelector(s)};
// copy buttons
[].forEach.call(document.querySelectorAll('.copy'),function(c){c.onclick=function(){var t=c.dataset.cmd;
 function say(m){c.textContent=m;setTimeout(function(){c.textContent='Copy'},1500)}
 function old(){var a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();var ok=false;try{ok=document.execCommand('copy')}catch(e){}document.body.removeChild(a);say(ok?'Copied \\u2713':'Copy failed')}
 if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(t).then(function(){say('Copied \\u2713')},old);else old()}});
var last;
function openD(){last=document.activeElement;$('#ov').hidden=false;$('#drawer').hidden=false;$('#dclose').focus()}
function closeD(){$('#ov').hidden=true;$('#drawer').hidden=true;if(last)last.focus()}
$('#aboutBtn').onclick=openD;$('#dclose').onclick=closeD;$('#ov').onclick=closeD;
document.addEventListener('keydown',function(e){if($('#drawer').hidden)return;if(e.key==='Escape'){closeD();return}
 if(e.key==='Tab'){var f=$('#drawer').querySelectorAll('button,a[href]');var a=f[0],z=f[f.length-1];if(e.shiftKey&&document.activeElement===a){e.preventDefault();z.focus()}else if(!e.shiftKey&&document.activeElement===z){e.preventDefault();a.focus()}}});
})();
"""

SHOW_ROWS = 12


def cell(v, numeric, one_decimal=False):
    if v is None:
        v = ""
    elif isinstance(v, float):
        v = f"{v:,.1f}" if one_decimal else f"{v:,.2f}"
    return f'<td class="n">{html.escape(str(v))}</td>' if numeric else f"<td>{html.escape(str(v))}</td>"


def status(ok):
    return '<span class="st ok"><span aria-hidden="true">\u2713</span> Balanced</span>' if ok else '<span class="st bad"><span aria-hidden="true">\u2717</span> Unbalanced</span>'


def build_reports_page():
    import csv
    target = site / "reports"
    target.mkdir(exist_ok=True)
    fixed = json.loads((root / "output" / "reports_fixed.json").read_text(encoding="utf-8"))
    problem = json.loads((root / "output" / "reports_problem.json").read_text(encoding="utf-8"))
    parts = []
    for rf, rp in zip(fixed["reports"], problem["reports"]):
        with open(target / f"{rf['id']}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(rf["columns"])
            w.writerows(rf["rows"])
        numeric = [all(isinstance(r[i], (int, float)) for r in rf["rows"]) and bool(rf["rows"]) for i in range(len(rf["columns"]))]
        head = "".join(f'<th scope="col"{" class=\"n\"" if numeric[i] else ""}>{html.escape(c)}</th>' for i, c in enumerate(rf["columns"]))
        body = "".join("<tr>" + "".join(cell(v, numeric[i], rf["columns"][i].endswith("(%)")) for i, v in enumerate(r)) + "</tr>" for r in rf["rows"][:SHOW_ROWS])
        def num(x):
            return f"{x:,.2f}" if isinstance(x, float) else f"{x:,}"
        ties = "".join(f'<tr><th scope="row">{html.escape(tf["label"])}</th><td>{num(tf["report"])} vs {num(tf["database"])} {status(tf["ok"])}</td>'
                       f'<td>{num(tp["report"])} vs {num(tp["database"])} {status(tp["ok"])}</td></tr>' for tf, tp in zip(rf["tie_outs"], rp["tie_outs"]))
        extra = ""
        if rf.get("by_reason"):
            extra = ('<h3>By reason</h3><div class="wrap"><table class="rt"><caption class="sr">Discounts by reason</caption><thead><tr><th scope="col">Reason</th><th scope="col" class="n">Discounts</th><th scope="col" class="n">Amount ($)</th></tr></thead><tbody>'
                     + "".join(f'<tr><td>{html.escape(x["reason"])}</td><td class="n">{x["count"]}</td><td class="n">{x["amount"]:,.2f}</td></tr>' for x in rf["by_reason"]) + "</tbody></table></div>")
        parts.append(f"""<section class="rep" id="{rf['id']}" aria-labelledby="h-{rf['id']}">
<h2 id="h-{rf['id']}">{html.escape(rf['title'])}</h2>
<p class="q">{html.escape(rf['question'])}</p>
<p class="sum">{html.escape(rf['summary'])}</p>
<h3>Tie-outs</h3>
<div class="wrap" tabindex="0" role="region" aria-label="Tie-outs for {html.escape(rf['title'])}"><table class="rt"><thead><tr><th scope="col">Check</th><th scope="col">Fixed data: report vs database</th><th scope="col">Problem data: report vs database</th></tr></thead><tbody>{ties}</tbody></table></div>
{extra}
<h3>First {min(SHOW_ROWS, len(rf['rows']))} of {len(rf['rows'])} rows (fixed data)</h3>
<div class="wrap" tabindex="0" role="region" aria-label="Rows of {html.escape(rf['title'])}"><table class="rt"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>
<p class="more"><a href="{rf['id']}.csv" download>Download all {len(rf['rows'])} rows as CSV</a></p>
</section>""")
    import reportcheck
    stale = reportcheck.check(root / "examples" / "unquoted_stale.csv", root / "examples" / "unquoted.sql", root / "data" / "fixed" / "applecroft_fixed.sqlite")
    cmd = "python reportcheck.py examples/unquoted_stale.csv examples/unquoted.sql --db data/fixed/applecroft_fixed.sqlite"
    checker = f"""<section class="rep" id="report-vs-sql" aria-labelledby="h-report-vs-sql">
<h2 id="h-report-vs-sql">Check a Report Against Its SQL</h2>
<p class="q">Someone sends a spreadsheet and says it came from a query. This tool runs the query on the database and shows, line by line, where the two disagree and why.</p>
<p class="sum">The example is the Not Yet Quoted report with four mistakes added by hand: a dropped row, an estimate $50 too high, a name in capitals, and a mock row. The tool finds all four.</p>
{terminal(cmd)}
<div class="wrap" tabindex="0" role="region" aria-label="Result of the check"><pre class="cmd" style="margin:0">{html.escape(reportcheck.render(stale))}</pre></div>
<p class="more">The query is read-only: one SELECT, run on a copy of mock data. Exit code 0 means the report matches, 1 means it does not, 2 means the check could not run.</p>
</section>"""
    page = REPORTS_PAGE.format(css=CSS.replace("__TOKENS__", tokens()) + REPORTS_CSS, script=REPORTS_SCRIPT, reports="\n".join(parts), checker=checker, shell=shell.open_shell("reports"), close=shell.CLOSE_SHELL)
    (target / "index.html").write_text(page, encoding="utf-8")
    return len(parts)


BRIEF_CSS = """
.bf-tog{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0 6px}
.bf-tog button{min-height:44px;padding:0 20px;border-radius:999px;border:1px solid var(--line-2);background:var(--card);color:var(--text);font:inherit;font-weight:600;cursor:pointer}
.bf-tog button[aria-pressed=true]{background:var(--accent);border-color:var(--accent);color:#fff}
:root[data-theme=dark] .bf-tog button[aria-pressed=true]{color:var(--bg)}
.bf-head{margin:14px 0;padding:12px 16px;border:1px solid var(--line);border-radius:12px;background:var(--card);font-weight:600}
.bf-today{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin:0 0 6px;padding:0;list-style:none}
.bf-today li{border:1px solid var(--line);border-radius:12px;padding:12px 16px}
.bf-today .v{display:block;font-size:26px;font-weight:700;font-variant-numeric:tabular-nums}
.bf-today .l{display:block;color:var(--text-2);font-size:14px}
.bf-today .n{display:block;color:var(--text-3);font-size:13.5px}
.bf h2{font-size:20px;margin:26px 0 8px}
ul.bl{list-style:none;margin:0;padding:0;border:1px solid var(--line);border-radius:10px}
ul.bl li{display:grid;grid-template-columns:7.5rem minmax(0,1fr);gap:4px 14px;padding:10px 14px;border-bottom:1px solid var(--line)}
ul.bl li:last-child{border-bottom:0}
ul.bl .lab{font-weight:600}
ul.bl .det{color:var(--text-2);font-size:14.5px;margin:2px 0 0}
ul.bl .src{color:var(--text-3);font-size:13px;margin:2px 0 0}
.bf .kind{font-weight:500;color:var(--text-3);font-size:13px}
@media(max-width:560px){ul.bl li{grid-template-columns:minmax(0,1fr)}}
"""

BRIEF_PAGE = """<!DOCTYPE html>
<html lang="en-CA" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Morning Brief \u00b7 Applecroft | Iqrar Rizvi</title>
<meta name="color-scheme" content="dark light">
<style>{css}</style>
<link rel="stylesheet" href="../shell.css">
<script src="../shell.js"></script>
</head>
<body>
<!-- shell:start -->
{shell}
<!-- shell:end -->
<main class="bf">
<div class="rhead"><h1>Service Manager Morning Brief</h1>
<p>One page for the start of the day. Every line is a check that already exists, shown as Green or Red in words. A data line says the records cannot be trusted. A work line says something needs chasing even though the records are fine.</p></div>
<div class="bf-tog" role="group" aria-label="Which records to show"><button type="button" id="b-fixed" aria-pressed="true">Fixed Data</button><button type="button" id="b-problem" aria-pressed="false">Problem Data</button></div>
{panels}
<footer class="note">Sample company with generated records, made for a portfolio. Built with Claude and reviewed by me. Nothing here comes from a real system.</footer>
</main>
{close}
<div class="ov" id="ov" hidden></div>
<aside class="drawer" id="drawer" role="dialog" aria-modal="true" aria-labelledby="dtitle" hidden>
 <div class="dhead"><h2 id="dtitle">About the Morning Brief</h2><button class="tool" id="dclose" aria-label="Close About"><span class="lbl">Close</span><span aria-hidden="true">\u2715</span></button></div>
 <div class="dbody">
  <p>A manager has two minutes before the first call. The brief answers one question: can I trust today's numbers, and what do I chase?</p>
  <ul>
   <li><b>Green:</b> the count behind the line is zero.</li>
   <li><b>Red:</b> the count is above zero. The line says how many and gives the first example.</li>
   <li><b>Fixed and problem data:</b> the same business with and without the five built-in faults.</li>
   <li><b>Run it yourself:</b> <code class="chk">python brief.py data/fixed/applecroft_fixed.sqlite</code></li>
  </ul>
 </div>
</aside>
<script>{script}</script>
</body>
</html>
"""

BRIEF_SCRIPT = REPORTS_SCRIPT + """
(function(){
var $=function(s){return document.querySelector(s)};
function show(which){['fixed','problem'].forEach(function(k){$('#panel-'+k).hidden=k!==which;$('#b-'+k).setAttribute('aria-pressed',k===which?'true':'false')});
 try{history.replaceState(null,'',which==='problem'?'#problem':'#fixed')}catch(e){}}
$('#b-fixed').onclick=function(){show('fixed')};$('#b-problem').onclick=function(){show('problem')};
function fromHash(){show((location.hash||'')==='#problem'?'problem':'fixed')}
window.addEventListener('hashchange',fromHash);
if((location.hash||'')==='#problem')show('problem');
})();
"""


def build_brief_page():
    target = site / "brief"
    target.mkdir(exist_ok=True)
    panels = []
    for version in ("fixed", "problem"):
        b = json.loads((root / "output" / f"brief_{version}.json").read_text(encoding="utf-8"))
        today = "".join(f'<li><span class="v">{html.escape(t["value"])}</span><span class="l">{html.escape(t["label"])}</span><span class="n">{html.escape(t["note"])}</span></li>' for t in b["today"])
        secs = []
        for s in b["sections"]:
            items = "".join(
                f'<li><span class="st {"ok" if x["status"] == "green" else "bad"}"><span aria-hidden="true">{chr(0x2713) if x["status"] == "green" else chr(0x2717)}</span> {"Green" if x["status"] == "green" else "Red"}</span>'
                f'<div><span class="lab">{html.escape(x["label"])}</span> <span class="kind">({"data" if x["kind"] == "data" else "work"})</span>'
                f'<p class="det">{html.escape(x["detail"])}</p><p class="src">From {html.escape(x["source"])}</p></div></li>'
                for x in b["lines"] if x["section"] == s)
            secs.append(f'<section aria-labelledby="h-{version}-{s.replace(" ", "")}"><h2 id="h-{version}-{s.replace(" ", "")}">{html.escape(s)}</h2><ul class="bl">{items}</ul></section>')
        hide = "" if version == "fixed" else " hidden"
        panels.append(f'<div id="panel-{version}"{hide}><p class="bf-head" role="status">{html.escape(version.capitalize())} data: {html.escape(b["headline"])}</p>'
                      f'<ul class="bf-today" aria-label="Today">{today}</ul>{"".join(secs)}</div>')
    page = BRIEF_PAGE.format(css=CSS.replace("__TOKENS__", tokens()) + REPORTS_CSS + BRIEF_CSS, script=BRIEF_SCRIPT, panels="\n".join(panels), shell=shell.open_shell("brief"), close=shell.CLOSE_SHELL)
    (target / "index.html").write_text(page, encoding="utf-8")
    return len(panels)


RENEW_CSS = """
.rn-ctl{display:flex;flex-wrap:wrap;gap:12px 20px;align-items:end;margin:14px 0}
.rn-ctl label{display:block;font-weight:600;font-size:14.5px;margin:0 0 6px}
.rn-ctl select{min-height:44px;border:1px solid var(--line-2);border-radius:10px;background:var(--bg);color:var(--text);font:inherit;padding:0 12px}
.rn-ctl .only{display:flex;align-items:center;gap:8px;min-height:44px;font-weight:500}
.rn-ctl .only input{width:20px;height:20px}
.rn-figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin:0 0 6px;padding:0;list-style:none}
.rn-figs li{border:1px solid var(--line);border-radius:12px;padding:12px 16px}
.rn-figs .v{display:block;font-size:24px;font-weight:700;font-variant-numeric:tabular-nums}
.rn-figs .l{display:block;color:var(--text-2);font-size:14px}
.rn-count{margin:8px 0;color:var(--text-2);font-size:14.5px}
td.flag{color:var(--accent);font-weight:600;min-width:14rem}
"""

RENEW_PAGE = """<!DOCTYPE html>
<html lang="en-CA" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Contract Renewals \u00b7 Applecroft | Iqrar Rizvi</title>
<meta name="color-scheme" content="dark light">
<style>{css}</style>
<link rel="stylesheet" href="../shell.css">
<script src="../shell.js"></script>
</head>
<body>
<!-- shell:start -->
{shell}
<!-- shell:end -->
<main class="bf">
<div class="rhead"><h1>Contract Renewal Tracker</h1>
<p>Every service contract by the date its renewal must be decided, with who owns it, the revenue not yet secured, and a flag when the renewal date and the billing date disagree. The tie-outs compare the tracker with the database the same way the report library does.</p></div>
<div class="bf-tog" role="group" aria-label="Which records to show"><button type="button" id="b-fixed" aria-pressed="true">Fixed Data</button><button type="button" id="b-problem" aria-pressed="false">Problem Data</button></div>
{panels}
<footer class="note">Sample company with generated records, made for a portfolio. Built with Claude and reviewed by me. Nothing here comes from a real system.</footer>
</main>
{close}
<div class="ov" id="ov" hidden></div>
<aside class="drawer" id="drawer" role="dialog" aria-modal="true" aria-labelledby="dtitle" hidden>
 <div class="dhead"><h2 id="dtitle">About the Renewal Tracker</h2><button class="tool" id="dclose" aria-label="Close About"><span class="lbl">Close</span><span aria-hidden="true">\u2715</span></button></div>
 <div class="dbody">
  <p>Contract renewals are where recurring revenue is won or quietly lost. The tracker keeps the date, the owner and the billing in one place.</p>
  <ul>
   <li><b>At risk:</b> the renewal price of contracts whose renewal is still a sent quote or has not been started.</li>
   <li><b>Billing date differs from renewal date:</b> the renewal says one start, the billing schedule says another. The fixed data has none; the problem data has four, built in on purpose.</li>
   <li><b>Decision date passed, not contacted:</b> a work flag, not a data fault.</li>
   <li><b>Run it yourself:</b> <code class="chk">python renewals.py data/fixed/applecroft_fixed.sqlite</code></li>
  </ul>
 </div>
</aside>
<script>{script}</script>
</body>
</html>
"""

RENEW_SCRIPT = REPORTS_SCRIPT + """
(function(){
var $=function(s){return document.querySelector(s)};
function active(){return $('#panel-fixed').hidden?'problem':'fixed'}
function filter(){
 var k=active(),st=$('#st-'+k).value,only=$('#only-'+k).checked,rows=document.querySelectorAll('#panel-'+k+' tbody tr[data-status]'),n=0;
 [].forEach.call(rows,function(r){var ok=(st==='all'||r.dataset.status===st)&&(!only||r.dataset.flag==='1');r.hidden=!ok;if(ok)n++});
 $('#count-'+k).textContent='Showing '+n+' of '+rows.length+' contracts.';
}
function show(which){['fixed','problem'].forEach(function(k){$('#panel-'+k).hidden=k!==which;$('#b-'+k).setAttribute('aria-pressed',k===which?'true':'false')});
 try{history.replaceState(null,'',which==='problem'?'#problem':'#fixed')}catch(e){}filter()}
function fromHash(){show((location.hash||'')==='#problem'?'problem':'fixed')}
$('#b-fixed').onclick=function(){show('fixed')};$('#b-problem').onclick=function(){show('problem')};
['fixed','problem'].forEach(function(k){$('#st-'+k).onchange=filter;$('#only-'+k).onchange=filter});
window.addEventListener('hashchange',fromHash);
if((location.hash||'')==='#problem')show('problem');else filter();
})();
"""


def build_renewals_page():
    import csv
    target = site / "renewals"
    target.mkdir(exist_ok=True)
    panels = []
    for version in ("fixed", "problem"):
        t = json.loads((root / "output" / f"renewals_{version}.json").read_text(encoding="utf-8"))
        with open(target / f"renewals_{version}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(t["columns"])
            w.writerows(t["rows"])
        figs = [("Contracts", f'{len(t["rows"])}'), ("At risk", f'${t["at_risk"]:,.2f}'), ("Declined", f'${t["lost"]:,.2f}'), ("Flagged rows", f'{t["flagged"]}')]
        figs_html = "".join(f'<li><span class="v">{html.escape(v)}</span><span class="l">{html.escape(k)}</span></li>' for k, v in figs)

        def num(x):
            return f"{x:,.2f}" if isinstance(x, float) else f"{x:,}"
        ties = "".join(f'<tr><th scope="row">{html.escape(x["label"])}</th><td class="n">{num(x["report"])}</td><td class="n">{num(x["database"])}</td><td>{status(x["ok"])}</td></tr>' for x in t["tie_outs"])
        head = "".join(f'<th scope="col"{" class=\"n\"" if "($)" in c else ""}>{html.escape(c)}</th>' for c in t["columns"])
        body = ""
        for r in t["rows"]:
            key = {v: k for k, v in renewals.STATUS_WORDS.items()}[r[7]]
            cells = "".join(cell(v, "($)" in t["columns"][i]) if t["columns"][i] != "Flag" else f'<td class="flag">{html.escape(v)}</td>' for i, v in enumerate(r))
            body += f'<tr data-status="{key}" data-flag="{1 if r[11] else 0}">{cells}</tr>'
        hide = "" if version == "fixed" else " hidden"
        opts = '<option value="all">All Statuses</option>' + "".join(f'<option value="{k}">{v}</option>' for k, v in renewals.STATUS_WORDS.items())
        panels.append(f"""<div id="panel-{version}"{hide}><p class="bf-head" role="status">{html.escape(version.capitalize())} data: {html.escape(t["summary"])}</p>
<ul class="rn-figs" aria-label="Totals">{figs_html}</ul>
<h2 style="font-size:18px;margin:22px 0 8px">Tie-Outs</h2>
<div class="wrap" tabindex="0" role="region" aria-label="Tie-outs, {version} data"><table class="rt"><thead><tr><th scope="col">Check</th><th scope="col" class="n">Tracker</th><th scope="col" class="n">Database</th><th scope="col">Result</th></tr></thead><tbody>{ties}</tbody></table></div>
<h2 style="font-size:18px;margin:22px 0 8px">Contracts by Decision Date</h2>
<div class="rn-ctl"><div><label for="st-{version}">Status</label><select id="st-{version}">{opts}</select></div>
<label class="only"><input type="checkbox" id="only-{version}"> Show only flagged rows</label></div>
<p class="rn-count" id="count-{version}" role="status" aria-live="polite"></p>
<div class="wrap" tabindex="0" role="region" aria-label="Contracts, {version} data"><table class="rt"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>
<p class="more"><a href="renewals_{version}.csv" download>Download all {len(t["rows"])} rows as CSV</a></p></div>""")
    page = RENEW_PAGE.format(css=CSS.replace("__TOKENS__", tokens()) + REPORTS_CSS + BRIEF_CSS + RENEW_CSS, script=RENEW_SCRIPT, panels="\n".join(panels), shell=shell.open_shell("renewals"), close=shell.CLOSE_SHELL)
    (target / "index.html").write_text(page, encoding="utf-8")
    return len(panels)


PF_CSS = """
.pf label{display:block;font-weight:600;font-size:14.5px;margin:0 0 6px}
.pf textarea{width:100%;box-sizing:border-box;min-height:260px;border:1px solid var(--line-2);border-radius:10px;background:var(--bg);color:var(--text);font:13.5px/1.45 ui-monospace,Consolas,monospace;padding:10px 12px;resize:vertical}
.pf select{min-height:44px;border:1px solid var(--line-2);border-radius:10px;background:var(--bg);color:var(--text);font:inherit;padding:0 12px}
.pf .acts{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0}
.pf .btn{min-height:44px;padding:0 20px;border-radius:999px;border:1px solid var(--line-2);background:var(--card);color:var(--text);font:inherit;font-weight:600;cursor:pointer}
.pf .btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}
:root[data-theme=dark] .pf .btn.primary{color:var(--bg)}
.pf .btn:disabled{opacity:.5;cursor:not-allowed}
.pf .hint{margin:4px 0 0;color:var(--text-3);font-size:13.5px}
.pf .summary{margin:14px 0;padding:12px 16px;border:1px solid var(--line);border-radius:12px;background:var(--card);font-weight:600}
.pf .err{margin:14px 0;padding:12px 16px;border:1px solid var(--accent);border-radius:12px;font-weight:600}
.pf-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:16px 20px;margin:16px 0 0}
.pf ul.det{margin:0;padding-left:18px;color:var(--text-2);font-size:14px}
.pf td.res{white-space:nowrap;font-weight:600}
.pf td.res.pass{color:var(--ok,#2e7d4f)}.pf td.res.fail{color:var(--accent)}
:root[data-theme=dark] .pf td.res.pass{color:#5ccf8a}
.pf figure{margin:0 0 16px}
.pf figcaption{font-weight:600;font-size:14.5px;margin:0 0 6px}
.pf pre.sheet{margin:0;background:#fff;color:#14161a;border:1px solid var(--line-2);border-radius:6px;padding:20px 24px;font:13px/1.45 ui-monospace,Consolas,monospace;white-space:pre;overflow-x:auto;min-height:160px}
.pf pre.sheet:focus-visible{outline:3px solid var(--focus)}
"""

PF_PAGE = """<!DOCTYPE html>
<html lang="en-CA" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Print-Form Previewer \u00b7 Applecroft | Iqrar Rizvi</title>
<meta name="color-scheme" content="dark light">
<style>{css}</style>
<link rel="stylesheet" href="../shell.css">
<script src="../shell.js"></script>
<script src="logic.js" defer></script>
</head>
<body>
<!-- shell:start -->
{shell}
<!-- shell:end -->
<main class="pf">
<div class="rhead"><h1>Print-Form Previewer</h1>
<p>Drop in a form template and its sample data, see the page as it would print, and read a checklist of everything that would go wrong on paper: a missing value, a name cut off, a date in the wrong format, totals that do not add up. Everything runs in this page. Nothing is uploaded.</p></div>
<div class="pf-grid">
 <div><label for="tpl">Start from a template</label><select id="tpl"></select><p class="hint">Choosing one fills both boxes below with mock text.</p></div>
</div>
<div class="pf-grid">
 <div><label for="tmpl">Template text</label><textarea id="tmpl" spellcheck="false" aria-describedby="syn"></textarea><p class="hint" id="syn">Placeholders: {{{{name}}}}, {{{{name!}}}} required, {{{{name:20}}}} width, {{{{name:&gt;10}}}} right-aligned, {{{{name|money}}}}, {{{{name|date}}}}, {{{{name|upper}}}}. A line with only {{{{#items}}}} or {{{{/items}}}} repeats the lines between.</p></div>
 <div><label for="data">Sample data (JSON)</label><textarea id="data" spellcheck="false"></textarea><p class="hint">One JSON object. Lists of rows fill a repeated block.</p></div>
</div>
<div class="acts"><button class="btn primary" id="run" type="button">Preview Form</button><button class="btn" id="sample" type="button">Load a Sample</button><button class="btn" id="dl" type="button" disabled>Download Checklist</button></div>
<div id="out" role="status" aria-live="polite"></div>
<footer class="note">Sample company with generated records, made for a portfolio. Built with Claude and reviewed by me. Nothing here comes from a real system.</footer>
</main>
{close}
<div class="ov" id="ov" hidden></div>
<aside class="drawer" id="drawer" role="dialog" aria-modal="true" aria-labelledby="dtitle" hidden>
 <div class="dhead"><h2 id="dtitle">About the Print-Form Previewer</h2><button class="tool" id="dclose" aria-label="Close About"><span class="lbl">Close</span><span aria-hidden="true">\u2715</span></button></div>
 <div class="dbody">
  <p>Forms that look fine on screen fail on paper. This page renders the form the way a printer would, then checks it.</p>
  <ul>
   <li><b>Nine rules:</b> the template reads, every placeholder has data, required fields are filled, nothing is cut off, dates and money are written correctly, totals add up, the form fits one page, and no data is left unused.</li>
   <li><b>Samples:</b> four mock forms. Three carry mistakes added by hand; the checklist finds each one.</li>
   <li><b>Private:</b> nothing is sent anywhere.</li>
  </ul>
 </div>
</aside>
<script>{script}</script>
</body>
</html>
"""

PF_SCRIPT = REPORTS_SCRIPT + """
document.addEventListener('DOMContentLoaded',function(){
var $=function(s){return document.querySelector(s)},P=window.PrintForm,state={result:null,lib:null},si=0;
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
var WORD={pass:'\\u2713 Pass',fail:'\\u2717 Fail',na:'\\u2013 Not Applicable'};
function check(){
  var r=P.run($('#tmpl').value,$('#data').value);state.result=r;$('#dl').disabled=false;
  var h='<p class="summary" id="summary">'+(r.ok?(r.failed?r.failed+' of '+r.rules.length+' rules failed.':'All '+r.rules.length+' rules passed.'):'The form could not be previewed. Fix the first rule below.')+'</p>';
  h+='<h2 style="font-size:18px;margin:18px 0 8px">Checklist</h2><div class="wrap" tabindex="0" role="region" aria-label="Checklist"><table class="rt"><thead><tr><th scope="col">Rule</th><th scope="col">Result</th><th scope="col">What to fix</th></tr></thead><tbody>';
  r.rules.forEach(function(x){h+='<tr data-rule="'+x.id+'"><th scope="row">'+esc(x.label)+'</th><td class="res '+x.status+'">'+WORD[x.status]+'</td><td>'+(x.status==='fail'||x.status==='na'?'<ul class="det">'+x.detail.map(function(d){return '<li>'+esc(d)+'</li>'}).join('')+'</ul>':'')+'</td></tr>'});
  h+='</tbody></table></div>';
  if(r.ok){h+='<h2 style="font-size:18px;margin:22px 0 8px">Preview</h2>';
    r.pages.forEach(function(p,i){h+='<figure><figcaption>Page '+(i+1)+' of '+r.pages.length+'</figcaption><pre class="sheet" tabindex="0" role="region" aria-label="Page '+(i+1)+' of '+r.pages.length+'">'+esc(p.join('\\n'))+'</pre></figure>'})}
  $('#out').innerHTML=h;
}
function setSample(s){$('#tpl').value=s.template;$('#tmpl').value=s.template_text||state.lib.templates[s.template].text;$('#data').value=JSON.stringify(s.data,null,2);check()}
fetch('samples.json').then(function(r){if(!r.ok)throw new Error('samples.json answered '+r.status);return r.json()}).then(function(lib){
  state.lib=lib;var sel=$('#tpl');
  Object.keys(lib.templates).forEach(function(k){var o=document.createElement('option');o.value=k;o.textContent=lib.templates[k].label;sel.appendChild(o)});
  setSample(lib.samples[0]);si=1;
}).catch(function(e){$('#out').innerHTML='<p class="err">The samples could not be loaded ('+esc(e.message)+'). You can still paste a template and data and press Preview Form.</p>'});
$('#tpl').onchange=function(){var k=this.value,clean=state.lib.samples.filter(function(s){return s.template===k&&s.clean})[0];if(clean)setSample(clean);else{$('#tmpl').value=state.lib.templates[k].text;check()}};
$('#run').onclick=check;
$('#sample').onclick=function(){if(!state.lib)return;setSample(state.lib.samples[si%state.lib.samples.length]);si++};
$('#dl').onclick=function(){if(!state.result)return;var b=new Blob([P.toText(state.result)],{type:'text/plain'}),a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='print-form-checklist.txt';document.body.appendChild(a);a.click();document.body.removeChild(a);setTimeout(function(){URL.revokeObjectURL(a.href)},1000)};
});
"""

PF_TEMPLATES = {
    "work_order": ("Work Order Sheet", """APPLECROFT HEATING AND COOLING
Work Order {{wo_id!:10}}                 Opened {{opened_date|date}}
----------------------------------------------------------------
Customer    {{customer!:24}}  {{city:20}}
Equipment   {{equipment:48}}
Technician  {{technician!:24}}
Summary     {{summary:48}}
----------------------------------------------------------------
Description                    Qty      Price
{{#items}}
{{desc:28}} {{qty:>6}} {{price:>10|money}}
{{/items}}
----------------------------------------------------------------
Signature ____________________   Date ____________
"""),
    "invoice": ("Invoice", """APPLECROFT HEATING AND COOLING                          INVOICE
Invoice {{invoice_id!:10}}  Date {{invoice_date|date}}  Due {{due_date|date}}
PO number {{po_number:12}}
----------------------------------------------------------------
Bill to  {{customer!:24}}  {{city:20}}
----------------------------------------------------------------
Description                    Qty      Price
{{#items}}
{{desc:28}} {{qty:>6}} {{price:>10|money}}
{{/items}}
----------------------------------------------------------------
Subtotal {{subtotal:>10|money}}
Tax 13%  {{tax:>10|money}}
Total    {{total:>10|money}}
"""),
    "contract_letter": ("Contract Letter", """APPLECROFT HEATING AND COOLING
Service Contract {{contract_id}}

Dear {{customer!}},

Thank you for choosing the {{plan}} plan. It runs from
{{start_date|date}} to {{end_date|date}} for {{annual_price|money}} a year
and includes {{visits_included}} maintenance visit(s).

Sincerely,
Applecroft Service Team
"""),
}


def build_printform_page():
    import sqlite3
    target = site / "printform"
    target.mkdir(exist_ok=True)
    con = sqlite3.connect(root / "data" / "fixed" / "applecroft_fixed.sqlite")

    def whole(x):
        return int(x) if float(x).is_integer() else x
    wo = con.execute("""SELECT w.wo_id, w.opened_date, cu.name, cu.city, i.item_type || ' (' || i.make || ' ' || i.model || ')', t.name, w.summary
        FROM work_orders w JOIN customers cu ON cu.customer_id = w.customer_id JOIN service_items i ON i.service_item_id = w.service_item_id
        JOIN technicians t ON t.technician_id = w.technician_id WHERE w.wo_id = 'WO00001'""").fetchone()
    items = [{"desc": d, "qty": whole(q), "price": p} for d, q, p in con.execute("SELECT description, quantity, unit_price FROM wo_materials WHERE wo_id = 'WO00001' ORDER BY material_id")]
    items += [{"desc": f"Labour ({whole(h)} hours)", "qty": whole(h), "price": r} for h, r in con.execute("SELECT hours, bill_rate FROM wo_labour WHERE wo_id = 'WO00001' ORDER BY labour_id")]
    inv = con.execute("SELECT invoice_id, invoice_date, due_date, subtotal, tax, total FROM invoices WHERE wo_id = 'WO00001'").fetchone()
    assert abs(sum(r["qty"] * r["price"] for r in items) - inv[3]) < 0.005, "the sample lines must add up to the invoice subtotal"
    con_row = con.execute("SELECT c.contract_id, c.plan, c.start_date, c.end_date, c.annual_price, c.visits_included, cu.name FROM service_contracts c JOIN customers cu ON cu.customer_id = c.customer_id WHERE c.contract_id = 'SC001'").fetchone()
    con.close()
    wo_data = {"wo_id": wo[0], "opened_date": wo[1], "customer": wo[2], "city": wo[3], "equipment": wo[4], "technician": wo[5], "summary": wo[6], "items": items}
    inv_data = {"invoice_id": inv[0], "invoice_date": inv[1], "due_date": inv[2], "po_number": "PO-1001", "customer": wo[2], "city": wo[3], "items": items, "subtotal": inv[3], "tax": inv[4], "total": inv[5]}
    # the three seeded mistakes in the invoice: a due date in another format, a total $5 too high, a name too long for its field; the PO number is left out and a note is added that no field uses
    bad_inv = dict(inv_data, due_date="02/02/2025", total=round(inv[5] + 5, 2), customer="Lakeshore Heights Community Association of Home Owners", internal_note="check with the office before sending")
    del bad_inv["po_number"]
    good_letter = {"contract_id": con_row[0], "customer": con_row[6], "plan": con_row[1], "start_date": con_row[2], "end_date": con_row[3], "annual_price": con_row[4], "visits_included": con_row[5]}
    letter = dict(good_letter, end_date="Dec 31, 2025", annual_price="four hundred and eighty")
    long_wo = dict(wo_data, items=items * 8)
    samples = [
        {"id": "work_order_clean", "template": "work_order", "label": "Work order, nothing wrong", "data": wo_data, "clean": True},
        {"id": "invoice_seeded", "template": "invoice", "label": "Invoice with five built-in mistakes", "data": bad_inv},
        {"id": "letter_seeded", "template": "contract_letter", "label": "Contract letter with four built-in mistakes", "data": letter,
         "template_text": PF_TEMPLATES["contract_letter"][1].replace("{{customer!}}", "{{custmer!}}")},
        {"id": "work_order_long", "template": "work_order", "label": "Work order that spills onto a second page", "data": long_wo},
        {"id": "invoice_clean", "template": "invoice", "label": "Invoice, nothing wrong", "data": inv_data, "clean": True},
        {"id": "letter_clean", "template": "contract_letter", "label": "Contract letter, nothing wrong", "data": good_letter, "clean": True},
    ]
    lib = {"templates": {k: {"label": v[0], "text": v[1]} for k, v in PF_TEMPLATES.items()}, "samples": samples}
    (target / "samples.json").write_text(json.dumps(lib, indent=1) + "\n", encoding="utf-8")
    page = PF_PAGE.format(css=CSS.replace("__TOKENS__", tokens()) + REPORTS_CSS + PF_CSS, script=PF_SCRIPT, shell=shell.open_shell("printform"), close=shell.CLOSE_SHELL)
    (target / "index.html").write_text(page, encoding="utf-8")
    return len(samples)


CROSS_CSS = """
.cc-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px 18px;margin:18px 0 8px}
.cc label,.cc .lab{display:block;font-weight:600;font-size:14.5px;margin:0 0 6px}
.cc input[type=text],.cc select,.cc input[type=number]{width:100%;min-height:44px;border:1px solid var(--line-2);border-radius:10px;background:var(--bg);color:var(--text);font:inherit;padding:0 12px}
.cc input[type=file]{width:100%;min-height:44px;font:inherit;color:var(--text-2)}
.cc .hint{margin:4px 0 0;color:var(--text-3);font-size:13.5px}
.cc .acts{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0}
.cc .btn{min-height:44px;padding:0 20px;border-radius:999px;border:1px solid var(--line-2);background:var(--card);color:var(--text);font:inherit;font-weight:600;cursor:pointer}
.cc .btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}
:root[data-theme=dark] .cc .btn.primary{color:var(--bg)}
.cc .btn:disabled{opacity:.5;cursor:not-allowed}
.cc .btn:hover:not(:disabled){filter:brightness(1.12)}
.cc .summary{margin:14px 0;padding:12px 16px;border:1px solid var(--line);border-radius:12px;background:var(--card);font-weight:600}
.cc .err{margin:14px 0;padding:12px 16px;border:1px solid var(--accent);border-radius:12px;font-weight:600}
.cc .only{display:flex;align-items:center;gap:8px;margin:12px 0;font-weight:500}
.cc .only input{width:20px;height:20px}
.cc td.why{min-width:18rem}
.cc td.pass{color:var(--ok,#2e7d4f);font-weight:600;white-space:nowrap}
:root[data-theme=dark] .cc td.pass{color:#5ccf8a}
.cc td.fail{color:var(--accent);font-weight:600;white-space:nowrap}
"""

CROSS_PAGE = """<!DOCTYPE html>
<html lang="en-CA" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cross-Checker \u00b7 Applecroft | Iqrar Rizvi</title>
<meta name="color-scheme" content="dark light">
<style>{css}</style>
<link rel="stylesheet" href="../shell.css">
<script src="../shell.js"></script>
<script src="logic.js" defer></script>
</head>
<body>
<!-- shell:start -->
{shell}
<!-- shell:end -->
<main class="cc">
<div class="rhead"><h1>Cross-Checker</h1>
<p>Choose a CSV export and see every line marked Pass or Fail against a few plain rules, and whether the file ties out to the totals you expect. Download the failing lines to send back. Everything runs in this page: the file is never uploaded.</p></div>
<div class="cc-grid">
 <div><label for="file">Export file (CSV)</label><input type="file" id="file" accept=".csv,text/csv"><p class="hint">The first row must be the column names.</p></div>
 <div><label for="kind">What is it?</label><select id="kind"></select><p class="hint" id="kindhint">Chosen from the column names when you open a file.</p></div>
</div>
<div class="cc-grid" id="controls" role="group" aria-label="Totals it should tie to"></div>
<div class="acts"><button class="btn primary" id="run" type="button" disabled>Check Lines</button><button class="btn" id="dl" type="button" disabled>Download Red Lines</button><button class="btn" id="sample" type="button">Load a Sample</button></div>
<div id="out" role="status" aria-live="polite"></div>
<footer class="note">Sample company with generated records, made for a portfolio. Built with Claude and reviewed by me. Nothing here comes from a real system.</footer>
</main>
{close}
<div class="ov" id="ov" hidden></div>
<aside class="drawer" id="drawer" role="dialog" aria-modal="true" aria-labelledby="dtitle" hidden>
 <div class="dhead"><h2 id="dtitle">About the Cross-Checker</h2><button class="tool" id="dclose" aria-label="Close About"><span class="lbl">Close</span><span aria-hidden="true">\u2715</span></button></div>
 <div class="dbody">
  <p>A finance or operations person pastes in an export and wants to know quickly which lines to chase.</p>
  <ul>
   <li><b>Rules:</b> three exports are understood (invoices, work orders, service contracts). Each line passes or fails each rule, with the reason.</li>
   <li><b>Totals:</b> type the line count or total you expect; the page says Balanced or Unbalanced.</li>
   <li><b>Private:</b> the file is read in your browser and never sent anywhere.</li>
  </ul>
 </div>
</aside>
<script>{script}</script>
</body>
</html>
"""

CROSS_SCRIPT = REPORTS_SCRIPT + """
document.addEventListener('DOMContentLoaded',function(){
var $=function(s){return document.querySelector(s)},C=window.CrossCheck,state={header:null,body:null,result:null,samples:[]};
var kind=$('#kind');
Object.keys(C.RULESETS).forEach(function(k){var o=document.createElement('option');o.value=k;o.textContent=C.RULESETS[k].label;kind.appendChild(o)});
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function controls(expected){
  var keep=expectedNow();var box=$('#controls');box.textContent='';
  C.RULESETS[kind.value].controls.forEach(function(c){
    var d=document.createElement('div');d.innerHTML='<label for="c-'+c.id+'">Expected: '+esc(c.label)+'</label><input type="text" inputmode="decimal" id="c-'+c.id+'" autocomplete="off"><p class="hint">Leave it blank to skip this total.</p>';
    box.appendChild(d);var v=expected&&expected[c.id]!==undefined?expected[c.id]:keep[c.id];if(v!==undefined)d.querySelector('input').value=v;
  });
}
function expectedNow(){var o={};C.RULESETS[kind.value].controls.forEach(function(c){var i=$('#c-'+c.id);if(i)o[c.id]=i.value});return o}
function load(text,k,expected){
  var rows=C.parseCSV(text);
  if(rows.length<1){state.header=null;state.body=null;state.result=null;$('#run').disabled=true;$('#dl').disabled=true;$('#out').innerHTML='<p class="err">That file is empty.</p>';return}
  state.header=rows[0];state.body=rows.slice(1);
  var d=C.detect(state.header);kind.value=k||d||kind.value;
  $('#kindhint').textContent=d?'Chosen from the column names. Change it if that is wrong.':'The column names did not match a known export, so pick one.';
  controls(expected);$('#run').disabled=false;
  if(k||d)check();else $('#out').innerHTML='<p class="err">Choose what this export is, then press Check Lines.</p>';
}
function check(){
  var r=C.run(kind.value,state.header,state.body,expectedNow());state.result=r;
  if(!r.ok){$('#out').innerHTML='<p class="err">'+esc(r.error)+'</p>';$('#dl').disabled=true;return}
  $('#dl').disabled=r.red===0;
  var h='<p class="summary" id="summary">'+r.lines.length+' lines checked: '+r.green+' Pass, '+r.red+' Fail.</p>';
  h+='<h2 style="font-size:18px;margin:18px 0 8px">Totals it should tie to</h2><div class="wrap"><table class="rt"><thead><tr><th scope="col">Total</th><th scope="col" class="n">Expected</th><th scope="col" class="n">In the file</th><th scope="col">Result</th></tr></thead><tbody>';
  r.controls.forEach(function(c){h+='<tr><th scope="row">'+esc(c.label)+'</th><td class="n">'+(c.note?esc(c.note):c.expected===null?'not entered':c.expected.toLocaleString('en-CA'))+'</td><td class="n">'+c.actual.toLocaleString('en-CA')+'</td><td>'+(c.ok===null?'Not checked':c.ok?'<span class="st ok"><span aria-hidden="true">\u2713</span> Balanced</span>':'<span class="st bad"><span aria-hidden="true">\u2717</span> Unbalanced</span>')+'</td></tr>'});
  h+='</tbody></table></div>';
  h+='<label class="only"><input type="checkbox" id="onlyred"'+(r.red?' checked':'')+'> Show only the lines that fail</label><div id="lines"></div>';
  $('#out').innerHTML=h;$('#onlyred').onchange=lines;lines();
}
function lines(){
  var r=state.result,only=$('#onlyred').checked,list=r.lines.filter(function(l){return !only||l.reasons.length}),shown=list.slice(0,200),uk=C.RULESETS[kind.value].unique,ix=state.header.map(function(h){return h.trim().toLowerCase().replace(/\\s+/g,'_')}).indexOf(uk);
  var h='<div class="wrap" tabindex="0" role="region" aria-label="Checked lines"><table class="rt"><thead><tr><th scope="col" class="n">Line</th><th scope="col">Result</th><th scope="col">'+esc(uk)+'</th><th scope="col">Why</th></tr></thead><tbody>';
  shown.forEach(function(l){var f=l.reasons.length>0;h+='<tr><td class="n">'+l.n+'</td><td class="'+(f?'fail':'pass')+'"><span aria-hidden="true">'+(f?'\u2717':'\u2713')+'</span> '+(f?'Fail':'Pass')+'</td><td>'+esc(l.row[ix])+'</td><td class="why">'+(f?esc(l.reasons.join('; ')):'')+'</td></tr>'});
  h+='</tbody></table></div>';
  if(list.length>shown.length)h+='<p class="more">Showing the first 200 of '+list.length+' lines. The download has every failing line.</p>';
  if(!list.length)h='<p class="more">No lines to show.</p>';
  $('#lines').innerHTML=h;
}
$('#file').onchange=function(){var f=this.files[0];if(!f)return;var rd=new FileReader();rd.onload=function(){var buf=rd.result,text;try{text=new TextDecoder('utf-8',{fatal:true}).decode(buf)}catch(e){text=new TextDecoder('windows-1252').decode(buf)}load(text)};rd.readAsArrayBuffer(f)};
kind.onchange=function(){controls();if(state.header)check()};
$('#run').onclick=check;
$('#dl').onclick=function(){var r=state.result;if(!r||!r.ok)return;var b=new Blob([r.redCSV],{type:'text/csv'}),a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='red-lines.csv';document.body.appendChild(a);a.click();document.body.removeChild(a);setTimeout(function(){URL.revokeObjectURL(a.href)},1000)};
var si=0;
$('#sample').onclick=function(){
  fetch('samples.json').then(function(r){return r.json()}).then(function(list){var s=list[si%list.length];si++;return fetch('samples/'+s.file).then(function(r){return r.text()}).then(function(t){load(t,s.id,s.expected)})});
};
controls();
});
"""


def build_crosscheck_page():
    import csv
    target = site / "crosscheck"
    (target / "samples").mkdir(parents=True, exist_ok=True)

    def read(version, name):
        with open(root / "data" / version / "csv" / f"{name}.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        return rows[0], rows[1:]

    def write(name, header, rows):
        with open(target / "samples" / name, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(header)
            w.writerows(rows)

    samples = []
    # work orders: the problem data, every failing line plus every 40th other line
    h, body = read("problem", "work_orders")
    ix = {c: i for i, c in enumerate(h)}
    bad = lambda r: r[ix["status"]] == "completed" and (r[ix["technician_id"]] == "" or r[ix["service_item_id"]] == "")
    picked = [r for n, r in enumerate(body) if bad(r) or n % 40 == 0]
    write("work_orders_sample.csv", h, picked)
    samples.append({"id": "work_orders", "file": "work_orders_sample.csv", "expected": {"lines": len(picked), "completed": sum(1 for r in picked if r[ix["status"]] == "completed")}})
    # invoices: 40 from the fixed data, three edited by hand (tax, total, due date); the expected total is the original one
    h, body = read("fixed", "invoices")
    ix = {c: i for i, c in enumerate(h)}
    rows = [list(r) for r in body[:40]]
    original = round(sum(float(r[ix["total"]]) for r in rows), 2)
    rows[4][ix["tax"]] = f"{float(rows[4][ix['tax']]) + 5:.2f}"
    rows[11][ix["total"]] = f"{float(rows[11][ix['total']]) + 10:.2f}"
    rows[19][ix["due_date"]] = "2024-12-01"
    write("invoices_sample.csv", h, rows)
    samples.append({"id": "invoices", "file": "invoices_sample.csv", "expected": {"lines": 40, "total": f"{original:.2f}"}})
    # contracts: 30 from the fixed data, two edited (price zero, end before start)
    h, body = read("fixed", "service_contracts")
    ix = {c: i for i, c in enumerate(h)}
    rows = [list(r) for r in body[:30]]
    original = round(sum(float(r[ix["annual_price"]]) for r in rows), 2)
    rows[6][ix["annual_price"]] = "0"
    rows[17][ix["end_date"]] = rows[17][ix["start_date"]]
    write("contracts_sample.csv", h, rows)
    samples.append({"id": "contracts", "file": "contracts_sample.csv", "expected": {"lines": 30, "price": f"{original:.2f}"}})
    (target / "samples.json").write_text(json.dumps(samples, indent=1) + "\n", encoding="utf-8")
    page = CROSS_PAGE.format(css=CSS.replace("__TOKENS__", tokens()) + REPORTS_CSS + CROSS_CSS, script=CROSS_SCRIPT, shell=shell.open_shell("cross"), close=shell.CLOSE_SHELL)
    (target / "index.html").write_text(page, encoding="utf-8")
    return len(samples)


BC_CSS = """
.bc .acts{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0}
.bc .rule{border:1px solid var(--line);border-radius:12px;background:var(--card);margin:0 0 12px;padding:0}
.bc .rule>summary{list-style:none;display:flex;flex-wrap:wrap;align-items:center;gap:10px;min-height:44px;padding:8px 16px;cursor:pointer;font-weight:600}
.bc .rule>summary::-webkit-details-marker{display:none}
.bc .rule>summary .cnt{margin-left:auto;color:var(--text-2);font-weight:500;font-size:14px}
.bc .rule .body{padding:0 16px 14px}
.bc .rule .body p{margin:0 0 8px;color:var(--text-2);font-size:14.5px}
.bc .loaded{margin:12px 0;color:var(--text-2);font-size:14.5px}
.bc td.why{min-width:16rem}
.bc td.val{font-family:ui-monospace,Consolas,monospace;font-size:13.5px;white-space:pre}
.bc .st.na{color:var(--text-3)}
"""

BC_PAGE = """<!DOCTYPE html>
<html lang="en-CA" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Billing Data Checker \\u00b7 Applecroft | Iqrar Rizvi</title>
<meta name="color-scheme" content="dark light">
<style>{css}</style>
<link rel="stylesheet" href="../shell.css">
<script src="../shell.js"></script>
<script src="logic.js" defer></script>
</head>
<body>
<!-- shell:start -->
{shell}
<!-- shell:end -->
<main class="cc bc">
<div class="rhead"><h1>Billing Data Checker</h1>
<p>Choose the exports of a service-billing system and check four plain rules: codes with stray characters, negative quantities, work done outside its contract dates, and lines with no parent. Everything runs in this page: the files are never uploaded.</p></div>
<div class="cc-grid">
 <div><label for="files">Export files (CSV)</label><input type="file" id="files" accept=".csv,text/csv" multiple><p class="hint">Choose one to four files: job materials, job labour, work orders and service contracts. Each one is recognized from its column names. The first row must be the column names.</p></div>
</div>
<div class="acts"><button class="btn primary" id="sample" type="button">Load the Mixed Sample</button><button class="btn" id="clean" type="button">Load the Clean Sample</button><button class="btn" id="dl" type="button" disabled>Download Findings</button></div>
<div id="out" role="status" aria-live="polite"><p class="more">Load a sample, or choose your own files.</p></div>
<footer class="note">Sample company with generated records, made for a portfolio. Built with Claude and reviewed by me. Nothing here comes from a real system.</footer>
</main>
{close}
<div class="ov" id="ov" hidden></div>
<aside class="drawer" id="drawer" role="dialog" aria-modal="true" aria-labelledby="dtitle" hidden>
 <div class="dhead"><h2 id="dtitle">About the Billing Data Checker</h2><button class="tool" id="dclose" aria-label="Close About"><span class="lbl">Close</span><span aria-hidden="true">\\u2715</span></button></div>
 <div class="dbody">
  <p>A data-quality person wants to know, before billing runs, which lines to fix.</p>
  <ul>
   <li><b>Four rules:</b> codes hold only letters, digits and hyphens; quantities and hours are zero or more; completed work and labour fall inside the contract dates; every job line has its work order and every work order its contract.</li>
   <li><b>Samples:</b> the Mixed Sample is a slice of the mock data with nine mistakes added by hand. The Clean Sample is the same slice with none.</li>
   <li><b>On the full mock data:</b> all four rules pass on both the problem and the fixed version, so the checks do not cry wolf.</li>
   <li><b>Private:</b> files are read in your browser and never sent anywhere.</li>
  </ul>
 </div>
</aside>
<script>{script}</script>
</body>
</html>
"""

BC_SCRIPT = REPORTS_SCRIPT + """
document.addEventListener('DOMContentLoaded',function(){
var $=function(s){return document.querySelector(s)},B=window.BillingCheck,state={tables:{},result:null,samples:null};
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function show(visible){return String(visible).replace(/ /g,'\\u2423').replace(/\\u00a0/g,'\\u2423')}
var WORD={pass:'Pass',fail:'Fail',na:'Not Applicable'},MARK={pass:'\\u2713',fail:'\\u2717',na:'\\u2013'};
function render(notes){
  var r=B.run(state.tables);state.result=r;
  var h='<p class="loaded" id="loaded">'+(r.loaded.length?'Loaded: '+r.loaded.map(function(l){return esc(l.label)+' ('+l.rows.toLocaleString('en-CA')+' lines)'}).join(', ')+'.':'Nothing is loaded yet.')+'</p>';
  (notes||[]).forEach(function(n){h+='<p class="err">'+esc(n)+'</p>'});
  h+='<p class="summary" id="summary">'+(r.total?r.total+(r.total===1?' finding':' findings')+' in '+r.rowsChecked.toLocaleString('en-CA')+' lines.':'No findings in '+r.rowsChecked.toLocaleString('en-CA')+' lines.')+'</p>';
  r.rules.forEach(function(x){
    h+='<details class="rule" data-rule="'+x.id+'" data-state="'+x.state+'"'+(x.state==='fail'?' open':'')+'><summary><span class="st '+(x.state==='pass'?'ok':x.state==='fail'?'bad':'na')+'"><span aria-hidden="true">'+MARK[x.state]+'</span> '+WORD[x.state]+'</span><span>'+esc(x.label)+'</span><span class="cnt">'+(x.state==='na'?'':x.findings.length+(x.findings.length===1?' finding':' findings'))+'</span></summary><div class="body">';
    if(x.state==='na')h+='<p>'+esc(x.why)+'</p>';
    else if(!x.findings.length)h+='<p>Nothing found.</p>';
    else{
      h+='<div class="wrap" tabindex="0" role="region" aria-label="'+esc(x.label)+': findings"><table class="rt"><thead><tr><th scope="col">File</th><th scope="col" class="n">Line</th><th scope="col">Column</th><th scope="col">Value</th><th scope="col">Why</th></tr></thead><tbody>';
      x.findings.slice(0,100).forEach(function(f){h+='<tr><td>'+esc(f.table)+'</td><td class="n">'+f.line+'</td><td>'+esc(f.column)+'</td><td class="val">'+esc(show(f.value))+'</td><td class="why">'+esc(f.reason)+'</td></tr>'});
      h+='</tbody></table></div>';
      if(x.findings.length>100)h+='<p class="more">Showing the first 100 of '+x.findings.length+'. The download has every finding.</p>';
    }
    h+='</div></details>';
  });
  $('#out').innerHTML=h;$('#dl').disabled=r.total===0;
}
function readText(f){return new Promise(function(ok){var rd=new FileReader();rd.onload=function(){var buf=rd.result,t;try{t=new TextDecoder('utf-8',{fatal:true}).decode(buf)}catch(e){t=new TextDecoder('windows-1252').decode(buf)}ok(t)};rd.readAsArrayBuffer(f)})}
function add(name,text,notes){
  var rows=B.parseCSV(text);
  if(!rows.length){notes.push(name+' is empty.');return}
  var k=B.detect(rows[0]);
  if(!k){notes.push(name+' was not recognized: its column names match none of the four exports.');return}
  if(state.tables[k]){notes.push(name+' was ignored: a '+B.TABLES[k].label.toLowerCase()+' file is already loaded.');return}
  state.tables[k]={header:rows[0],body:rows.slice(1)};
}
$('#files').onchange=function(){
  var list=[].slice.call(this.files);if(!list.length)return;
  state.tables={};var notes=[];
  Promise.all(list.map(readText)).then(function(texts){texts.forEach(function(t,i){add(list[i].name,t,notes)});render(notes)});
};
var which={sample:'mixed',clean:'clean'};
function sample(id){
  fetch('samples.json').then(function(r){return r.json()}).then(function(list){
    var s=list.filter(function(x){return x.id===id})[0];state.tables={};var notes=[];
    return Promise.all(s.files.map(function(f){return fetch('samples/'+id+'/'+f).then(function(r){if(!r.ok)throw new Error('missing');return r.text()}).then(function(t){add(f,t,notes)})})).then(function(){render(notes)});
  }).catch(function(){render(['The sample could not be loaded.'])});
}
$('#sample').onclick=function(){sample('mixed')};
$('#clean').onclick=function(){sample('clean')};
$('#dl').onclick=function(){var r=state.result;if(!r||!r.total)return;var b=new Blob([r.csv],{type:'text/csv'}),a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='billing-findings.csv';document.body.appendChild(a);a.click();document.body.removeChild(a);setTimeout(function(){URL.revokeObjectURL(a.href)},1000)};
});
"""


def build_billing_page():
    import csv
    import sqlite3
    target = site / "billing-check"
    for kind in ("mixed", "clean"):
        (target / "samples" / kind).mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(root / "data" / "fixed" / "applecroft_fixed.sqlite")
    con.row_factory = sqlite3.Row
    # A slice of the fixed data: 12 jobs under contracts and 6 without, the lines on them, and the contracts they use.
    # Under-contract jobs are taken from the middle of the year so every date sits well inside its contract.
    with_c = [r["wo_id"] for r in con.execute("SELECT wo_id FROM work_orders WHERE status = 'completed' AND contract_id <> '' AND completed_date BETWEEN '2025-03-01' AND '2025-10-31' ORDER BY wo_id LIMIT 12")]
    without = [r["wo_id"] for r in con.execute("SELECT wo_id FROM work_orders WHERE status = 'completed' AND (contract_id IS NULL OR contract_id = '') ORDER BY wo_id LIMIT 6")]
    ids = sorted(with_c + without)
    marks = ",".join("?" * len(ids))

    def table(sql, args):
        cur = con.execute(sql, args)
        return [d[0] for d in cur.description], [list(r) for r in cur.fetchall()]
    wo_h, wo_b = table(f"SELECT wo_id, customer_id, service_item_id, technician_id, contract_id, wo_type, status, opened_date, completed_date, summary FROM work_orders WHERE wo_id IN ({marks}) ORDER BY wo_id", ids)
    cids = sorted({r[wo_h.index("contract_id")] for r in wo_b if r[wo_h.index("contract_id")]})
    mt_h, mt_b = table(f"SELECT * FROM wo_materials WHERE wo_id IN ({marks}) ORDER BY material_id", ids)
    lb_h, lb_b = table(f"SELECT * FROM wo_labour WHERE wo_id IN ({marks}) ORDER BY labour_id", ids)
    ct_h, ct_b = table(f"SELECT * FROM service_contracts WHERE contract_id IN ({','.join('?' * len(cids))}) ORDER BY contract_id", cids)
    con.close()

    def write(kind, name, header, rows):
        with open(target / "samples" / kind / name, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(header)
            w.writerows(rows)
    files = [("wo_materials.csv", mt_h, mt_b), ("wo_labour.csv", lb_h, lb_b), ("work_orders.csv", wo_h, wo_b), ("service_contracts.csv", ct_h, ct_b)]
    for name, h, b in files:
        write("clean", name, h, b)
    # nine mistakes added by hand: three odd codes, two negative numbers, two dates outside a contract, two lines with no parent
    mt = [list(r) for r in mt_b]
    lb = [list(r) for r in lb_b]
    wo = [list(r) for r in wo_b]
    ct = [list(r) for r in ct_b]
    mi, li, wi = {c: i for i, c in enumerate(mt_h)}, {c: i for i, c in enumerate(lb_h)}, {c: i for i, c in enumerate(wo_h)}
    under = [r for r in wo if r[wi["contract_id"]]]
    spare = {r[wi["wo_id"]] for r in under[3:]}                             # jobs left alone, so their labour lines can carry the date and hours mistakes
    lb_spare = [r for r in lb if r[li["wo_id"]] in spare]
    assert len(lb_spare) >= 2, "the sample needs two labour lines on untouched contract jobs"
    mt[2][mi["part_no"]] = mt[2][mi["part_no"]] + " "                      # a space at the end of a part number
    mt[5][mi["part_no"]] = mt[5][mi["part_no"]].replace("-", "#")           # a symbol in a part number
    under[0][wi["wo_id"]] = under[0][wi["wo_id"]] + "\u00a0"               # a non-breaking space after a work order id
    mt[8][mi["quantity"]] = "-1.0"                                          # a negative quantity
    lb_spare[0][li["hours"]] = "-2.5"                                       # negative hours
    under[1][wi["completed_date"]] = "2026-01-15"                           # completed after the contract ended
    lb_spare[1][li["work_date"]] = "2024-11-20"                             # labour before the contract started
    mt[11][mi["wo_id"]] = "WO99999"                                         # a material line with no work order
    under[2][wi["contract_id"]] = "SC999"                                   # a work order under a contract that is not there
    for name, h, b in [("wo_materials.csv", mt_h, mt), ("wo_labour.csv", lb_h, lb), ("work_orders.csv", wo_h, wo), ("service_contracts.csv", ct_h, ct)]:
        write("mixed", name, h, b)
    expected = {"codes": 3, "quantity": 2, "dates": 2, "orphans": 2}
    samples = [{"id": "mixed", "label": "Mixed Sample", "files": [n for n, _, _ in files], "expected": expected, "lines": len(mt) + len(lb) + len(wo) + len(ct)},
               {"id": "clean", "label": "Clean Sample", "files": [n for n, _, _ in files], "expected": {"codes": 0, "quantity": 0, "dates": 0, "orphans": 0}, "lines": len(mt) + len(lb) + len(wo) + len(ct)}]
    (target / "samples.json").write_text(json.dumps(samples, indent=1) + "\n", encoding="utf-8")
    page = BC_PAGE.format(css=CSS.replace("__TOKENS__", tokens()) + REPORTS_CSS + CROSS_CSS + BC_CSS, script=BC_SCRIPT, shell=shell.open_shell("billing"), close=shell.CLOSE_SHELL)
    (target / "index.html").write_text(page, encoding="utf-8")
    return len(samples)


EQ_CSS = """
.eq .tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:18px 0}
.eq .tile{display:block;text-align:left;min-height:44px;border:1px solid var(--line);border-radius:12px;background:var(--card);color:var(--text);font:inherit;padding:12px 14px;cursor:pointer}
.eq .tile[aria-pressed=true]{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
.eq .tile b{display:block;font-size:26px;line-height:1.1;font-variant-numeric:tabular-nums}
.eq .tile span{color:var(--text-2);font-size:14px}
.eq .filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px 16px;margin:12px 0;align-items:end}
.eq label,.eq .lab{display:block;font-weight:600;font-size:14.5px;margin:0 0 6px}
.eq select{width:100%;min-height:44px;border:1px solid var(--line-2);border-radius:10px;background:var(--bg);color:var(--text);font:inherit;padding:0 12px}
.eq .only{display:flex;align-items:center;gap:8px;min-height:44px;font-weight:500}
.eq .only input{width:20px;height:20px}
.eq .acts{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 16px}
.eq .btn{min-height:44px;padding:0 20px;border-radius:999px;border:1px solid var(--line-2);background:var(--card);color:var(--text);font:inherit;font-weight:600;cursor:pointer}
.eq .btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}
:root[data-theme=dark] .eq .btn.primary{color:var(--bg)}
.eq .btn:disabled{opacity:.5;cursor:not-allowed}
.eq .btn:hover:not(:disabled){filter:brightness(1.12)}
.eq .map th,.eq .map td{vertical-align:middle}
.eq .map td button{display:block;width:100%;min-height:44px;border:0;background:none;color:var(--text);font:inherit;font-variant-numeric:tabular-nums;text-align:right;cursor:pointer;padding:0 10px;border-radius:8px}
.eq .map td button:hover{background:var(--surface-2)}
.eq .map td button[aria-pressed=true]{outline:2px solid var(--accent);outline-offset:-2px}
.eq .map td.zero button{color:var(--text-3)}
.eq .summary{margin:14px 0;padding:12px 16px;border:1px solid var(--line);border-radius:12px;background:var(--card);font-weight:600}
.eq details.rules{margin:8px 0 18px}
.eq details.rules summary{cursor:pointer;min-height:44px;display:flex;align-items:center;font-weight:600}
.eq td.call{min-width:16rem}
.eq .hint{margin:4px 0 0;color:var(--text-3);font-size:13.5px}
.eq .err{margin:14px 0;padding:12px 16px;border:1px solid var(--accent);border-radius:12px;font-weight:600}
.eq .stx{white-space:nowrap;font-weight:600}
.eq .stx.expired{color:var(--accent)}
"""

EQ_PAGE = """<!DOCTYPE html>
<html lang="en-CA" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Equipment Age and Warranty Map \\u00b7 Applecroft | Iqrar Rizvi</title>
<meta name="color-scheme" content="dark light">
<style>{css}</style>
<link rel="stylesheet" href="../shell.css">
<script src="../shell.js"></script>
<script src="logic.js" defer></script>
</head>
<body>
<!-- shell:start -->
{shell}
<!-- shell:end -->
<main class="eq">
<div class="rhead"><h1>Equipment Age and Warranty Map</h1>
<p>The installed equipment by age and by warranty end, so the service team knows whom to call before a warranty ends or after it has. Counts are as of <b id="asof">{as_of}</b>, the date the mock data stops.</p></div>
<div class="tiles" id="tiles" role="group" aria-label="Warranty status"></div>
<h2 style="font-size:18px;margin:18px 0 8px">Age by Warranty</h2>
<div class="wrap"><table class="rt map" id="map"><caption class="sr">Equipment counts by age and warranty status. Each count is a button that filters the list below.</caption><thead id="maphead"></thead><tbody id="mapbody"></tbody></table></div>
<details class="rules"><summary>How the warranty length is chosen</summary><div class="wrap"><table class="rt" id="rules"><thead><tr><th scope="col">Equipment</th><th scope="col" class="n">Warranty (years)</th></tr></thead><tbody></tbody></table></div><p class="hint">A mock rule: the same length for every make. The warranty runs from the install date. Ends in 90 days means 0 to 90 days left; Ends in 12 months means 91 to 365 days left.</p></details>
<div class="filters">
 <div><label for="fstatus">Warranty</label><select id="fstatus"></select></div>
 <div><label for="fband">Age</label><select id="fband"></select></div>
 <div><label for="ftype">Equipment</label><select id="ftype"></select></div>
 <label class="only"><input type="checkbox" id="fcall"> Only equipment to call about</label>
</div>
<div class="acts"><button class="btn primary" id="dl" type="button">Download Call List</button><button class="btn" id="reset" type="button">Reset Filters</button></div>
<p class="summary" id="summary" role="status">Loading the equipment.</p>
<div id="out"></div>
<footer class="note">Sample company with generated records, made for a portfolio. Built with Claude and reviewed by me. Nothing here comes from a real system.</footer>
</main>
{close}
<div class="ov" id="ov" hidden></div>
<aside class="drawer" id="drawer" role="dialog" aria-modal="true" aria-labelledby="dtitle" hidden>
 <div class="dhead"><h2 id="dtitle">About the Equipment Map</h2><button class="tool" id="dclose" aria-label="Close About"><span class="lbl">Close</span><span aria-hidden="true">\\u2715</span></button></div>
 <div class="dbody">
  <p>A service manager wants a call list: who has equipment whose warranty is about to end, who has just lost it, and who has very old equipment.</p>
  <ul>
   <li><b>Why call:</b> warranty ends in 90 days (offer a check-up), ended in the last 12 months (offer a service plan), or the equipment is 15 years old or more (offer a replacement quote). The first reason that applies is shown.</li>
   <li><b>The list:</b> the Download button saves exactly the rows shown, soonest warranty end first.</li>
   <li><b>Private:</b> the equipment list is a small file on this site; nothing you do here is sent anywhere.</li>
  </ul>
 </div>
</aside>
<script>{script}</script>
</body>
</html>
"""

EQ_SCRIPT = REPORTS_SCRIPT + """
document.addEventListener('DOMContentLoaded',function(){
var $=function(s){return document.querySelector(s)},E=window.EquipmentMap,state={model:null,f:{status:'',band:'',type:'',onlyCall:false},shown:[]};
function esc(s){return String(s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function opts(sel,list,all){sel.innerHTML='<option value="">'+all+'</option>'+list.map(function(o){return '<option value="'+esc(o[0])+'">'+esc(o[1])+'</option>'}).join('')}
var label={};E.STATUSES.forEach(function(s){label[s.id]=s.label});
function setF(k,v){state.f[k]=v;sync();draw()}
function sync(){$('#fstatus').value=state.f.status;$('#fband').value=state.f.band;$('#ftype').value=state.f.type;$('#fcall').checked=state.f.onlyCall}
function frame(){
  var a=document.activeElement,keep=null;
  if(a&&a.closest&&a.closest('#tiles'))keep='.tile[data-status="'+a.dataset.status+'"]';
  else if(a&&a.closest&&a.closest('#mapbody'))keep='#mapbody button[data-band="'+a.dataset.band+'"][data-status="'+a.dataset.status+'"]';
  var m=state.model,t='';
  E.STATUSES.forEach(function(s){t+='<button type="button" class="tile" data-status="'+s.id+'" aria-pressed="'+(state.f.status===s.id&&!state.f.band)+'"><b>'+m.totals[s.id]+'</b><span>'+s.label+'</span></button>'});
  $('#tiles').innerHTML=t;
  var h='<tr><th scope="col">Age</th>'+E.STATUSES.map(function(s){return '<th scope="col" class="n">'+s.label+'</th>'}).join('')+'<th scope="col" class="n">All</th></tr>';
  $('#maphead').innerHTML=h;
  var b='';
  E.BANDS.forEach(function(x){
    var all=0;E.STATUSES.forEach(function(s){all+=m.matrix[x.id][s.id]});
    b+='<tr><th scope="row">'+x.label+'</th>'+E.STATUSES.map(function(s){var n=m.matrix[x.id][s.id];return '<td class="n'+(n?'':' zero')+'"><button type="button" data-band="'+x.id+'" data-status="'+s.id+'" aria-label="'+x.label+', '+s.label+': '+n+' items. Show these."'+(n?'':' disabled')+' aria-pressed="'+(state.f.band===x.id&&state.f.status===s.id)+'">'+n+'</button></td>'}).join('')+'<td class="n"><button type="button" data-band="'+x.id+'" data-status="" aria-label="'+x.label+', all statuses: '+all+' items. Show these." aria-pressed="'+(state.f.band===x.id&&!state.f.status)+'">'+all+'</button></td></tr>';
  });
  $('#mapbody').innerHTML=b;
  $('#tiles').onclick=function(e){var t=e.target.closest('.tile');if(!t)return;var on=state.f.status===t.dataset.status&&!state.f.band;state.f.band='';state.f.status=on?'':t.dataset.status;sync();draw()};
  $('#mapbody').onclick=function(e){var t=e.target.closest('button');if(!t||t.disabled)return;var on=state.f.band===t.dataset.band&&state.f.status===t.dataset.status;state.f.band=on?'':t.dataset.band;state.f.status=on?'':t.dataset.status;sync();draw()};
  if(keep){var k=document.querySelector(keep);if(k)k.focus()}
}
function draw(){
  var m=state.model,rows=E.filter(m.rows,state.f);state.shown=rows;
  frame();
  var parts=[];
  if(state.f.status)parts.push(label[state.f.status].toLowerCase());
  if(state.f.band)parts.push('aged '+E.BANDS.filter(function(b){return b.id===state.f.band})[0].label);
  if(state.f.type)parts.push(state.f.type);
  if(state.f.onlyCall)parts.push('with a reason to call');
  $('#summary').textContent=rows.length+(rows.length===1?' item':' items')+' shown'+(parts.length?': '+parts.join(', '):' of '+m.rows.length)+'. '+m.toCall+' of '+m.rows.length+' have a reason to call.'+(m.skipped.length?' '+m.skipped.length+' skipped.':'');
  $('#dl').disabled=!rows.length;
  if(!rows.length){$('#out').innerHTML='<p class="more">No equipment matches these filters.</p>';return}
  var shown=rows.slice(0,300);
  var h='<div class="wrap" tabindex="0" role="region" aria-label="Equipment list"><table class="rt"><thead><tr><th scope="col">Customer</th><th scope="col">City</th><th scope="col">Equipment</th><th scope="col">Installed</th><th scope="col" class="n">Age</th><th scope="col">Warranty ends</th><th scope="col">Warranty</th><th scope="col">Last service</th><th scope="col">Why call</th></tr></thead><tbody>';
  shown.forEach(function(r){h+='<tr data-status="'+r.status+'"><th scope="row">'+esc(r.customer)+'</th><td>'+esc(r.city)+'</td><td>'+esc(r.type)+' ('+esc(r.make)+' '+esc(r.model)+')</td><td>'+r.install_date+'</td><td class="n">'+r.age+'</td><td>'+r.warranty_end+'</td><td class="stx '+r.status+'">'+label[r.status]+'</td><td>'+(r.last_service||'None on record')+'</td><td class="call">'+esc(r.call)+'</td></tr>'});
  h+='</tbody></table></div>';
  if(rows.length>shown.length)h+='<p class="more">Showing the first 300 of '+rows.length+'. The download has every row shown by the filters.</p>';
  $('#out').innerHTML=h;
}
$('#fstatus').onchange=function(){setF('status',this.value)};
$('#fband').onchange=function(){setF('band',this.value)};
$('#ftype').onchange=function(){setF('type',this.value)};
$('#fcall').onchange=function(){setF('onlyCall',this.checked)};
$('#reset').onclick=function(){state.f={status:'',band:'',type:'',onlyCall:false};sync();draw()};
$('#dl').onclick=function(){if(!state.shown.length)return;var b=new Blob([E.toCSV(state.shown)],{type:'text/csv'}),a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='equipment-call-list.csv';document.body.appendChild(a);a.click();document.body.removeChild(a);setTimeout(function(){URL.revokeObjectURL(a.href)},1000)};
fetch('equipment.json').then(function(r){if(!r.ok)throw new Error('missing');return r.json()}).then(function(items){
  state.model=E.build(items);
  opts($('#fstatus'),E.STATUSES.map(function(s){return [s.id,s.label]}),'All warranty statuses');
  opts($('#fband'),E.BANDS.map(function(b){return [b.id,b.label]}),'All ages');
  var types=Object.keys(E.WARRANTY_YEARS).sort();
  opts($('#ftype'),types.map(function(t){return [t,t]}),'All equipment');
  $('#rules tbody').innerHTML=types.map(function(t){return '<tr><th scope="row">'+t+'</th><td class="n">'+E.WARRANTY_YEARS[t]+'</td></tr>'}).join('');
  draw();
}).catch(function(){$('#summary').textContent='The equipment list could not be loaded.';$('#summary').className='err';$('#dl').disabled=true});
});
"""


def build_equipment_page():
    import sqlite3
    target = site / "equipment"
    target.mkdir(exist_ok=True)
    con = sqlite3.connect(root / "data" / "fixed" / "applecroft_fixed.sqlite")
    rows = con.execute("""SELECT i.service_item_id, cu.name, cu.city, i.item_type, i.make, i.model, i.install_date,
        (SELECT MAX(w.completed_date) FROM work_orders w WHERE w.service_item_id = i.service_item_id AND w.status = 'completed')
        FROM service_items i JOIN customers cu ON cu.customer_id = i.customer_id ORDER BY i.service_item_id""").fetchall()
    con.close()
    keys = ["id", "customer", "city", "type", "make", "model", "install_date", "last_service"]
    items = [dict(zip(keys, [("" if v is None else v) for v in r])) for r in rows]
    (target / "equipment.json").write_text(json.dumps(items, indent=1) + "\n", encoding="utf-8")
    page = EQ_PAGE.format(css=CSS.replace("__TOKENS__", tokens()) + REPORTS_CSS + EQ_CSS, script=EQ_SCRIPT, shell=shell.open_shell("equipment"), close=shell.CLOSE_SHELL, as_of=re.search(r'var AS_OF = "([\d-]+)"', (target / "logic.js").read_text(encoding="utf-8")).group(1))
    (target / "index.html").write_text(page, encoding="utf-8")
    return len(items)


def write_shell():
    """The shared header, left list, button row, style and theme script. The dashboard keeps a copy of the markup between its shell markers."""
    (site / "shell.css").write_text(shell.CSS, encoding="utf-8")
    (site / "shell.js").write_text(shell.JS, encoding="utf-8")
    path = site / "index.html"
    text = path.read_text(encoding="utf-8")
    new, n = re.subn(r"<!-- shell:start -->.*?<!-- shell:end -->", lambda m: "<!-- shell:start -->\n" + shell.open_shell("dashboard") + "\n<!-- shell:end -->", text, flags=re.S)
    assert n == 1, "site/index.html needs one pair of shell markers"
    path.write_text(new, encoding="utf-8")


subprocess.run([sys.executable, "-I", str(root / "view_model.py")], check=True, cwd=root, stdout=subprocess.DEVNULL)
shutil.copyfile(root / "output" / "view_model.json", site / "view_model.json")
print("wrote", site / "view_model.json")
write_shell()
print("wrote", build_sops(), "SOP runbooks in", site / "sops" / "index.html")
print("wrote", build_reports_page(), "reports in", site / "reports" / "index.html")
print("wrote", build_crosscheck_page(), "cross-checker samples in", site / "crosscheck")
print("wrote", build_billing_page(), "billing-check samples in", site / "billing-check")
print("wrote", build_equipment_page(), "pieces of equipment in", site / "equipment")
print("wrote", build_printform_page(), "print-form samples in", site / "printform")
print("wrote", build_renewals_page(), "renewal tracker panels in", site / "renewals" / "index.html")
print("wrote", build_brief_page(), "morning brief panels in", site / "brief" / "index.html")
