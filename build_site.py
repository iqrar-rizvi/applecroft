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
<p>The first four reports for Applecroft, each tied out to the database: every total in a report is compared with the same total taken straight from the data. Fixed data balances. The problem data shows where the seeded faults reach these reports.</p></div>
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
   <li><b>Fixed and problem data:</b> the same business with and without the five seeded faults.</li>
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
 function old(){var a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();var ok=false;try{ok=document.execCommand('copy')}catch(e){}document.body.removeChild(a);say(ok?'Copied \\\\u2713':'Copy failed')}
 if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(t).then(function(){say('Copied \\\\u2713')},old);else old()}});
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
<p class="sum">The example is the Not Yet Quoted report with four mistakes added by hand: a dropped row, an estimate $50 too high, a name in capitals, and a made-up row. The tool finds all four.</p>
{terminal(cmd)}
<div class="wrap" tabindex="0" role="region" aria-label="Result of the check"><pre class="cmd" style="margin:0">{html.escape(reportcheck.render(stale))}</pre></div>
<p class="more">The query is read-only: one SELECT, run on a copy of made-up data. Exit code 0 means the report matches, 1 means it does not, 2 means the check could not run.</p>
</section>"""
    page = REPORTS_PAGE.format(css=CSS.replace("__TOKENS__", tokens()) + REPORTS_CSS, script=REPORTS_SCRIPT, reports="\n".join(parts), checker=checker, shell=shell.open_shell("reports"), close=shell.CLOSE_SHELL)
    (target / "index.html").write_text(page, encoding="utf-8")
    return len(parts)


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
