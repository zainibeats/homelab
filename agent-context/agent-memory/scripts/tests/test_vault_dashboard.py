"""Tests for vault-dashboard.py."""

import importlib.util
import tempfile
from pathlib import Path
from unittest import TestCase

SCRIPT_PATH = Path(__file__).resolve().parent.parent / "vault-dashboard.py"
spec = importlib.util.spec_from_file_location("vault_dashboard", SCRIPT_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

EFFORT = """---
name: effort
description: An effort <script>alert(1)</script>
status: active
owner: claude-code
depends_on: [other]
updated: 2020-01-01
---
# Effort

## Tasks
- [ ] Do the thing with `code` and [[other]]
- [ ] Backburner: later <img src=x onerror=alert(1)>
- [x] Done already
```
- [ ] not a task, inside a fence
```

## Notes
- 2026-12-18 [pi] A note pointing at [[missing]]
"""


class TestVaultDashboard(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        v = Path(self.tmp.name)
        (v / "AGENTS.md").write_text("contract\n")
        (v / "active").mkdir()
        (v / "areas").mkdir()
        (v / "handoff" / "briefs").mkdir(parents=True)
        (v / "active" / "effort.md").write_text(EFFORT)
        (v / "areas" / "other.md").write_text("---\nname: other\ndescription: An area\n---\n# Other\n")
        (v / "handoff" / "briefs" / "20261218-1.md").write_text("---\nname: 20261218-1\ndescription: A brief\n---\n")
        self.vault = v
        self.before = {p: p.read_bytes() for p in v.rglob("*") if p.is_file()}
        self.page = mod.render(v)

    def tearDown(self):
        self.tmp.cleanup()

    def test_parses_tasks_and_notes(self):
        doc = mod.parse_doc(self.vault / "active" / "effort.md", "active/effort.md")
        self.assertEqual(len(doc["tasks"]), 3)
        self.assertEqual(sum(t["done"] for t in doc["tasks"]), 1)
        self.assertEqual(doc["meta"]["depends_on"], ["other"])
        self.assertEqual(doc["notes"][0]["who"], "pi")

    def test_counts(self):
        self.assertIn("<b>1</b><span>Open tasks", self.page)
        self.assertIn("<b>1</b><span>Backburner", self.page)
        self.assertIn("<b>1</b><span>Briefs out", self.page)
        self.assertIn("stale", self.page)

    def test_escapes_html(self):
        self.assertNotIn("<script>alert", self.page)
        self.assertNotIn("<img", self.page)
        self.assertIn("&lt;img src=x", self.page)

    def test_links(self):
        self.assertIn('href="#doc-other"', self.page)
        self.assertIn('wl dead', self.page)  # [[missing]]

    def test_never_writes(self):
        after = {p: p.read_bytes() for p in self.vault.rglob("*") if p.is_file()}
        self.assertEqual(after, self.before)
