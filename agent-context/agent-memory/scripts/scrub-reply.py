#!/usr/bin/env python3
"""Redact network identifiers and secrets from a local agent's markdown reply.

Usage: scrub-reply.py FILE [--aliases FILE] [--quarantine DIR]
Domains come from the SCRUB_DOMAINS env var (comma-separated).
"""

import argparse
import os
import re
import shutil
import sys
from pathlib import Path


def load_aliases(path: str) -> dict[str, str]:
    """Load alias mappings from a file. Returns {real_name: alias}.

    Format: one mapping per line, '<real-name> <alias>' separated by whitespace.
    Blank lines and lines starting with '#' are ignored.
    Any other line that doesn't split into exactly two fields raises ValueError.
    """
    aliases = {}
    try:
        content = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise ValueError(f"cannot read {path}: {e}") from e

    for lineno, line in enumerate(content.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split()
        if len(parts) != 2:
            raise ValueError(f"line {lineno}: expected 2 fields, got {len(parts)}")
        aliases[parts[0]] = parts[1]
    return aliases


def scrub(text: str, domains: list[str], aliases: dict[str, str] | None = None) -> tuple[str, dict[str, int]]:
    """Return (redacted_text, {category: count}) applying all redactions in order."""
    counts = {}

    def record(cat, n):
        if n:
            counts[cat] = counts.get(cat, 0) + n

    def sub(pattern, repl, cat, flags=0):
        nonlocal text
        text, n = re.subn(pattern, repl, text, flags=flags)
        record(cat, n)

    domains_by_len = sorted(domains, key=len, reverse=True)

    # 0. alias replacement (before private_key); a real name may carry a domain and a port
    if aliases:
        suffix = ""
        if domains:
            suffix = r"(?:\.(?:" + "|".join(re.escape(d.lower()) for d in domains_by_len) + r"))?"
        for real_name in sorted(aliases, key=len, reverse=True):
            alias_val = aliases[real_name]
            pattern = rf"(?<![A-Za-z0-9-]){re.escape(real_name.lower())}{suffix}(?::(\d{{1,5}})\b)?(?![A-Za-z0-9-])"

            def _alias_repl(m, alias_val=alias_val):
                if m.group(1) is None:
                    return alias_val
                record("port", 1)
                return f"{alias_val}:[REDACTED:port]"

            sub(pattern, _alias_repl, "alias", re.IGNORECASE)

    # 1. private_key blocks
    sub(r"-----BEGIN [^\n]*PRIVATE KEY-----[\s\S]*?-----END [^\n]*PRIVATE KEY-----", "[REDACTED:private_key]", "private_key")

    # 2. secrets: Bearer and PVEAPIToken first, so the generic NAME=value pattern doesn't double-match
    sub(r"\bBearer\s+\S+", "Bearer [REDACTED:secret]", "secret")
    sub(r"PVEAPIToken\s*=\s*\S+", "PVEAPIToken=[REDACTED:secret]", "secret")
    # NAME=value, or NAME: value with a space (YAML), on one line. Not image:tag
    # (valkey:8), not an empty NAME= followed by the next line, not public keys.
    sub(r"\b(?![A-Za-z0-9_-]*PUBLIC)([A-Za-z_][A-Za-z0-9_-]*(?:TOKEN|KEY|SECRET|PASSWORD)[A-Za-z0-9_-]*)"
        r"(?:[ \t]*=[ \t]*|:[ \t]+)(?=\S)(\S+)",
        r"\1=[REDACTED:secret]", "secret", re.IGNORECASE)

    # 3. MAC addresses, colon- or hyphen-separated
    sub(r"\b[0-9A-Fa-f]{2}([:-])(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}\b", "[REDACTED:mac]", "mac")

    # 4. IPv4 with optional /prefix and/or :port, excluding longer dotted numbers
    sub(r"(?<![\d.])(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})(?!\d|\.\d)(?:/\d{1,2})?(?::\d{1,5}\b)?", "[REDACTED:ipv4]", "ipv4")
    # 4b. partial IPv4 with placeholder octets (192.0.2.x, 10.0.x.x, 192.0.2.*)
    sub(r"(?<![\d.])\d{1,3}\.\d{1,3}\.(?:\d{1,3}|[xX*]{1,3})\.[xX*]{1,3}(?![\w*])(?:/\d{1,2})?", "[REDACTED:ipv4]", "ipv4")

    # 5. IPv6 (full form first, then compressed). Not after a word character or colon,
    # so colon-separated fields such as /etc/passwd lines (name:x:1001:1001::/home) don't match.
    sub(r"(?<![\w:])(?:"
        r"(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}"
        r"|(?:[0-9A-Fa-f]{1,4}:){1,7}:(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,6})?"
        r"|::(?:[0-9A-Fa-f]{1,4}:)?[0-9A-Fa-f]{1,4}"
        r")", "[REDACTED:ipv6]", "ipv6")

    # 6. domains and their subdomains, whole-name; a dot may be backslash-escaped, as in a regex
    for domain in domains_by_len:
        name = r"\\?\.".join(re.escape(label) for label in domain.lower().split("."))
        sub(rf"\b(?:[a-zA-Z0-9-]+\\?\.)*{name}\b", "[REDACTED:domain]", "domain", re.IGNORECASE)

    # 6b. usernames in home paths, except the agent user
    sub(r"(?<![\w/])/home/(?!agent/)[a-z_][a-z0-9_.-]*(?=/)", "/home/[REDACTED:user]", "user")

    # 7. port numbers after specific prefixes
    sub(r"(-p\s+|--port[=\s]+|\b[Pp]ort\s+)(\d{1,5})\b", r"\1[REDACTED:port]", "port")
    # 4-5 digit ports as host:port or port/tcp (shorter ones are image tags like postgres:16,
    # or standard ports like 22/tcp)
    sub(r"(?<=[A-Za-z\]])(:)(\d{4,5})\b(?![.\-:])", r"\1[REDACTED:port]", "port")
    sub(r"(?<![\w.:])(\d{4,5})(?=/(?:tcp|udp)\b)", "[REDACTED:port]", "port")

    return text, counts


def main():
    parser = argparse.ArgumentParser(description="Redact secrets and network IDs from a reply.")
    parser.add_argument("file", help="Path to the file to scrub")
    parser.add_argument("--aliases", help="Path to alias file")
    parser.add_argument("--quarantine", help="Move original to this dir, write redacted in place")
    args = parser.parse_args()

    domains = [d.strip() for d in os.environ.get("SCRUB_DOMAINS", "").split(",") if d.strip()]

    aliases_dict = None
    if args.aliases:
        try:
            aliases_dict = load_aliases(args.aliases)
        except ValueError as e:
            print(f"scrub-reply: error reading aliases: {e}", file=sys.stderr)
            sys.exit(2)

    try:
        path = Path(args.file)
        original_text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        print(f"scrub-reply: error reading {args.file}: {e}", file=sys.stderr)
        sys.exit(2)

    redacted, counts = scrub(original_text, domains, aliases_dict)

    # Summary line
    if counts:
        parts = ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
        total = sum(counts.values())
        print(f"scrub-reply: {total} redactions ({parts})", file=sys.stderr)
    else:
        print("scrub-reply: clean", file=sys.stderr)

    if args.quarantine:
        qdir = Path(args.quarantine)
        try:
            qdir.mkdir(parents=True, exist_ok=True)
            quarantine_path = qdir / path.name
            # Move original to quarantine dir
            shutil.copy2(path, quarantine_path)
            # Write redacted text in place
            path.write_text(redacted, encoding="utf-8")
        except OSError as e:
            print(f"scrub-reply: error quarantining: {e}", file=sys.stderr)
            sys.exit(2)
    else:
        sys.stdout.write(redacted)
        if redacted and not redacted.endswith("\n"):
            sys.stdout.write("\n")

    sys.exit(1 if counts else 0)


if __name__ == "__main__":
    main()