#!/usr/bin/env python3
"""Serve the agent-memory vault as a read-only web dashboard.

Pages: / (active efforts, parked tasks, briefs paired with replies), /effort/<name>,
/brief/<id> and /reply/<id>. Rebuilt from the vault on every request. Never writes
to the vault. Standard library only.

  vault-dashboard.py <vault> --serve 8080
"""

import argparse
import datetime as dt
import html
import http.server
import re
import subprocess
import sys
import urllib.parse
from pathlib import Path

TASK_RE = re.compile(r"^(\s*)- \[( |x|X)\] (.*)$")
NOTE_RE = re.compile(r"^- (\d{4}-\d{2}-\d{2})(?: \[([^\]]+)\])? (.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
STALE_DAYS = 7


# ---------- parsing ----------

def parse_frontmatter(lines):
    """Return (dict, body_start). Values: str, or list for [a, b]."""
    if not lines or lines[0].strip() != "---":
        return {}, 0
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            meta, last = {}, None
            for line in lines[1:i]:
                m = re.match(r"^([A-Za-z][\w-]*)\s*:\s*(.*)$", line)
                if not m:
                    # Continuation of the previous key: "  - item" or a folded line
                    item = re.match(r"^\s+-\s+(.*)$", line)
                    if last and item:
                        prev = meta[last] if isinstance(meta[last], list) else []
                        meta[last] = prev + [item.group(1).strip().strip("'\"")]
                    elif last and line.strip() and line[:1].isspace() and isinstance(meta[last], str):
                        meta[last] = (meta[last] + " " + line.strip()).strip()
                    continue
                last = m.group(1).lower()
                key, val = m.group(1).lower(), m.group(2).strip()
                if val.startswith("[") and val.endswith("]"):
                    val = [v.strip().strip("'\"") for v in val[1:-1].split(",") if v.strip()]
                else:
                    val = val.strip("'\"")
                meta[key] = val
            return meta, i + 1
    return {}, 0


def parse_doc(path, rel):
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    meta, start = parse_frontmatter(lines)
    title, section, fenced = None, "", False
    tasks, notes = [], []
    for line in lines[start:]:
        if FENCE_RE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        h = HEADING_RE.match(line)
        if h:
            if len(h.group(1)) == 1 and title is None:
                title = h.group(2).strip()
            else:
                section = h.group(2).strip()
            continue
        t = TASK_RE.match(line)
        if t:
            tasks.append({
                "done": t.group(2) != " ",
                "text": t.group(3).strip(),
                "indent": len(t.group(1).expandtabs(2)) // 2,
                "section": section,
            })
            continue
        if section.lower() == "notes":
            n = NOTE_RE.match(line)
            if n:
                notes.append({"date": n.group(1), "who": n.group(2) or "", "text": n.group(3).strip()})
    stem = path.stem
    return {
        "rel": rel,
        "stem": stem,
        "folder": rel.split("/")[0] if "/" in rel else "",
        "title": title or meta.get("name") or stem,
        "meta": meta,
        "tasks": tasks,
        "notes": notes,
        "body": lines[start:],
        "mtime": dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc),
        "size": len(text.encode("utf-8")),
    }


def collect(vault):
    docs = []
    for path in sorted(vault.rglob("*.md")):
        parts = path.relative_to(vault).parts
        if any(p.startswith(".") for p in parts):
            continue
        docs.append(parse_doc(path, "/".join(parts)))
    return docs


def last_commit(vault):
    if not (vault / ".git").exists():  # not its own repo (e.g. the example vault)
        return None, ""
    try:
        out = subprocess.run(
            ["git", "-C", str(vault), "log", "-1", "--format=%cI%x09%s"],
            capture_output=True, text=True, timeout=5, check=True,
        ).stdout.strip()
        when, _, subject = out.partition("\t")
        return dt.datetime.fromisoformat(when).astimezone(dt.timezone.utc), subject
    except Exception:
        return None, ""


# ---------- rendering helpers ----------

def esc(s):
    return html.escape(str(s), quote=True)


def inline(text, links):
    """Escape, then render `code`, **bold**, [[links]] and [text](url).

    links maps a note stem to its page URL; other wikilinks render as plain text.
    """
    parts = re.split(r"(`[^`]+`)", text)
    out = []
    for part in parts:
        if part.startswith("`") and part.endswith("`") and len(part) > 1:
            out.append(f"<code>{esc(part[1:-1])}</code>")
            continue
        s = esc(part)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"(?<![\w*])([*_])(?=\S)(.+?)(?<=\S)\1(?![\w*])", r"<em>\2</em>", s)
        s = re.sub(r"~~(.+?)~~", r"<del>\1</del>", s)

        def wiki(m):
            target, _, alias = m.group(1).partition("|")
            stem = html.unescape(target).split("#")[0].split("/")[-1]
            label = alias or target
            url = links.get(stem)
            return f'<a href="{esc(url)}">{label}</a>' if url else f'<span class="wl">{label}</span>'

        s = re.sub(r"\[\[([^\]]+)\]\]", wiki, s)
        s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" rel="noreferrer">\1</a>', s)
        out.append(s)
    return "".join(out)


LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
CHECK_RE = re.compile(r"^\[( |x|X)\]\s+(.*)$")


def markdown(lines, links):
    """Render the markdown the vault uses: headings, lists, checkboxes, code, paragraphs.

    The first level-1 heading is skipped: the page shows the note's name instead.
    """
    out, para, code = [], [], []
    state = {"list": None, "fenced": False, "h1": False}

    def flush_para():
        if para:
            out.append(f"<p>{inline(' '.join(para), links)}</p>")
            para.clear()

    def close_list():
        if state["list"]:
            out.append(f"</{state['list']}>")
            state["list"] = None

    for line in lines:
        if state["fenced"]:
            if FENCE_RE.match(line):
                out.append(f"<pre><code>{esc(chr(10).join(code))}</code></pre>")
                code.clear()
                state["fenced"] = False
            else:
                code.append(line)
            continue
        if FENCE_RE.match(line):
            flush_para()
            close_list()
            state["fenced"] = True
            continue
        if not line.strip():
            flush_para()
            close_list()
            continue
        h = HEADING_RE.match(line)
        if h:
            flush_para()
            close_list()
            level = len(h.group(1))
            if level == 1 and not state["h1"]:
                state["h1"] = True
                continue
            tag = f"h{min(level + 1, 6)}"
            out.append(f"<{tag}>{inline(h.group(2).strip(), links)}</{tag}>")
            continue
        m = LIST_RE.match(line)
        if m:
            flush_para()
            marker = m.group(2)
            tag = "ol" if marker[0].isdigit() else "ul"
            if state["list"] != tag:
                close_list()
                out.append(f"<{tag}>")
                state["list"] = tag
            indent = len(m.group(1).expandtabs(2)) // 2
            text, cls = m.group(3), []
            c = CHECK_RE.match(text)
            if c:
                text = c.group(2)
                cls.append("task done" if c.group(1) != " " else "task")
            value = f' value="{int(marker[:-1])}"' if tag == "ol" else ""
            style = f' style="margin-left:{indent * 1.5}em"' if indent else ""
            cls_attr = f' class="{" ".join(cls)}"' if cls else ""
            out.append(f"<li{cls_attr}{value}{style}>{inline(text, links)}</li>")
            continue
        if state["list"] and line[:1].isspace() and out[-1].endswith("</li>"):
            out[-1] = out[-1][:-5] + " " + inline(line.strip(), links) + "</li>"
            continue
        close_list()
        para.append(line.strip())
    if state["fenced"]:
        out.append(f"<pre><code>{esc(chr(10).join(code))}</code></pre>")
    flush_para()
    close_list()
    return "\n".join(out)


def ago(when, now):
    if when is None:
        return "unknown"
    secs = int((now - when).total_seconds())
    if secs < 90:
        return "just now"
    if secs < 5400:
        return f"{secs // 60} min ago"
    if secs < 172800:
        return f"{secs // 3600} h ago"
    return f"{secs // 86400} days ago"


def days_since(datestr, today):
    try:
        return (today - dt.date.fromisoformat(str(datestr)[:10])).days
    except ValueError:
        return None


def is_parked(task):
    return task["text"].lstrip().lower().startswith("parked")


# ---------- model ----------

REPLY_ID_RE = re.compile(r"^(\d{8}-\d+)")
STATUS_LINE_RE = re.compile(r"^\s*status:\s*`?([\w-]+)", re.IGNORECASE)


def reply_status(doc):
    for line in doc["body"]:
        m = STATUS_LINE_RE.match(line)
        if m:
            return m.group(1).lower()
    return str(doc["meta"].get("status", "")).lower() or "?"


def load(vault):
    docs = collect(vault)
    efforts = {d["stem"]: d for d in docs if d["folder"] == "active"}
    briefs = {d["stem"]: d for d in docs if d["rel"].startswith("handoff/briefs/")}
    replies = {d["stem"]: d for d in docs if d["rel"].startswith("handoff/replies/")}
    links = {}
    for stem in replies:
        links[stem] = f"/reply/{stem}"
    for stem in briefs:
        links[stem] = f"/brief/{stem}"
    for stem in efforts:
        links[stem] = f"/effort/{stem}"
    # Pair each reply with the brief it answers, by the brief ID that starts its name.
    reply_for, orphans = {}, []
    for stem, d in sorted(replies.items()):
        m = REPLY_ID_RE.match(stem)
        if m and m.group(1) in briefs:
            reply_for.setdefault(m.group(1), d)
        else:
            orphans.append(d)
    return {
        "docs": docs, "efforts": efforts, "briefs": briefs, "replies": replies,
        "links": links, "reply_for": reply_for, "orphans": orphans,
    }


def progress(d):
    total = len(d["tasks"])
    done = sum(t["done"] for t in d["tasks"])
    return done, total, (int(100 * done / total) if total else 0)


def sorted_efforts(efforts):
    """Blocked first, then the rest, then done; newest update first within each group."""
    def group(d):
        status = str(d["meta"].get("status", "")).lower()
        return 0 if status == "blocked" else 2 if status == "done" else 1
    by_date = sorted(efforts, key=lambda d: str(d["meta"].get("updated", "")), reverse=True)
    return sorted(by_date, key=group)


def deps_of(d):
    deps = d["meta"].get("depends_on") or []
    return [deps] if isinstance(deps, str) else deps


# ---------- pages ----------

CSS = """
:root { --bg: #1a1a1a; --panel: #222222; --hover: #2a2a2a; --ink: #e6e3dc; --muted: #8c8a84;
  --line: #333333; --accent: #d97757; --warn: #e5734b; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink);
  font: 14px/1.55 ui-monospace, "JetBrains Mono", "SF Mono", Menlo, Consolas, monospace; }
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
header.top { border-bottom: 1px solid var(--line); padding: 12px 24px; display: flex; flex-wrap: wrap;
  gap: 4px 20px; align-items: baseline; }
header.top .home { color: var(--ink); font-weight: 700; }
header.top .home::before { content: "> "; color: var(--accent); }
.counts { color: var(--ink); }
.sync { color: var(--muted); margin-left: auto; font-size: 12px; }
main { padding: 20px 24px 60px; max-width: 1400px; margin: 0 auto; }
.layout { display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 28px; align-items: start; }
@media (max-width: 900px) { .layout { grid-template-columns: minmax(0, 1fr); } }
h2 { font-size: 12px; font-weight: 400; text-transform: uppercase; letter-spacing: .12em; color: var(--muted);
  margin: 0 0 8px; }
.rows { border: 1px solid var(--line); background: var(--panel); }
.row { display: flex; flex-wrap: wrap; gap: 2px 16px; align-items: baseline; padding: 9px 12px;
  border-top: 1px solid var(--line); color: var(--ink); }
.row:first-child { border-top: none; }
a.row:hover { background: var(--hover); text-decoration: none; }
.row .name { flex: 1 1 14ch; font-weight: 700; overflow-wrap: anywhere; }
.row .cell { color: var(--muted); white-space: nowrap; }
.row .wide { flex: 1 1 100%; color: var(--muted); font-size: 13px; overflow-wrap: anywhere; }
.row.dim { opacity: .5; }
.st { white-space: nowrap; }
.st-active { color: var(--accent); }
.st-blocked, .warn { color: var(--warn); }
.st-done, .st-waiting { color: var(--muted); }
.bar { display: inline-block; width: 60px; height: 6px; background: var(--line); vertical-align: middle;
  margin-right: 6px; }
.bar > span { display: block; height: 100%; background: var(--accent); }
details { margin-top: 16px; border: 1px solid var(--line); background: var(--panel); }
summary { cursor: pointer; padding: 9px 12px; color: var(--ink); list-style: none; }
summary::-webkit-details-marker { display: none; }
summary::before { content: "+ "; color: var(--accent); }
details[open] > summary::before { content: "- "; }
details > .inner { padding: 0 12px 10px; border-top: 1px solid var(--line); }
details .rows { border: none; background: none; }
details .row { padding: 8px 0; }
ul, ol { margin: 8px 0; padding-left: 22px; }
li { margin: 3px 0; }
li.task { list-style: none; position: relative; }
li.task::before { content: ""; position: absolute; left: -20px; top: 4px; width: 12px; height: 12px;
  border: 1px solid var(--muted); }
li.task.done { color: var(--muted); }
li.task.done::before { border-color: var(--accent);
  background: linear-gradient(45deg, transparent 43%, var(--accent) 43% 57%, transparent 57%),
    linear-gradient(-45deg, transparent 43%, var(--accent) 43% 57%, transparent 57%); }
li.parked { color: var(--muted); }
.title { margin: 0; font-size: 20px; }
.desc { color: var(--muted); margin: 4px 0 12px; }
.meta { color: var(--muted); }
.back { display: inline-block; margin-bottom: 14px; }
.doc h3, .doc h4, .doc h5, .doc h6 { font-size: 14px; margin: 18px 0 6px; color: var(--accent); }
.doc p { margin: 8px 0; }
code { background: #2c2c2c; padding: 1px 4px; overflow-wrap: anywhere; }
pre { background: #111; border: 1px solid var(--line); padding: 10px 12px; overflow-x: auto; }
pre code { background: none; padding: 0; }
.notes .date { color: var(--muted); margin-right: 6px; }
.who { color: var(--accent); margin-right: 6px; }
.muted { color: var(--muted); }
"""


def layout(title, body, data, now):
    efforts = data["efforts"].values()
    active = sum(1 for d in efforts if str(d["meta"].get("status", "")).lower() not in ("done", "parked"))
    nb, nr = len(data["briefs"]), len(data["replies"])
    counts = (f"{active} active · {nb} brief{'s' if nb != 1 else ''} out · "
              f"{nr} repl{'ies' if nr != 1 else 'y'} waiting")
    newest = max((d["mtime"] for d in data["docs"]), default=None)
    commit_at, commit_subject = data.get("commit", (None, ""))
    if commit_at:
        sync = f"last vault commit {ago(commit_at, now)}: {esc(commit_subject)}"
    else:  # no git (e.g. in the container): newest file change instead
        sync = f"last change {ago(newest, now)}"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · agent memory</title>
<style>{CSS}</style>
</head>
<body>
<header class="top">
  <a class="home" href="/">agent memory</a>
  <span class="counts">{counts}</span>
  <span class="sync">{sync} · rendered {now:%Y-%m-%d %H:%M} UTC</span>
</header>
<main>
{body}
</main>
</body>
</html>
"""


def status_span(status):
    s = str(status or "?").lower()
    return f'<span class="st st-{esc(s)}">{esc(s)}</span>'


def bar(pct):
    return f'<span class="bar"><span style="width:{pct}%"></span></span>'


def dashboard(data, now):
    today = now.date()
    links = data["links"]
    rows = []
    for d in sorted_efforts(data["efforts"].values()):
        m = d["meta"]
        status = str(m.get("status", "?")).lower()
        done, total, pct = progress(d)
        upd = m.get("updated", "")
        flags = []
        age = days_since(upd, today)
        if status != "done" and age is not None and age > STALE_DAYS:
            flags.append(f'<span class="warn">stale {age}d</span>')
        deps = deps_of(d)
        if deps:
            flags.append("waits on " + ", ".join(esc(x) for x in deps))
        rows.append(
            f'<a class="row{" dim" if status in ("done", "parked") else ""}" href="/effort/{esc(d["stem"])}">'
            f'<span class="name">{esc(d["stem"])}</span>'
            f'{status_span(status)}'
            f'<span class="cell">{esc(m.get("owner", ""))}</span>'
            f'<span class="cell">{bar(pct)}{done}/{total}</span>'
            f'<span class="cell">{esc(upd or "?")}</span>'
            + (f'<span class="wide">{" · ".join(flags)}</span>' if flags else "")
            + "</a>"
        )
    efforts_html = "".join(rows) or '<div class="row muted">No active efforts.</div>'

    parked = [(d, t) for d in sorted_efforts(data["efforts"].values())
          for t in d["tasks"] if not t["done"] and is_parked(t)]
    parked_rows = "".join(
        f'<div class="row"><a class="cell" href="/effort/{esc(d["stem"])}">{esc(d["stem"])}</a>'
        f'<span class="wide">{inline(t["text"], links)}</span></div>'
        for d, t in parked
    ) or '<div class="row muted">None.</div>'

    hand = []
    for stem, d in sorted(data["briefs"].items()):
        reply = data["reply_for"].get(stem)
        if reply:
            state = (f'<a class="cell" href="/reply/{esc(reply["stem"])}">reply in: '
                     f'{status_span(reply_status(reply))}</a>')
        else:
            state = '<span class="st st-waiting">waiting</span>'
        hand.append(
            f'<div class="row"><a class="name" href="/brief/{esc(stem)}">{esc(stem)}</a>{state}'
            f'<span class="wide">{esc(d["meta"].get("description", ""))} · {ago(d["mtime"], now)}</span></div>'
        )
    for d in data["orphans"]:
        hand.append(
            f'<div class="row"><a class="name" href="/reply/{esc(d["stem"])}">{esc(d["stem"])}</a>'
            f'<span class="cell">reply: {status_span(reply_status(d))}</span>'
            f'<span class="wide">{esc(d["meta"].get("description", ""))} · {ago(d["mtime"], now)}</span></div>'
        )
    hand_html = "".join(hand) or '<div class="row muted">No briefs or replies.</div>'

    body = f"""<div class="layout">
<section>
  <h2>Active efforts</h2>
  <div class="rows">{efforts_html}</div>
  <details><summary>Parked ({len(parked)})</summary><div class="inner"><div class="rows">{parked_rows}</div></div></details>
</section>
<aside>
  <h2>Handoff</h2>
  <div class="rows">{hand_html}</div>
</aside>
</div>"""
    return layout("dashboard", body, data, now)


def effort_page(d, data, now):
    links = data["links"]
    m = d["meta"]
    done, total, pct = progress(d)
    meta = [f"{done}/{total} done", status_span(m.get("status", "?"))]
    if m.get("owner"):
        meta.append(esc(m["owner"]))
    meta.append(f"updated {esc(m.get('updated') or '?')}")
    deps = deps_of(d)
    if deps:
        meta.append("waits on " + ", ".join(inline(f"[[{x}]]", links) for x in deps))

    def task_list(tasks):
        return "<ul>" + "".join(
            f'<li class="task{" done" if t["done"] else ""}{" parked" if is_parked(t) and not t["done"] else ""}"'
            + (f' style="margin-left:{t["indent"] * 1.5}em"' if t["indent"] else "")
            + f'>{inline(t["text"], links)}</li>'
            for t in tasks
        ) + "</ul>"

    open_t = [t for t in d["tasks"] if not t["done"]]
    done_t = [t for t in d["tasks"] if t["done"]]
    notes = sorted(d["notes"], key=lambda n: n["date"], reverse=True)
    notes_html = '<ul class="notes">' + "".join(
        f'<li><span class="date">{esc(n["date"])}</span>'
        + (f'<span class="who">[{esc(n["who"])}]</span>' if n["who"] else "")
        + f'{inline(n["text"], links)}</li>'
        for n in notes
    ) + "</ul>"
    empty = '<p class="muted">None.</p>'
    body = f"""<a class="back" href="/">&lt; dashboard</a>
<h1 class="title">{esc(d['stem'])}</h1>
<p class="desc">{inline(str(m.get('description', '')), links)}</p>
<div class="meta">{bar(pct)}{' · '.join(meta)}</div>
<details><summary>Open tasks ({len(open_t)})</summary><div class="inner">{task_list(open_t) if open_t else empty}</div></details>
<details><summary>Done ({len(done_t)})</summary><div class="inner">{task_list(done_t) if done_t else empty}</div></details>
<details><summary>Notes ({len(notes)})</summary><div class="inner">{notes_html if notes else empty}</div></details>"""
    return layout(d["stem"], body, data, now)


def handoff_page(d, kind, data, now):
    links = data["links"]
    m = d["meta"]
    meta = [esc(kind)]
    if kind == "brief":
        reply = data["reply_for"].get(d["stem"])
        meta.append(f'reply in: <a href="/reply/{esc(reply["stem"])}">{esc(reply["stem"])}</a> '
                    f'{status_span(reply_status(reply))}' if reply else '<span class="st st-waiting">waiting</span>')
    else:
        meta.append(f"status {status_span(reply_status(d))}")
        bid = REPLY_ID_RE.match(d["stem"])
        if bid and bid.group(1) in data["briefs"]:
            meta.append(f'answers <a href="/brief/{esc(bid.group(1))}">{esc(bid.group(1))}</a>')
    meta.append(f"updated {esc(m.get('updated') or '?')}")
    meta.append(f"file changed {ago(d['mtime'], now)}")
    body = f"""<a class="back" href="/">&lt; dashboard</a>
<h1 class="title">{esc(d['stem'])}</h1>
<p class="desc">{inline(str(m.get('description', '')), links)}</p>
<div class="meta">{' · '.join(meta)}</div>
<div class="doc">{markdown(d['body'], links)}</div>"""
    return layout(d["stem"], body, data, now)


def not_found(data, now):
    body = '<a class="back" href="/">&lt; dashboard</a><h1 class="title">not found</h1>'
    return layout("not found", body, data, now)


PAGE_RE = re.compile(r"/(effort|brief|reply)/([^/]+)")


def route(vault, path):
    """Return (status, html) for a request path. Notes are looked up by name, never by file path."""
    now = dt.datetime.now(dt.timezone.utc)
    data = load(vault)
    data["commit"] = last_commit(vault)
    path = urllib.parse.unquote(path.split("?", 1)[0].split("#", 1)[0])
    if path in ("/", "/index.html"):
        return 200, dashboard(data, now)
    m = PAGE_RE.fullmatch(path)
    if m:
        kind, stem = m.groups()
        if kind == "effort" and stem in data["efforts"]:
            return 200, effort_page(data["efforts"][stem], data, now)
        if kind == "brief" and stem in data["briefs"]:
            return 200, handoff_page(data["briefs"][stem], "brief", data, now)
        if kind == "reply" and stem in data["replies"]:
            return 200, handoff_page(data["replies"][stem], "reply", data, now)
    return 404, not_found(data, now)


def serve(vault, port, bind):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            try:
                code, page = route(vault, self.path)
            except Exception as e:  # show the error, keep serving
                code, page = 500, f"<pre>render failed: {esc(e)}</pre>"
            body = page.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            sys.stderr.write("vault-dashboard: " + fmt % args + "\n")

    httpd = http.server.ThreadingHTTPServer((bind, port), Handler)
    print(f"vault-dashboard: serving {vault} on {bind}:{port}", file=sys.stderr)
    httpd.serve_forever()


def main():
    ap = argparse.ArgumentParser(description="Read-only web dashboard for the agent-memory vault.")
    ap.add_argument("vault", type=Path)
    ap.add_argument("--serve", type=int, metavar="PORT", required=True, help="port to serve on")
    ap.add_argument("--bind", default="0.0.0.0", help="address to listen on")
    args = ap.parse_args()
    if not (args.vault / "AGENTS.md").is_file():
        ap.error(f"{args.vault} doesn't look like the vault (no AGENTS.md)")
    serve(args.vault, args.serve, args.bind)


if __name__ == "__main__":
    main()
