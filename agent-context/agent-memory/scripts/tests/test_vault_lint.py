"""Tests for vault-lint.py."""

import importlib.util
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import TestCase

# Import lint from the hyphenated script file (same trick as test_scrub_reply)
SCRIPT_DIR = Path(__file__).resolve().parent.parent
SCRIPT_PATH = SCRIPT_DIR / "vault-lint.py"
spec = importlib.util.spec_from_file_location("vault_lint", SCRIPT_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def run_cli(vault_dir, *extra_args, env=None):
    """Run the CLI on a vault dir and return the CompletedProcess."""
    cmd = [sys.executable, str(SCRIPT_PATH), str(vault_dir), *extra_args]
    return subprocess.run(cmd, capture_output=True, text=True, env=env)


def findings_from(result):
    lines = [ln for ln in result.stdout.splitlines() if ln.strip()]
    return [tuple(ln.split("\t")) for ln in lines]


CLEAN_AREAS_A = """---
name: Area note
description: an area with outbound links
updated: 2024-01-01
status: active
---

See [[b]] and [[x]] for context.
"""

CLEAN_TOPICS_B = """---
name: Topic note
description: a topic linked from elsewhere
---

References [[a]].
"""

CLEAN_ACTIVE_X = """---
name: Active task note
description: the single active file
status: in-progress
updated: 2024-02-01
---

- [ ] finish the report
"""


def build_clean_vault(tmpdir):
    """A vault that must come out clean, per the brief's example.

    areas/a.md links [[b]] and [[x]]; topics/b.md links [[a]] so x gets an
    inbound link too; active/x.md has all four frontmatter keys and one open
    task (so all_done cannot fire).
    """
    root = Path(tmpdir)
    (root / "areas").mkdir()
    (root / "topics").mkdir()
    (root / "active").mkdir()
    (root / "areas" / "a.md").write_text(CLEAN_AREAS_A, encoding="utf-8")
    (root / "topics" / "b.md").write_text(CLEAN_TOPICS_B, encoding="utf-8")
    (root / "active" / "x.md").write_text(CLEAN_ACTIVE_X, encoding="utf-8")
    return root


class TestVaultLint(TestCase):

    def test_clean_vault(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            build_clean_vault(tmpdir)
            result = run_cli(tmpdir)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertIn("vault-lint: clean", result.stderr)

    def test_broken_link_fires(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            a = root / "areas" / "a.md"
            # Keep both good links so no other check fires; add one bogus link.
            a.write_text(CLEAN_AREAS_A.replace(
                "See [[b]] and [[x]] for context.",
                "See [[b]] and [[x]] for context.\n\nAlso see [[nonexistent]].\n",
            ), encoding="utf-8")
            result = run_cli(tmpdir)
            self.assertEqual(result.returncode, 1)
            new_a = a.read_text(encoding="utf-8")
            expected_line = new_a.splitlines().index("Also see [[nonexistent]].") + 1
            self.assertIn(("broken_link", "areas/a.md", f"line {expected_line}: [[nonexistent]]"),
                          findings_from(result))

    def test_frontmatter_fires(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            b = root / "topics" / "b.md"
            # Drop the description key; a still links b so no orphan fires.
            b.write_text(CLEAN_TOPICS_B.replace("description: a topic linked from elsewhere\n", ""),
                        encoding="utf-8")
            result = run_cli(tmpdir)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(findings_from(result),
                             [("frontmatter", "topics/b.md", "missing description")])

    def test_frontmatter_direct_active_needs_status_updated(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            x = root / "active" / "x.md"
            text = CLEAN_ACTIVE_X.replace("status: in-progress\n", "")
            # a still links b and x, so the file keeps its inbound link.
            (root / "areas" / "a.md").write_text(CLEAN_AREAS_A, encoding="utf-8")
            x.write_text(text, encoding="utf-8")
            result = run_cli(tmpdir)
            self.assertEqual(result.returncode, 1)
            names = {f[2] for f in findings_from(result)}
            self.assertIn("missing status", names)

    def test_orphan_fires(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            # Rework the links so areas/a.md receives nothing, while b and x
            # still do (a -> b and x; b -> x).
            # a still links b and x (so b keeps its inbound link); only the
            # link back to a disappears, orphaning areas/a.md.
            (root / "topics" / "b.md").write_text(
                CLEAN_TOPICS_B.replace("References [[a]].", "References [[x]]."),
                encoding="utf-8")
            result = run_cli(tmpdir)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(findings_from(result),
                             [("orphan", "areas/a.md", "no inbound links")])

    def test_oversize_fires(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            result = run_cli(tmpdir, "--max-bytes", "10")
            self.assertEqual(result.returncode, 1)
            found = [f for f in findings_from(result) if f[0] == "oversize"]
            paths = {f[1] for f in found}
            # Every note file is bigger than 10 bytes.
            self.assertEqual(paths, {"areas/a.md", "topics/b.md", "active/x.md"})
            detail = next(f[2] for f in found if f[1] == "topics/b.md")
            self.assertRegex(detail, r"^\d+ bytes$")

    def test_all_done_fires(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            x = root / "active" / "x.md"
            # a links b and x so x still has an inbound link.
            (root / "areas" / "a.md").write_text(CLEAN_AREAS_A, encoding="utf-8")
            x.write_text(CLEAN_ACTIVE_X.replace("- [ ] finish the report", "- [x] finish the report"),
                        encoding="utf-8")
            result = run_cli(tmpdir)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(findings_from(result),
                             [("all_done", "active/x.md", "every task is ticked")])

    def test_stale_handoff_uses_mtime(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            briefs = root / "handoff" / "briefs"
            briefs.mkdir(parents=True)
            brief = briefs / "old-brief.md"
            brief.write_text("An old handoff brief.\n", encoding="utf-8")
            ten_days_ago = time.time() - 10 * 86400
            os.utime(brief, (ten_days_ago, ten_days_ago))
            result = run_cli(tmpdir)
            self.assertEqual(result.returncode, 1)
            findings = [f for f in findings_from(result) if f[0] == "stale_handoff"]
            self.assertEqual(len(findings), 1)
            check, relpath, detail = findings[0]
            self.assertEqual(check, "stale_handoff")
            self.assertEqual(relpath, "handoff/briefs/old-brief.md")
            self.assertRegex(detail, r"^\d+ days old$")

    def test_stale_handoff_respects_stale_days(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            (root / "handoff" / "briefs").mkdir(parents=True)
            brief = root / "handoff" / "briefs" / "old-brief.md"
            brief.write_text("An old handoff brief.\n", encoding="utf-8")
            ten_days_ago = time.time() - 10 * 86400
            os.utime(brief, (ten_days_ago, ten_days_ago))
            result = run_cli(tmpdir, "--stale-days", "20")
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")

    def test_identifier_fires_and_hides_values(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            b = root / "topics" / "b.md"
            b.write_text(CLEAN_TOPICS_B + "\nConnect via 192.0.2.5 to alpha-node; nic aa-bb-cc-dd-ee-ff.\n",
                        encoding="utf-8")
            result = run_cli(tmpdir, "--hosts", "alpha-node")
            self.assertEqual(result.returncode, 1)
            lines = findings_from(result)
            kinds = {f[2].rsplit(": ", 1)[-1] for f in lines if f[0] == "identifier"}
            self.assertEqual(kinds, {"ipv4", "mac", "host"})
            # The matched values themselves must never appear in the output.
            self.assertNotIn("192.0.2.5", result.stdout)
            self.assertNotIn("aa-bb-cc-dd-ee-ff", result.stdout.lower())
            self.assertNotIn("alpha-node", result.stdout.lower())

    def test_hosts_from_env_and_flag_combine(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            a = root / "areas" / "a.md"
            a.write_text(CLEAN_AREAS_A + "\nReach beta-box, gamma and delta for deploys.\n",
                        encoding="utf-8")
            env = os.environ.copy()
            # beta-box is duplicated between flag and env; gamma too; delta
            # comes from the env var alone.
            env["VAULT_LINT_HOSTS"] = "gamma,delta"
            result = run_cli(tmpdir, "--hosts", "beta-box,gamma", env=env)
            self.assertEqual(result.returncode, 1)
            host_findings = [f for f in findings_from(result)
                            if f[0] == "identifier" and f[2].endswith(": host")]
            # beta-box/gamma are deduped across flag and env; delta comes from
            # the env var alone. All three match the single line above.
            self.assertEqual(len(host_findings), 3)
            for check, relpath, detail in host_findings:
                self.assertEqual(relpath, "areas/a.md")
                self.assertRegex(detail, r"^line \d+: host$")

    def test_code_blocks_and_spans_ignored(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            b = root / "topics" / "b.md"
            b.write_text(CLEAN_TOPICS_B + """\n```
IP 192.0.2.5 bad [[nonexistent]] host alpha-node
```

Inline spans too: `[[notreal]]` and `192.0.2.6` stay hidden.\n""",
                        encoding="utf-8")
            result = run_cli(tmpdir, "--hosts", "alpha-node")
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")

    def test_alias_link_forms_resolve(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            b = root / "topics" / "b.md"
            # [[note|text]] and [[note#heading]] must resolve to note.md.
            b.write_text(CLEAN_TOPICS_B + "\nSee [[a|the area note]] and [[b#tasks].\n",
                        encoding="utf-8")
            result = run_cli(tmpdir)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")

    def test_git_and_obsidian_skipped(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            obs = root / ".obsidian" / "notes.md"
            obs.parent.mkdir(parents=True)
            obs.write_text("---\nname: bad\n---\nSee [[nonexistent]] and 192.0.2.5.\n", encoding="utf-8")
            gitdir = root / "areas" / ".git" / "hooks"
            gitdir.mkdir(parents=True)
            (gitdir / "pre-commit.md").write_text("[[nonexistent]] 192.0.2.5\n", encoding="utf-8")
            result = run_cli(tmpdir)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")

    def test_missing_vault_dir_exits_2(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            result = run_cli(Path(tmpdir) / "no-such-dir")
            self.assertEqual(result.returncode, 2)

    def test_non_directory_vault_dir_exits_2(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            afile = Path(tmpdir) / "file.md"
            afile.write_text("not a directory\n", encoding="utf-8")
            result = run_cli(afile)
            self.assertEqual(result.returncode, 2)

    def test_output_sorted_by_check_then_path(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            # broken_link in areas/a.md and all_done in active/x.md.
            a = root / "areas" / "a.md"
            a.write_text(CLEAN_AREAS_A + "\nSee [[missing]] too.\n", encoding="utf-8")
            x = root / "active" / "x.md"
            x.write_text(CLEAN_ACTIVE_X.replace("- [ ] finish the report", "- [x] done"), encoding="utf-8")
            result = run_cli(tmpdir)
            self.assertEqual(result.returncode, 1)
            lines = findings_from(result)
            self.assertEqual(lines, sorted(lines))

    def test_lint_vault_direct_call(self):
        # Import-by-path usage, not via the CLI.
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            findings = mod.lint_vault(str(root))
            self.assertEqual(findings, [])
            (root / "topics" / "b.md").write_text(
                CLEAN_TOPICS_B + "\nIP 192.0.2.5.\n", encoding="utf-8")
            findings = mod.lint_vault(str(root))
            kinds = {f[0] for f in findings}
            self.assertIn("identifier", kinds)

    def test_mirrors_skipped_but_linkable(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = build_clean_vault(tmpdir)
            (root / "mirrors" / "oci").mkdir(parents=True)
            # No frontmatter, an IP and oversize: all ignored under mirrors/.
            (root / "mirrors" / "oci" / "oci-host.md").write_text(
                "IP 192.0.2.5\n" + "x" * 17000, encoding="utf-8")
            (root / "topics" / "b.md").write_text(
                CLEAN_TOPICS_B + "\nSee [[oci-host]].\n", encoding="utf-8")
            result = run_cli(tmpdir)
            self.assertEqual(result.returncode, 0, result.stdout)



if __name__ == "__main__":
    import unittest
    unittest.main()