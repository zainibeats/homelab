#!/usr/bin/env python3
"""Render the agent-memory vault as one read-only HTML dashboard.

Never writes to the vault. Standard library only.

  vault-dashboard.py <vault> --out dashboard.html     # write the page once
  vault-dashboard.py <vault> --serve 8080             # rebuild on every request
"""

import argparse
import datetime as dt
import html
import http.server
import re
import subprocess
import sys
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


def inline(text, known):
    """Escape, then render `code`, **bold**, [[links]] and [text](url)."""
    parts = re.split(r"(`[^`]+`)", text)
    out = []
    for part in parts:
        if part.startswith("`") and part.endswith("`") and len(part) > 1:
            out.append(f"<code>{esc(part[1:-1])}</code>")
            continue
        s = esc(part)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)

        def wiki(m):
            target, _, alias = m.group(1).partition("|")
            label = alias or target
            stem = target.split("#")[0].split("/")[-1]
            if stem in known.get("anchored", ()):
                return f'<a class="wl" href="#doc-{esc(stem)}">{label}</a>'
            if stem in known.get("all", ()):
                return f'<span class="wl">{label}</span>'
            return f'<span class="wl dead" title="no such note">{label}</span>'

        s = re.sub(r"\[\[([^\]]+)\]\]", wiki, s)
        s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" rel="noreferrer">\1</a>', s)
        out.append(s)
    return "".join(out)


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


def is_backburner(task):
    return "backburner" in task["text"].lower()


# ---------- page ----------

def render(vault):
    now = dt.datetime.now(dt.timezone.utc)
    today = now.date()
    docs = collect(vault)
    commit_at, commit_subject = last_commit(vault)

    active = [d for d in docs if d["folder"] == "active"]
    library = [d for d in docs if d["folder"] in ("areas", "topics")]
    briefs = [d for d in docs if d["rel"].startswith("handoff/briefs/")]
    replies = [d for d in docs if d["rel"].startswith("handoff/replies/")]
    # Wiki links jump to notes shown on the page; other existing notes render as plain names.
    known = {"all": {d["stem"] for d in docs}, "anchored": {d["stem"] for d in active + library}}

    open_tasks = [(d, t) for d in active for t in d["tasks"] if not t["done"]]
    backburner = [(d, t) for d, t in open_tasks if is_backburner(t)]
    now_tasks = [(d, t) for d, t in open_tasks if not is_backburner(t)]
    notes = sorted(
        ((d, n) for d in docs for n in d["notes"]),
        key=lambda x: x[1]["date"], reverse=True,
    )[:40]

    def badge(text, kind=""):
        return f'<span class="badge {kind}">{esc(text)}</span>'

    # Active efforts
    cards = []
    for d in sorted(active, key=lambda d: str(d["meta"].get("updated", "")), reverse=True):
        m = d["meta"]
        total = len(d["tasks"])
        done = sum(t["done"] for t in d["tasks"])
        pct = int(100 * done / total) if total else 0
        upd = m.get("updated", "")
        age = days_since(upd, today)
        badges = [badge(m.get("status", "?"), "st-" + esc(m.get("status", "")))]
        if m.get("owner"):
            badges.append(badge(m["owner"], "owner"))
        if age is not None and age > STALE_DAYS:
            badges.append(badge(f"stale {age}d", "warn"))
        deps = m.get("depends_on") or []
        if isinstance(deps, str):
            deps = [deps]
        dep_html = ""
        if deps:
            dep_html = '<div class="deps">waits on ' + ", ".join(
                inline(f"[[{x}]]", known) for x in deps) + "</div>"
        open_list = "".join(
            f'<li class="task{" bb" if is_backburner(t) else ""}" style="margin-left:{t["indent"]}em">'
            f'{inline(t["text"], known)}</li>'
            for t in d["tasks"] if not t["done"]
        ) or '<li class="muted">No open tasks</li>'
        done_list = "".join(
            f'<li class="task done" style="margin-left:{t["indent"]}em">{inline(t["text"], known)}</li>'
            for t in d["tasks"] if t["done"]
        )
        recent = "".join(
            f'<li><span class="date">{esc(n["date"])}</span> {badge(n["who"], "who") if n["who"] else ""} '
            f'{inline(n["text"], known)}</li>'
            for n in sorted(d["notes"], key=lambda n: n["date"], reverse=True)[:5]
        )
        cards.append(f"""
<article class="card" id="doc-{esc(d['stem'])}" data-search="{esc((d['stem'] + ' ' + str(m.get('description', ''))).lower())}">
  <header>
    <h3>{esc(d['stem'])}</h3>
    <div class="badges">{''.join(badges)}</div>
  </header>
  <p class="desc">{inline(str(m.get('description', '')), known)}</p>
  {dep_html}
  <div class="progress" title="{done} of {total} tasks done"><div style="width:{pct}%"></div></div>
  <div class="meta">{done}/{total} done &middot; updated {esc(upd or '?')}</div>
  <details open><summary>Open tasks ({total - done})</summary><ul>{open_list}</ul></details>
  {f'<details><summary>Done ({done})</summary><ul>{done_list}</ul></details>' if done else ''}
  {f'<details><summary>Recent notes</summary><ul class="notes">{recent}</ul></details>' if recent else ''}
</article>""")

    def task_rows(items):
        if not items:
            return '<p class="muted">None.</p>'
        rows = "".join(
            f'<li data-search="{esc((d["stem"] + " " + t["text"]).lower())}">'
            f'<a class="src" href="#doc-{esc(d["stem"])}">{esc(d["stem"])}</a> {inline(t["text"], known)}</li>'
            for d, t in items
        )
        return f'<ul class="flat">{rows}</ul>'

    note_rows = "".join(
        f'<li data-search="{esc((d["stem"] + " " + n["text"]).lower())}">'
        f'<span class="date">{esc(n["date"])}</span> '
        f'<a class="src" href="#doc-{esc(d["stem"])}">{esc(d["stem"])}</a> '
        f'{badge(n["who"], "who") if n["who"] else ""} {inline(n["text"], known)}</li>'
        for d, n in notes
    ) or '<li class="muted">No notes.</li>'

    def handoff_rows(items, kind):
        if not items:
            return f'<p class="muted">No {kind}.</p>'
        return '<ul class="flat">' + "".join(
            f'<li><code>{esc(d["stem"])}</code> {esc(d["meta"].get("description", ""))}'
            f' <span class="muted">({ago(d["mtime"], now)})</span></li>'
            for d in items
        ) + "</ul>"

    lib_rows = "".join(
        f'<tr id="doc-{esc(d["stem"])}" data-search="{esc((d["stem"] + " " + str(d["meta"].get("description", ""))).lower())}">'
        f'<td><code>{esc(d["rel"])}</code></td><td>{esc(d["meta"].get("status", ""))}</td>'
        f'<td>{esc(d["meta"].get("updated", ""))}</td><td>{inline(str(d["meta"].get("description", "")), known)}</td></tr>'
        for d in sorted(library, key=lambda d: d["rel"])
    )

    stats = [
        ("Active efforts", len(active)),
        ("Open tasks", len(now_tasks)),
        ("Backburner", len(backburner)),
        ("Briefs out", len(briefs)),
        ("Replies waiting", len(replies)),
    ]
    stat_html = "".join(f'<div class="stat"><b>{v}</b><span>{esc(k)}</span></div>' for k, v in stats)
    if commit_at:
        sync = f"last vault commit {ago(commit_at, now)}: {esc(commit_subject)}"
    else:  # no git (e.g. in the container): newest file change instead
        newest = max((d["mtime"] for d in docs), default=None)
        sync = f"last change {ago(newest, now)}"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Agent memory</title>
<style>
:root {{
  --bg: #f6f5f1; --panel: #ffffff; --ink: #1d1d1b; --muted: #6b6a66; --line: #e3e1da;
  --accent: #2f6f5e; --accent-soft: #e2efe9; --warn: #a3541b; --warn-soft: #f8e7da; --code: #f0eee8;
}}
@media (prefers-color-scheme: dark) {{
  :root {{
    --bg: #151614; --panel: #1e201d; --ink: #e8e6df; --muted: #9a988f; --line: #2f322d;
    --accent: #7cc4ad; --accent-soft: #233a32; --warn: #e4a06d; --warn-soft: #3a2a1d; --code: #2a2c28;
  }}
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--bg); color: var(--ink);
  font: 15px/1.5 ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif; }}
header.top {{ position: sticky; top: 0; z-index: 2; background: var(--bg); border-bottom: 1px solid var(--line);
  padding: 14px 24px; display: flex; flex-wrap: wrap; gap: 12px 24px; align-items: center; }}
header.top h1 {{ margin: 0; font-size: 18px; letter-spacing: .01em; }}
header.top .sync {{ color: var(--muted); font-size: 13px; }}
nav a {{ color: var(--ink); text-decoration: none; margin-right: 14px; font-size: 14px; }}
nav a:hover {{ color: var(--accent); }}
input[type=search] {{ margin-left: auto; padding: 7px 10px; border: 1px solid var(--line); border-radius: 8px;
  background: var(--panel); color: var(--ink); min-width: 220px; }}
main {{ padding: 20px 24px 60px; max-width: 1400px; margin: 0 auto; }}
.stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; margin-bottom: 28px; }}
.stat {{ background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; }}
.stat b {{ display: block; font-size: 26px; font-variant-numeric: tabular-nums; }}
.stat span {{ color: var(--muted); font-size: 13px; }}
h2 {{ font-size: 15px; text-transform: uppercase; letter-spacing: .08em; color: var(--muted); margin: 34px 0 12px; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(380px, 1fr)); gap: 16px; }}
.card {{ background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: 16px 18px; }}
.card header {{ display: flex; justify-content: space-between; gap: 8px; align-items: baseline; }}
.card h3 {{ margin: 0; font-size: 16px; }}
.desc {{ margin: 6px 0 8px; color: var(--muted); font-size: 14px; }}
.deps {{ font-size: 13px; color: var(--warn); margin-bottom: 8px; }}
.badges {{ display: flex; gap: 4px; flex-wrap: wrap; justify-content: flex-end; }}
.badge {{ font-size: 11px; padding: 1px 7px; border-radius: 99px; background: var(--code); color: var(--muted); white-space: nowrap; }}
.badge.st-active {{ background: var(--accent-soft); color: var(--accent); }}
.badge.warn {{ background: var(--warn-soft); color: var(--warn); }}
.badge.who {{ font-family: ui-monospace, monospace; }}
.progress {{ height: 5px; background: var(--code); border-radius: 99px; overflow: hidden; }}
.progress div {{ height: 100%; background: var(--accent); }}
.meta {{ font-size: 12px; color: var(--muted); margin: 4px 0 6px; }}
details {{ margin-top: 6px; }}
summary {{ cursor: pointer; font-size: 13px; font-weight: 600; }}
ul {{ margin: 6px 0; padding-left: 18px; }}
li {{ margin: 3px 0; font-size: 14px; }}
li.task.done {{ color: var(--muted); text-decoration: line-through; text-decoration-color: var(--line); }}
li.task.bb {{ color: var(--muted); }}
ul.flat {{ list-style: none; padding: 0; }}
ul.flat li {{ background: var(--panel); border: 1px solid var(--line); border-radius: 8px; padding: 8px 12px; margin: 6px 0; }}
a.src {{ font-size: 12px; font-family: ui-monospace, monospace; color: var(--accent); text-decoration: none; margin-right: 6px; }}
a.wl {{ color: var(--accent); text-decoration: none; border-bottom: 1px dotted var(--accent); }}
.wl.dead {{ color: var(--muted); text-decoration: line-through; }}
span.wl {{ border-bottom: none; color: inherit; font-weight: 500; }}
code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: .88em; background: var(--code);
  padding: 1px 4px; border-radius: 4px; overflow-wrap: anywhere; }}
.date {{ font-family: ui-monospace, monospace; font-size: 12px; color: var(--muted); margin-right: 4px; }}
.muted {{ color: var(--muted); }}
.cols {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
@media (max-width: 800px) {{ .cols {{ grid-template-columns: 1fr; }} .grid {{ grid-template-columns: 1fr; }} }}
table {{ width: 100%; border-collapse: collapse; background: var(--panel); border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }}
td {{ padding: 8px 12px; border-top: 1px solid var(--line); font-size: 14px; vertical-align: top; }}
.hidden {{ display: none !important; }}
:target {{ outline: 2px solid var(--accent); outline-offset: 2px; }}
</style>
</head>
<body>
<header class="top">
  <h1>Agent memory</h1>
  <span class="sync">{sync} &middot; rendered {now:%Y-%m-%d %H:%M} UTC</span>
  <nav><a href="#active">Active</a><a href="#now">Open</a><a href="#backburner">Backburner</a><a href="#notes">Notes</a><a href="#handoff">Handoff</a><a href="#library">Library</a></nav>
  <input type="search" id="q" placeholder="Filter…" autocomplete="off">
</header>
<main>
<section class="stats">{stat_html}</section>

<h2 id="active">Active efforts</h2>
<div class="grid">{''.join(cards) or '<p class="muted">No active files.</p>'}</div>

<div class="cols">
  <section><h2 id="now">Open tasks</h2>{task_rows(now_tasks)}</section>
  <section><h2 id="backburner">Backburner</h2>{task_rows(backburner)}</section>
</div>

<h2 id="notes">Recent notes</h2>
<ul class="flat">{note_rows}</ul>

<h2 id="handoff">Handoff</h2>
<div class="cols">
  <section><h3>Briefs out</h3>{handoff_rows(briefs, "briefs")}</section>
  <section><h3>Replies waiting</h3>{handoff_rows(replies, "replies")}</section>
</div>

<h2 id="library">Areas and topics</h2>
<table><tbody>{lib_rows}</tbody></table>
</main>
<script>
const q = document.getElementById('q');
q.addEventListener('input', () => {{
  const v = q.value.trim().toLowerCase();
  document.querySelectorAll('[data-search]').forEach(el => {{
    el.classList.toggle('hidden', v !== '' && !el.dataset.search.includes(v) && !el.textContent.toLowerCase().includes(v));
  }});
}});
</script>
</body>
</html>
"""


def serve(vault, port, bind):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.split("?")[0] not in ("/", "/index.html"):
                self.send_error(404)
                return
            try:
                body = render(vault).encode("utf-8")
                code = 200
            except Exception as e:  # show the error, keep serving
                body = f"<pre>render failed: {esc(e)}</pre>".encode("utf-8")
                code = 500
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, fmt, *args):
            sys.stderr.write("vault-dashboard: " + fmt % args + "\n")

    httpd = http.server.ThreadingHTTPServer((bind, port), Handler)
    print(f"vault-dashboard: serving {vault} on {bind}:{port}", file=sys.stderr)
    httpd.serve_forever()


def main():
    ap = argparse.ArgumentParser(description="Read-only HTML dashboard for the agent-memory vault.")
    ap.add_argument("vault", type=Path)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--out", type=Path, help="write the page to this file")
    g.add_argument("--serve", type=int, metavar="PORT", help="serve the page, rebuilt per request")
    ap.add_argument("--bind", default="0.0.0.0", help="address to listen on with --serve")
    args = ap.parse_args()
    if not (args.vault / "AGENTS.md").is_file():
        ap.error(f"{args.vault} doesn't look like the vault (no AGENTS.md)")
    if args.out:
        args.out.write_text(render(args.vault), encoding="utf-8")
        print(f"vault-dashboard: wrote {args.out}", file=sys.stderr)
    else:
        serve(args.vault, args.serve, args.bind)


if __name__ == "__main__":
    main()
