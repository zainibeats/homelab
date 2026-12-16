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

    def test_cli_quarantine_exit1(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            src = Path(tmpdir) / "reply.md"
            qdir = Path(tmpdir) / "quarantine"
            src.write_text("Secret API_KEY=abc123 and IP 192.0.2.1\n", encoding="utf-8")

            result = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), str(src), "--domains", "example.com"],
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
                [sys.executable, str(SCRIPT_PATH), str(src), "--domains", "example.com",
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
                [sys.executable, str(SCRIPT_PATH), str(src), "--domains", "example.com",
                 "--quarantine", str(qdir)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0)
            # File should stay untouched (no quarantine dir created for clean file)
            self.assertEqual(src.read_text(encoding="utf-8"), original_content)