"""Tests for vault-dashboard.py, run against the example vault."""

import importlib.util
import shutil
import tempfile
from pathlib import Path
from unittest import TestCase

HERE = Path(__file__).resolve().parent
SCRIPT_PATH = HERE.parent / "vault-dashboard.py"
EXAMPLE = HERE.parent.parent / "example-vault"
spec = importlib.util.spec_from_file_location("vault_dashboard", SCRIPT_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class TestExampleVault(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = {p: p.read_bytes() for p in EXAMPLE.rglob("*") if p.is_file()}
        cls.page = mod.render(EXAMPLE)

    def test_parses_tasks_and_notes(self):
        doc = mod.parse_doc(EXAMPLE / "active" / "photo-backup.md", "active/photo-backup.md")
        self.assertEqual(len(doc["tasks"]), 5)
        self.assertEqual(sum(t["done"] for t in doc["tasks"]), 1)
        self.assertEqual(doc["meta"]["depends_on"], ["storage-upgrade"])
        self.assertEqual(doc["notes"][0]["who"], "local-agent, via cloud-agent")

    def test_counts(self):
        # 6 open tasks across both efforts: 5 now, 1 backburner
        self.assertIn("<b>2</b><span>Active efforts", self.page)
        self.assertIn("<b>5</b><span>Open tasks", self.page)
        self.assertIn("<b>1</b><span>Backburner", self.page)
        self.assertIn("<b>1</b><span>Briefs out", self.page)
        self.assertIn("<b>1</b><span>Replies waiting", self.page)

    def test_links(self):
        self.assertIn('href="#doc-storage-upgrade"', self.page)
        self.assertIn('id="doc-photo-library"', self.page)
        self.assertIn("last change", self.page)  # example vault isn't its own git repo
        self.assertNotIn("wl dead", self.page)

    def test_never_writes(self):
        after = {p: p.read_bytes() for p in EXAMPLE.rglob("*") if p.is_file()}
        self.assertEqual(after, self.before)


class TestEdgeCases(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name) / "v"
        shutil.copytree(EXAMPLE, self.vault)

    def tearDown(self):
        self.tmp.cleanup()

    def test_escapes_html(self):
        (self.vault / "active" / "evil.md").write_text(
            "---\nname: evil\ndescription: <script>alert(1)</script>\n---\n"
            "## Tasks\n- [ ] <img src=x onerror=alert(1)> [[missing]]\n"
        )
        page = mod.render(self.vault)
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("<img", page)
        self.assertIn("&lt;img src=x", page)
        self.assertIn("wl dead", page)

    def test_multiline_frontmatter(self):
        meta, _ = mod.parse_frontmatter(
            ["---", "name: p", "description: first part", "  second part", "aliases:", "  - a", "  - b", "---"]
        )
        self.assertEqual(meta["description"], "first part second part")
        self.assertEqual(meta["aliases"], ["a", "b"])

    def test_fenced_tasks_ignored(self):
        (self.vault / "active" / "fence.md").write_text(
            "---\nname: fence\n---\n## Tasks\n```\n- [ ] not a task\n```\n- [ ] real task\n"
        )
        doc = mod.parse_doc(self.vault / "active" / "fence.md", "active/fence.md")
        self.assertEqual([t["text"] for t in doc["tasks"]], ["real task"])
