#!/usr/bin/env python3
"""Report-only lint for the agent-memory vault.

Usage: vault-lint.py VAULT_DIR [--max-bytes N] [--stale-days N] [--hosts a,b]
Never edits anything. Hosts may also come from the VAULT_LINT_HOSTS env var
(comma-separated); both sources are combined.

Output: one finding per line on stdout, '<check>\\t<relative path>\\t<detail>',
sorted by check then path. Then on stderr 'vault-lint: N findings' or
'vault-lint: clean'. Exit 0 if clean, 1 if any finding, 2 on error.

Checks (exact names): frontmatter, broken_link, orphan, oversize, all_done,
stale_handoff, identifier.
"""

import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

FENCE_RE = re.compile(r"^\s*(```+)")
INLINE_CODE_RE = re.compile(r"`([^`\n]*)`")
# Wikilink [[target]], [[target|text]] and [[target#heading]]. The target is
# everything before '|' or '#'; group 1 holds it.
LINK_RE = re.compile(r"\[\[([^|\]#]+?)(?:\|[^\]]*)?(?:\#[^\]]*)?\]\]")

IPV4_RE = re.compile(r"(?<![\d.])(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})(?!\d|\.\d)")
MAC_COLON_RE = re.compile(r"\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b")
MAC_DASH_RE = re.compile(r"\b(?:[0-9A-Fa-f]{2}-){5}[0-9A-Fa-f]{2}\b")

ORPHAN_DIRS = ("areas/", "topics/", "active/")


def collect_files(vault_dir):
    """All *.md under vault_dir, skipping paths with a .git/.obsidian component.

    Returns sorted [(Path, relative_path_str)].
    """
    files = []
    for path in sorted(vault_dir.rglob("*.md")):
        relparts = path.relative_to(vault_dir).parts
        if any(part in (".git", ".obsidian") for part in relparts):
            continue
        files.append((path, str(path.relative_to(vault_dir))))
    return files


def strip_code(text_lines):
    """Remove fenced code blocks and inline code spans; line count preserved."""
    out = []
    fenced = False
    for line in text_lines:
        if FENCE_RE.match(line):
            fenced = not fenced
            out.append("")
            continue
        if fenced:
            out.append("")
        else:
            out.append(INLINE_CODE_RE.sub("", line))
    return out


def parse_frontmatter(text_lines):
    """Return (keys, body_start); keys is None when frontmatter is missing.

    Frontmatter runs from a first line '---' to the next line '---'.
    body_start is the 0-based index of the first body line (or 0 if none).
    """
    if not text_lines or text_lines[0].strip() != "---":
        return None, len(text_lines)
    for i in range(1, len(text_lines)):
        if text_lines[i].strip() == "---":
            keys = set()
            for fm_line in text_lines[1:i]:
                m = re.match(r"^\s*([A-Za-z][\w-]*)\s*:", fm_line)
                if m:
                    keys.add(m.group(1).lower())
            return keys, i + 1
    # Unterminated block counts as missing frontmatter.
    return None, len(text_lines)


def git_ct(vault_dir: Path, relpath: str):
    """Last-commit epoch for a path via git, or None when unavailable."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(vault_dir), "log", "-1", "--format=%ct", "--", relpath],
            capture_output=True,
            text=True,
        )
    except OSError:
        return None
    stamp = proc.stdout.strip()
    if proc.returncode == 0 and stamp.isdigit():
        return int(stamp)
    return None


def host_patterns(hosts):
    """Compile whole-word, case-insensitive regexes for each host name."""
    patterns = []
    seen = set()
    for host in hosts:
        key = host.lower()
        if host and key not in seen:
            seen.add(key)
            patterns.append((host, re.compile(rf"\b{re.escape(key)}\b", re.IGNORECASE)))
    return patterns


def lint_vault(vault_dir, max_bytes=16000, stale_days=7, hosts=None):
    """Return findings as (check, relative_path, detail), sorted.

    ``hosts`` defaults to an empty list. ``now_ts``, when given, is the epoch
    used for mtime-based stale_handoff comparisons.
    """
    vault_dir = Path(vault_dir)
    files = collect_files(vault_dir)
    basenames = {p.stem for p, _ in files}

    host_res = host_patterns([] if hosts is None else list(hosts))

    findings = []
    inbound_targets = set()   # every [[target]] seen anywhere
    note_files = []           # (relpath, path) for notes outside handoff/
    now_ts = time.time()

    for path, relpath in files:
        parts = relpath.split("/")
        top_dir = parts[0]
        is_handoff = top_dir == "handoff"
        if top_dir == "mirrors":
            continue  # read-only copies of other repos: linkable, not linted
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            continue

        if not is_handoff:
            note_files.append((relpath, path))

        keys, body_start = parse_frontmatter(lines)
        if not is_handoff:
            if keys is None:
                findings.append(("frontmatter", relpath, "missing frontmatter"))
            else:
                required = ["name", "description"]
                rest = relpath[len("active/"):]
                if relpath.startswith("active/") and "/" not in rest:
                    # Directly in active/
                    required.extend(["status", "updated"])
                for key in required:
                    if key not in keys:
                        findings.append(("frontmatter", relpath, f"missing {key}"))

        body_lines = lines[body_start:]
        stripped_body = strip_code(body_lines)
        # Original 1-based line numbers of each body line.
        for lineno, line in enumerate(stripped_body, start=body_start + 1):
            if not line:
                continue
            for m in LINK_RE.finditer(line):
                target = m.group(1).strip()
                inbound_targets.add(target)
                if target not in basenames:
                    findings.append(("broken_link", relpath, f"line {lineno}: [[{target}]]"))
            # identifiers (never print the matched value itself)
            for _ in IPV4_RE.finditer(line):
                findings.append(("identifier", relpath, f"line {lineno}: ipv4"))
            if MAC_COLON_RE.search(line) or MAC_DASH_RE.search(line):
                findings.append(("identifier", relpath, f"line {lineno}: mac"))
            for _, host_re in host_res:
                if host_re.search(line):
                    findings.append(("identifier", relpath, f"line {lineno}: host"))

        size = path.stat().st_size
        if not is_handoff:
            # oversize (note files only)
            if size > max_bytes:
                findings.append(("oversize", relpath, f"{size} bytes"))

            if len(parts) == 2 and parts[0] == "active":
                has_done = any(re.search(r"-\s*\[x\]", line) for line in stripped_body)
                has_open = any(re.search(r"-\s*\[\s\]", line) for line in stripped_body)
                if has_done and not has_open:
                    findings.append(("all_done", relpath, "every task is ticked"))

        if top_dir == "handoff" and len(parts) > 1 and parts[1] in ("briefs", "replies"):
            ts = git_ct(vault_dir, relpath)
            if ts is None:
                ts = path.stat().st_mtime
            days = max(0, int((now_ts - ts) // 86400))
            if days > stale_days:
                findings.append(("stale_handoff", relpath, f"{days} days old"))

    # orphans: notes in areas/, topics/ or active/ no other file links to
    for relpath, path in note_files:
        if any(relpath.startswith(d) for d in ORPHAN_DIRS):
            if path.stem not in inbound_targets:
                findings.append(("orphan", relpath, "no inbound links"))

    findings.sort(key=lambda f: (f[0], f[1]))
    return findings


def main():
    parser = argparse.ArgumentParser(description="Report-only vault lint.")
    parser.add_argument("vault_dir", help="Directory to scan")
    parser.add_argument("--max-bytes", type=int, default=16000)
    parser.add_argument("--stale-days", type=int, default=7)
    parser.add_argument("--hosts", help="Comma-separated host names (also from VAULT_LINT_HOSTS)")
    args = parser.parse_args()

    hosts = []
    if args.hosts:
        hosts.extend(args.hosts.split(","))
    env_hosts = os.environ.get("VAULT_LINT_HOSTS", "")
    if env_hosts:
        hosts.extend(env_hosts.split(","))
    hosts = [h.strip() for h in hosts if h.strip()]

    path = Path(args.vault_dir)
    if not path.is_dir():
        print(f"vault-lint: error: '{args.vault_dir}' is missing or not a directory",
              file=sys.stderr)
        sys.exit(2)

    findings = lint_vault(path, max_bytes=args.max_bytes, stale_days=args.stale_days, hosts=hosts)

    for check, relpath, detail in findings:
        print(f"{check}\t{relpath}\t{detail}")

    if findings:
        print(f"vault-lint: {len(findings)} findings", file=sys.stderr)
        sys.exit(1)
    else:
        print("vault-lint: clean", file=sys.stderr)
        sys.exit(0)



if __name__ == "__main__":
    main()