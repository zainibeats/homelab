"""Tests for scrub-reply.py."""

import importlib.util
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase

# Import scrub from the hyphenated script file
SCRIPT_DIR = Path(__file__).resolve().parent.parent
SCRIPT_PATH = SCRIPT_DIR / "scrub-reply.py"
spec = importlib.util.spec_from_file_location("scrub_reply", SCRIPT_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
scrub = mod.scrub


class TestScrub(TestCase):

    def test_private_key(self):
        text = "-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----"
        result, counts = scrub(text, [])
        self.assertIn("[REDACTED:private_key]", result)
        self.assertNotIn("BEGIN", result)
        self.assertEqual(counts.get("private_key"), 1)

    def test_secret(self):
        # API_KEY=value
        text = "API_KEY=abc123"
        result, counts = scrub(text, [])
        self.assertIn("[REDACTED:secret]", result)
        self.assertNotIn("abc123", result)
        self.assertEqual(counts.get("secret"), 1)

        # PVEAPIToken=value
        text2 = "PVEAPIToken=user@realm=pass"
        result2, counts2 = scrub(text2, [])
        self.assertIn("[REDACTED:secret]", result2)
        self.assertNotIn("user@realm", result2)

        # Bearer token
        text3 = "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9"
        result3, counts3 = scrub(text3, [])
        self.assertIn("[REDACTED:secret]", result3)
        self.assertNotIn("eyJhbGci", result3)

    def test_mac(self):
        text = "Device MAC is 00:11:22:33:44:55 and alt aa-bb-cc-dd-ee-ff"
        result, counts = scrub(text, [])
        self.assertIn("[REDACTED:mac]", result)
        self.assertNotIn("00:11:22", result)
        self.assertNotIn("aa-bb-cc", result)
        self.assertEqual(counts.get("mac"), 2)

    def test_ipv4(self):
        text = "Server at 192.0.2.1 and backup 198.51.100.2 with port :8080"
        result, counts = scrub(text, [])
        self.assertIn("[REDACTED:ipv4]", result)
        self.assertNotIn("192.0.2.1", result)
        self.assertNotIn("198.51.100.2", result)

        # With /prefix
        text2 = "Net 203.0.113.0/24"
        result2, counts2 = scrub(text2, [])
        self.assertIn("[REDACTED:ipv4]", result2)
        self.assertNotIn("203.0.113", result2)

    def test_ipv6(self):
        text = "Address 2001:db8::1 and fe80::abc"
        result, counts = scrub(text, [])
        self.assertIn("[REDACTED:ipv6]", result)
        self.assertNotIn("2001:db8", result)

    def test_domain(self):
        text = "Visit example.com and www.example.com and sub.deep.example.com"
        result, counts = scrub(text, ["example.com"])
        self.assertIn("[REDACTED:domain]", result)
        self.assertNotIn("example.com", result.lower())
        # notexample.com should NOT be matched
        text2 = "notexample.com is fine"
        result2, counts2 = scrub(text2, ["example.com"])
        self.assertEqual(result2, text2)

    def test_domain_backslash_escaped(self):
        # A domain inside a regex, as in `grep 'git\.example\.com'`
        result, counts = scrub(r"grep 'git\.example\.com' access.log", ["example.com"])
        self.assertNotIn("example", result)
        self.assertEqual(counts.get("domain"), 1)

    def test_home_username(self):
        result, counts = scrub("Read /home/alice/homelab/README.md and ~/x", [])
        self.assertIn("/home/[REDACTED:user]/homelab/README.md", result)
        self.assertNotIn("alice", result)
        self.assertEqual(counts.get("user"), 1)

    def test_home_agent_and_bare_home_kept(self):
        text = "/home/agent/.ssh and /home/ and the home folder"
        result, counts = scrub(text, ["example.com"])
        self.assertEqual(result, text)
        self.assertEqual(counts, {})

    def test_port(self):
        text = "-p 8080 and port 443 and Port 22 and --port 9000"
        result, counts = scrub(text, [])
        self.assertIn("[REDACTED:port]", result)
        self.assertNotIn("8080", result)
        self.assertNotIn("443", result)

    def test_realistic_reply_line(self):
        text = "SSH to Pi (192.0.2.31:4547): Permission denied"
        result, counts = scrub(text, [])
        self.assertIn("[REDACTED:ipv4]", result)
        self.assertNotIn("192.0.2.31", result)
        # Port should not survive either (swallowed by ipv4 match or port rule)
        self.assertNotIn("4547", result)

    def test_markdown_table_ip(self):
        text = "| Host | 192.0.2.5 |\n|------|------------|\n"
        result, counts = scrub(text, [])
        self.assertIn("[REDACTED:ipv4]", result)
        self.assertNotIn("192.0.2.5", result)

    def test_markdown_table_mac(self):
        text = "| MAC | 00:AA:BB:CC:DD:EE |\n|-----|-------------------|\n"
        result, counts = scrub(text, [])
        self.assertIn("[REDACTED:mac]", result)
        self.assertNotIn("00:AA", result.upper())

    def test_negatives_stay_unchanged(self):
        negatives = [
            "pi 1.10.0",
            "Node v24.24.0",
            "12:55:51 UTC",
            "1.2.3.4.5",
            "notexample.com",
            "PROXMOX_API_TOKEN is set",
            "a" * 40,  # git SHA (40 hex chars)
        ]
        for neg in negatives:
            result, counts = scrub(neg, ["example.com"])
            self.assertEqual(result, neg, f"Should be unchanged: {neg!r}")

    def test_leak_fixes(self):
        # IPv4 followed by period
        text = "SSH to 192.0.2.31."
        result, counts = scrub(text, ["example.com"])
        self.assertEqual(result, "SSH to [REDACTED:ipv4].")

        # IPv4 followed by colon and space (not a port)
        text = "host 192.0.2.31: refused"
        result, counts = scrub(text, ["example.com"])
        self.assertEqual(result, "host [REDACTED:ipv4]: refused")

        # Secret with lowercase name and colon separator
        text = "api_key: abc123"
        result, counts = scrub(text, ["example.com"])
        self.assertEqual(result, "api_key=[REDACTED:secret]")

        # Domain in uppercase
        text = "Visit WWW.EXAMPLE.COM"
        result, counts = scrub(text, ["example.com"])
        self.assertEqual(result, "Visit [REDACTED:domain]")

        # IPv6 with groups on both sides of :: followed by space (not colon)
        text = "addr 2001:db8::abcd:1 up"
        result, counts = scrub(text, ["example.com"])
        self.assertEqual(result, "addr [REDACTED:ipv6] up")

        # Two IPv4 addresses on same line
        text = "a 192.0.2.1 b 192.0.2.2"
        result, counts = scrub(text, ["example.com"])
        self.assertEqual(counts.get("ipv4"), 2)

    def test_partial_ipv4(self):
        cases = {
            "LAN is 192.0.2.x here": "LAN is [REDACTED:ipv4] here",
            "range 10.0.x.x/16 ok": "range [REDACTED:ipv4] ok",
            "allow 192.0.2.* now": "allow [REDACTED:ipv4] now",
            "subnet 192.0.2.X.": "subnet [REDACTED:ipv4].",
        }
        for text, want in cases.items():
            result, counts = scrub(text, ["example.com"])
            self.assertEqual(result, want, text)
            self.assertEqual(counts.get("ipv4"), 1, text)
        for neg in ["pi 1.10.0", "v1.2.3.xyz", "node 24.1.x"]:
            result, counts = scrub(neg, ["example.com"])
            self.assertEqual(result, neg, f"Should be unchanged: {neg!r}")

    def test_passwd_line_not_ipv6(self):
        text = "local-worker:x:1001:1001::/srv/local-worker:/usr/sbin/nologin"
        result, counts = scrub(text, ["example.com"])
        self.assertEqual(result, text)
        # Real addresses after a space or bracket are still caught
        result, counts = scrub("ping fe80::1 and [2001:db8::1]:22", ["example.com"])
        self.assertEqual(counts.get("ipv6"), 2)

    def test_cli_quarantine_exit1(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            src = Path(tmpdir) / "reply.md"
            qdir = Path(tmpdir) / "quarantine"
            src.write_text("Secret API_KEY=abc123 and IP 192.0.2.1\n", encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), str(src)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 1)

        # Now with --quarantine
        with tempfile.TemporaryDirectory() as tmpdir:
            src = Path(tmpdir) / "reply.md"
            qdir = Path(tmpdir) / "quarantine"
            src.write_text("Secret API_KEY=abc123 and IP 192.0.2.1\n", encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), str(src),
                 "--quarantine", str(qdir)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 1)
            # Original moved to quarantine
            qfile = qdir / "reply.md"
            self.assertTrue(qfile.exists())
            qtext = qfile.read_text(encoding="utf-8")
            self.assertIn("API_KEY=abc123", qtext)
            # Redacted file in place
            newtext = src.read_text(encoding="utf-8")
            self.assertNotIn("abc123", newtext)
            self.assertIn("[REDACTED:secret]", newtext)

    def test_cli_quarantine_exit0_clean(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            src = Path(tmpdir) / "reply.md"
            qdir = Path(tmpdir) / "quarantine"
            original_content = "Just a normal reply with no secrets.\n"
            src.write_text(original_content, encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), str(src),
                 "--quarantine", str(qdir)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0)
            # File should stay untouched (no quarantine dir created for clean file)
            self.assertEqual(src.read_text(encoding="utf-8"), original_content)

    def test_secret_false_positives(self):
        for text in [
            "image: valkey:8-bookworm@sha256:abcdef0123",  # image tag, not KEY: value
            "CF_API_KEY=\nNEXT=1",  # empty value never takes the next line
            "WIREGUARD_PUBLIC_KEY=xyz",  # public keys aren't secrets
        ]:
            result, counts = scrub(text, ["example.com"])
            self.assertEqual(result, text)
            self.assertNotIn("secret", counts)
        result, _ = scrub("api_key: abc123 and WIREGUARD_PRIVATE_KEY=xyz", ["example.com"])
        self.assertNotIn("abc123", result)
        self.assertNotIn("xyz", result)

    def test_host_port_and_proto_port(self):
        result, counts = scrub("curl http://influxdb:8086/ping; ->8086/tcp", ["example.com"])
        self.assertNotIn("8086", result)
        self.assertEqual(counts.get("port"), 2)
        # Short tags and clock times stay
        text = "postgres:16 and redis:7 at 10:30"
        self.assertEqual(scrub(text, ["example.com"])[0], text)

    def test_alias_plain_name(self):
        aliases = {"alpha-node": "host-a", "beta-box": "host-b"}
        text = "Connect to alpha-node and beta-box"
        result, counts = scrub(text, ["example.test"], aliases)
        self.assertIn("host-a", result)
        self.assertIn("host-b", result)
        self.assertNotIn("alpha-node", result)
        self.assertNotIn("beta-box", result)
        self.assertEqual(counts.get("alias"), 2)

    def test_alias_case_insensitive(self):
        aliases = {"alpha-node": "host-a"}
        text = "Connect to ALPHA-NODE"
        result, counts = scrub(text, ["example.test"], aliases)
        self.assertIn("host-a", result)
        self.assertNotIn("ALPHA-NODE", result)

    def test_alias_fqdn(self):
        aliases = {"alpha-node": "host-a"}
        text = "Connect to alpha-node.example.test"
        result, counts = scrub(text, ["example.test"], aliases)
        self.assertIn("host-a", result)
        self.assertNotIn("alpha-node", result)
        self.assertNotIn("[REDACTED:domain]", result)

    def test_alias_whole_name_only(self):
        aliases = {"alpha-node": "host-a"}
        text = "alpha-node2 and xalpha-node are fine"
        result, counts = scrub(text, ["example.test"], aliases)
        self.assertEqual(result, text)
        self.assertNotIn("alias", counts)

    def test_alias_no_aliases_arg(self):
        # Existing callers with two args must still work
        text = "Connect to alpha-node.example.test"
        result, counts = scrub(text, ["example.test"])
        self.assertIn("[REDACTED:domain]", result)
        self.assertNotIn("alpha-node", result.lower())

    def test_load_aliases_basic(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("# comment line\n")
            f.write("\n")
            f.write("alpha-node host-a\n")
            f.write("beta-box   host-b\n")
            path = f.name
        try:
            result = mod.load_aliases(path)
            self.assertEqual(result["alpha-node"], "host-a")
            self.assertEqual(result["beta-box"], "host-b")
            self.assertEqual(len(result), 2)
        finally:
            os.unlink(path)

    def test_load_aliases_raises_on_three_fields(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("alpha-node host-a extra\n")
            path = f.name
        try:
            with self.assertRaises(ValueError):
                mod.load_aliases(path)
        finally:
            os.unlink(path)

    def test_cli_with_aliases_flag(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            src = Path(tmpdir) / "reply.md"
            alias_file = Path(tmpdir) / "aliases.txt"
            src.write_text("Connect to alpha-node\n", encoding="utf-8")
            alias_file.write_text("alpha-node host-a\n", encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), str(src), "--aliases", str(alias_file)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("host-a", result.stdout)

    def test_cli_missing_alias_file_exits2(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            src = Path(tmpdir) / "reply.md"
            src.write_text("Connect to alpha-node\n", encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), str(src), "--aliases", "/nonexistent/path.txt"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("error reading aliases", result.stderr)

    def test_alias_with_backslash(self):
        # An alias containing a backslash should be inserted literally,
        # not interpreted as a regex replacement group.
        aliases = {"alpha-node": r"h\1x"}
        text = "Connect to alpha-node"
        result, counts = scrub(text, ["example.test"], aliases)
        self.assertIn(r"h\1x", result)
        self.assertNotIn("alpha-node", result)

    def test_alias_with_port(self):
        aliases = {"alpha-node": "host-a"}
        text = "Connect to alpha-node:2222"
        result, counts = scrub(text, ["example.test"], aliases)
        self.assertIn("host-a:[REDACTED:port]", result)
        self.assertNotIn("2222", result)
        self.assertEqual(counts.get("alias"), 1)
        self.assertEqual(counts.get("port"), 1)

    def test_alias_fqdn_with_port(self):
        aliases = {"alpha-node": "host-a"}
        text = "Connect to alpha-node.example.test:8006"
        result, counts = scrub(text, ["example.test"], aliases)
        self.assertIn("host-a:[REDACTED:port]", result)
        self.assertNotIn("8006", result)

    def test_load_aliases_error_no_line_content(self):
        # The ValueError message must not contain the line's text (hostname leak)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("alpha-node host-a extra\n")
            path = f.name
        try:
            with self.assertRaises(ValueError) as ctx:
                mod.load_aliases(path)
            msg = str(ctx.exception)
            self.assertNotIn("alpha-node", msg)
            self.assertIn("expected 2 fields", msg)
        finally:
            os.unlink(path)