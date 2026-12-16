"""Build the local HTML report and JSON export from the same data."""

from collections import Counter
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import quote

from validation import IMAGE_TYPES, PHASES, STATUSES

TITLES = {"code": "Refactoring", "ui": "UI review", "ux": "User journeys"}
LABELS = {"pass": "Passed", "fixed": "Fixed", "open": "Open", "blocked": "Blocked"}


def summarize(meta, docs):
    cases = [case for doc in docs.values() for case in doc.get("checks", {}).values()]
    counts = Counter(case["status"] for case in cases)
    actions = {}
    for phase, doc in docs.items():
        for key, case in doc.get("checks", {}).items():
            if case["status"] not in ("open", "fixed"):
                continue
            signature = tuple(case[k].strip() for k in ("status", "source", "action"))
            item = actions.setdefault(signature, {
                "status": signature[0], "source": signature[1], "action": signature[2],
                "priority": case["priority"], "checks": [],
            })
            item["priority"] = min(item["priority"], case["priority"])
            item["checks"].append(f"{phase}-{key}")
    reasons = []
    if len(docs) < len(PHASES):
        reasons.append("Review in progress")
    if counts["blocked"]:
        reasons.append("Partial coverage")
    if counts["open"]:
        reasons.append("Open findings")
    return {
        "run": meta, "clean": not reasons,
        "verdict": " · ".join(reasons) or "All recorded checks passed or were fixed",
        "actions": sorted(actions.values(), key=lambda a: (a["status"] != "open", a["priority"])),
        "counts": {key: counts[key] for key in STATUSES}, "phases": docs,
    }


def files(paths, label):
    links = []
    for path in paths:
        href = escape(quote(path, safe="/"))
        name = escape(path.removeprefix("evidence/"))
        thumb = ""
        if Path(path).suffix.lower() in IMAGE_TYPES:
            thumb = f'<img loading="lazy" src="{href}" alt="{label} — {name}">'
        links.append(f'<a href="{href}">{thumb}{name}</a>')
    return f'<div><strong>{label}</strong>{"".join(links)}</div>' if links else ""


def row(phase, key, case):
    state = case["status"]
    priority = escape(case.get("priority", ""))
    parts = [
        f'<article id="{phase}-{escape(key)}" data-state="{state}"><header><span class="tag {state}">{LABELS[state]}</span>',
        f'<b>{priority}</b><code>{escape(key)}</code></header><h3>{escape(case["target"])}</h3>',
        f'<p><strong>Expected</strong> {escape(case["expect"])}</p>',
    ]
    if case.get("steps"):
        parts.append("<ol>" + "".join(f"<li>{escape(s)}</li>" for s in case["steps"]) + "</ol>")
    parts.append(f'<p><strong>Observed</strong> {escape(case["observed"])}</p>')
    if "action" in case:
        verb = "Change" if state == "fixed" else "Proposed fix"
        parts.append(f'<p><strong>{verb}</strong> {escape(case["action"])}</p>')
    if "source" in case:
        parts.append(f'<p><code>{escape(case["source"])}</code></p>')
    if "files" in case:
        entries = "".join(f"<li><code>{escape(p)}</code></li>" for p in case["files"])
        parts.append(f'<details><summary>Project paths ({len(case["files"])})</summary><ul>{entries}</ul></details>')
    before = files(case.get("before", []), "Before")
    after = files(case.get("evidence", []), "After" if before else "Evidence")
    return "".join(parts) + f'<div class="files">{before}{after}</div></article>'


def coverage_panel(coverage):
    scope = coverage["scope"]
    if scope != "project":
        label = "Focused review" if scope == "focused" else "Legacy review"
        return f'<p class="meta">{label} · No project-wide coverage check</p>'
    parts = ['<div class="coverage"><h2>Project coverage</h2>',
             f'<p>{coverage["directories"]} directories · {escape(coverage["method"])}</p>']
    for phase, counts in coverage["stages"].items():
        unit = "paths" if phase == "code" else "planned checks"
        result = (f'{counts["reviewed"]}/{counts["total"]} {unit} reviewed · {counts["blocked"]} blocked'
                  if counts["total"] else "Not applicable")
        parts.append(f'<p><strong>{TITLES[phase]}</strong> {result}</p>')
    parts.append('<details><summary>UI and UX scope by directory</summary>')
    for directory, decisions in coverage["plan"].items():
        parts.append(f'<p><code>{escape(directory)}</code></p>')
        for phase, choice in decisions.items():
            description = ("Not applicable — " + escape(choice["na"]) if isinstance(choice, dict)
                           else ", ".join(escape(key) for key in choice))
            parts.append(f'<p><strong>{phase.upper()}</strong> {description}</p>')
    parts.append('<p>Excluded metadata and cache names for untracked paths · '
                 + ', '.join(map(escape, coverage["excluded_cache_names"])) + '</p></details></div>')
    return "".join(parts)


def render(summary):
    meta = summary["run"]
    mode = "Audit" if meta["mode"] == "audit" else "Improvement"
    revision = escape((meta["revision"] or "no revision")[:16])
    date = datetime.fromisoformat(meta["started"]).strftime("%Y-%m-%d · %H:%M UTC")
    dirty = {True: "existing local changes", False: "clean starting tree", None: "unknown Git status"}[meta["dirty"]]
    parts = [
        HEAD,
        f'<main><div class="brand">AFI <small>Auto Fullstack Improver</small></div>',
        f'<h1>{escape(meta["project"])}</h1><p class="scope">{escape(meta["scope"])}</p>',
        f'<p class="meta">{mode} · {date} · {revision} · {dirty}</p>',
        f'<h2>{escape(summary["verdict"])}</h2>',
        coverage_panel(summary["coverage"]),
    ]
    if summary["actions"]:
        parts.append('<div class="actions"><strong>Distinct actions</strong>')
        for item in summary["actions"]:
            state = item["status"]
            n = len(item["checks"])
            parts.append(
                f'<p data-action="{state}"><span class="tag {state}">{LABELS[state]}</span>'
                f'<a href="#{escape(item["checks"][0])}">{escape(item["action"])}</a>'
                f'<small>{escape(item["priority"])} · {n} check{"s" if n != 1 else ""}</small></p>'
            )
        parts.append("</div>")
    total = sum(summary["counts"].values())
    parts.append('<nav aria-label="Filter checks">')
    parts.append(f'<button aria-pressed="true" data-filter="all">All checks · {total}</button>')
    for status, count in summary["counts"].items():
        disabled = "" if count else " disabled"
        parts.append(f'<button aria-pressed="false" data-filter="{status}"{disabled}>{LABELS[status]} · {count}</button>')
    parts.append("</nav>")
    for index, (phase, doc) in enumerate(summary["phases"].items(), 1):
        parts.append(f'<section><h2><small>0{index}</small> {TITLES[phase]}</h2>')
        if "na" in doc:
            parts.append(f'<p>Not applicable — {escape(doc["na"])}</p>')
        else:
            parts.append(f'<p class="basis">{escape(doc["basis"])}</p>')
            for key, case in sorted(doc["checks"].items(), key=rank):
                parts.append(row(phase, key, case))
        parts.append("</section>")
    parts.append(FOOT)
    return "".join(parts)


def rank(item):
    key, case = item
    return (("open", "blocked", "fixed", "pass").index(case["status"]), case.get("priority", ""), key)


HEAD = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>AFI · Verification report</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#14292b;background:#f7f8f6;font:16px/1.5 system-ui,sans-serif}
main{width:min(930px,91%);margin:40px auto 80px;overflow-wrap:anywhere}
.brand,header,nav{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.brand{font-weight:850;font-size:26px;padding-bottom:16px;border-bottom:2px solid #12373b}
small,code,.meta{font:500 14px/1.6 ui-monospace,monospace;color:#485d60}
h1{font-size:clamp(34px,6vw,58px);letter-spacing:-.04em;margin:28px 0 0;line-height:1.15}
.scope{font-size:20px;margin-top:8px;text-wrap:balance}h2{font-size:22px;margin:32px 0 14px;letter-spacing:-.025em}
section h2{border-top:1px solid #c9d6d5;padding-top:24px}h2 small{margin-right:12px}
button{color:#193536;background:none;font:inherit;padding:8px 14px;border:1px solid #acbfba;border-radius:6px;cursor:pointer}
button[aria-pressed=true]{color:white;background:#143f40}button:disabled{opacity:.6;cursor:default}
button:focus-visible,a:focus-visible{outline:3px solid #0065de;outline-offset:4px}
.actions{margin:24px 0}.actions p:not([hidden]){display:grid;grid-template-columns:88px 1fr auto;
gap:12px;align-items:start;border-top:1px solid #d6dfde;padding:12px 0 4px}
.actions .tag{justify-self:start}.actions a{color:#124b49;text-underline-offset:3px;text-decoration-color:#8eb9b6}
.actions a:hover{text-decoration-color:currentColor}.actions small{white-space:nowrap}
@media(max-width:600px){.actions p:not([hidden]){grid-template-columns:1fr auto;gap:6px}
.actions a{grid-column:1/-1;grid-row:2}.scope{font-size:17px}main{margin-top:22px}}
article{scroll-margin:20px}article:target{outline:2px solid #10766b}
article{margin:16px 0;background:white;border-radius:12px;padding:clamp(16px,4vw,28px);border:1px solid #d6dfde}
h3{margin:14px 0 6px;font-size:20px}p{margin:8px 0;white-space:pre-line}
header code{margin-left:auto}strong{margin-right:6px}.tag{border-radius:4px;font-size:14px;padding:3px 9px;font-weight:650}
.pass{color:#285446;background:#e4efe9}.fixed{color:#124885;background:#e5f0ff}
.blocked{color:#784010;background:#fff0d6}.open{color:#8e2718;background:#ffebe7}
.files{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:16px}
.files div{margin-top:16px}.files a{color:#005d65;display:block;margin:6px 0;font-size:14px}
img{display:block;width:100%;max-height:430px;object-fit:contain;object-position:top;background:#f4f6f7;margin-bottom:6px}
footer{margin-top:40px;color:#465c5c}
.coverage{padding:18px 22px;background:#edf3f0;margin:20px 0;border-radius:10px}
.coverage h2{margin-top:0;font-size:19px}summary{cursor:pointer;color:#005d65}
.coverage details code{display:block;border-top:1px solid #c9d6d5;padding-top:10px;font-weight:bold}
@media print{body{background:white}main{width:100%;margin:0}nav{display:none}article{break-inside:avoid}
article[hidden],section[hidden],.actions[hidden],.actions p[hidden]{display:block!important}}
</style></head><body>"""

FOOT = """<footer>Results cover the recorded checks. Evidence files stay local.</footer>
</main><script>
const buttons=document.querySelectorAll('button[data-filter]');
for(const button of buttons)button.addEventListener('click',()=>{
  const filter=button.dataset.filter;
  for(const item of buttons)item.setAttribute('aria-pressed',String(item===button));
  for(const item of document.querySelectorAll('article'))item.hidden=filter!=='all'&&filter!==item.dataset.state;
  for(const item of document.querySelectorAll('[data-action]'))item.hidden=filter!=='all'&&filter!==item.dataset.action;
  for(const actions of document.querySelectorAll('.actions'))actions.hidden=!actions.querySelector('p:not([hidden])');
  for(const section of document.querySelectorAll('section'))
    section.hidden=filter!=='all'&&!section.querySelector('article:not([hidden])');
});
</script></body></html>
"""
