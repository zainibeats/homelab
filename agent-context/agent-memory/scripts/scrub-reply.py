#!/usr/bin/env python3
"""Redact network identifiers and secrets from a local agent's markdown reply.

Usage: scrub-reply.py FILE [--domains a.com,b.org] [--aliases FILE] [--quarantine DIR]
Domains may also come from the SCRUB_DOMAINS env var (comma-separated).
Aliases may be given via --aliases or the SCRUB_ALIASES env var.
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
        counts[cat] = counts.get(cat, 0) + n

    # 0. alias replacement (before private_key)
    if aliases:
        for real_name in sorted(aliases.keys(), key=len, reverse=True):
            escaped_real = re.escape(real_name.lower())
            if domains:
                domain_parts = "|".join(re.escape(d.lower()) for d in sorted(domains, key=len, reverse=True))
                suffix = rf"(?:\.(?:{domain_parts}))?"
            else:
                suffix = ""
            port_suffix = r"(?::(\d{1,5})\b)?"
            pattern = rf"(?<![A-Za-z0-9-]){escaped_real}{suffix}{port_suffix}(?![A-Za-z0-9-])"
            alias_val = aliases[real_name]

            def _alias_repl(m):
                if m.group(1) is not None:
                    return f"{alias_val}:[REDACTED:port]"
                return alias_val

            # Count port matches from original text before substitution
            port_count = sum(1 for m in re.finditer(pattern, text, flags=re.IGNORECASE) if m.group(1))
            text, n = re.subn(pattern, _alias_repl, text, flags=re.IGNORECASE)
            if n:
                record("alias", n)
            if port_count:
                record("port", port_count)

    # 1. private_key blocks
    pattern = r"-----BEGIN [^\n]*PRIVATE KEY-----[\s\S]*?-----END [^\n]*PRIVATE KEY-----"
    text, n = re.subn(pattern, "[REDACTED:private_key]", text)
    if n:
        record("private_key", n)

    # 2. secrets
    # Bearer tokens (before name-based pattern so "Bearer TOKEN=..." isn't double-matched)
    text, n = re.subn(r"\bBearer\s+\S+", "Bearer [REDACTED:secret]", text)
    if n:
        record("secret", n)

    # PVEAPIToken (special form before generic KEY/TOKEN/SECRET/PASSWORD pattern)
    text, n = re.subn(
        r"PVEAPIToken\s*=\s*\S+", "PVEAPIToken=[REDACTED:secret]", text
    )
    if n:
        record("secret", n)

    # Generic NAME=value where NAME contains TOKEN/KEY/SECRET/PASSWORD (case-insensitive)
    text, n = re.subn(
        r"([A-Za-z_][A-Za-z0-9_-]*(?:TOKEN|KEY|SECRET|PASSWORD)[A-Za-z0-9_-]*)\s*(?:=|:)\s*(\S+)",
        r"\1=[REDACTED:secret]",
        text,
        flags=re.IGNORECASE,
    )
    if n:
        record("secret", n)

    # 3. MAC addresses (colon-separated or hyphen-separated)
    text, n = re.subn(
        r"\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b", "[REDACTED:mac]", text
    )
    if n:
        record("mac", n)

    text, n = re.subn(
        r"\b(?:[0-9A-Fa-f]{2}-){5}[0-9A-Fa-f]{2}\b", "[REDACTED:mac]", text
    )
    if n:
        record("mac", n)

    # 4. IPv4 with optional /prefix and/or :port, excluding longer dotted numbers
    text, n = re.subn(
        r"(?<![\d.])(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})(?!\d|\.\d)(?:/\d{1,2})?(?::\d{1,5}\b)?",
        "[REDACTED:ipv4]",
        text,
    )
    if n:
        record("ipv4", n)

    # 4b. Partial IPv4 with placeholder octets (192.0.2.x, 10.0.x.x, 192.0.2.*)
    text, n = re.subn(
        r"(?<![\d.])\d{1,3}\.\d{1,3}\.(?:\d{1,3}|[xX*]{1,3})\.[xX*]{1,3}(?![\w*])(?:/\d{1,2})?",
        "[REDACTED:ipv4]",
        text,
    )
    if n:
        record("ipv4", n)

    # 5. IPv6 addresses (at least two colons, at least one hex group of 1-4 chars)
    # Order matters: full form first, then compressed forms
    # Not after a word character or colon, so colon-separated fields such as
    # /etc/passwd lines (name:x:1001:1001::/home) aren't mistaken for addresses.
    ipv6_pattern = (
        r"(?<![\w:])(?:"
        r"(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}"          # full 8-group form
        r"|(?:[0-9A-Fa-f]{1,4}:){1,7}:(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,6})?"  # compressed with groups on both sides of ::
        r"|::(?:[0-9A-Fa-f]{1,4}:)?[0-9A-Fa-f]{1,4}"          # leading :: form
        r")"
    )
    text, n = re.subn(ipv6_pattern, "[REDACTED:ipv6]", text)
    if n:
        record("ipv6", n)

    # 6. domains (each domain and its subdomains, case-insensitive, whole-name)
    for domain in sorted(domains, key=len, reverse=True):
        escaped = re.escape(domain.lower())
        pattern = rf"\b(?:[a-zA-Z0-9-]+\.)*{escaped}\b"
        text, n = re.subn(pattern, "[REDACTED:domain]", text, flags=re.IGNORECASE)
        if n:
            record("domain", n)

    # 7. port numbers after specific prefixes
    text, n = re.subn(
        r"(-p\s+|--port[=\s]+|\b[Pp]ort\s+)(\d{1,5})\b", r"\1[REDACTED:port]", text
    )
    if n:
        record("port", n)

    return text, counts


def main():
    parser = argparse.ArgumentParser(description="Redact secrets and network IDs from a reply.")
    parser.add_argument("file", help="Path to the file to scrub")
    parser.add_argument("--domains", help="Comma-separated domains (also from SCRUB_DOMAINS env)")
    parser.add_argument("--aliases", help="Path to alias file (also from SCRUB_ALIASES env)")
    parser.add_argument("--quarantine", help="Move original to this dir, write redacted in place")
    args = parser.parse_args()

    # Collect domains
    domain_strs = []
    if args.domains:
        domain_strs.extend(args.domains.split(","))
    env_domains = os.environ.get("SCRUB_DOMAINS", "")
    if env_domains:
        domain_strs.extend(env_domains.split(","))
    domains = [d.strip() for d in domain_strs if d.strip()]

    # Collect aliases
    alias_path = args.aliases or os.environ.get("SCRUB_ALIASES", "")
    aliases_dict = None
    if alias_path:
        try:
            aliases_dict = load_aliases(alias_path)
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

    if args.quarantine is None:
        # Print to stdout when not quarantining
        sys.stdout.write(redacted)
        if redacted and not redacted.endswith("\n"):
            sys.stdout.write("\n")

    sys.exit(1 if counts else 0)


if __name__ == "__main__":
    main()