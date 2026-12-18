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


def get(vault, path):
    code, page = mod.route(vault, path)
    return code, page


class TestExampleVault(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = {p: p.read_bytes() for p in EXAMPLE.rglob("*") if p.is_file()}
        cls.code, cls.page = get(EXAMPLE, "/")

    def test_parses_tasks_and_notes(self):
        doc = mod.parse_doc(EXAMPLE / "active" / "photo-backup.md", "active/photo-backup.md")
        self.assertEqual(len(doc["tasks"]), 5)
        self.assertEqual(sum(t["done"] for t in doc["tasks"]), 1)
        self.assertEqual(doc["meta"]["depends_on"], ["storage-upgrade"])
        self.assertEqual(doc["notes"][0]["who"], "local-agent, via cloud-agent")

    def test_dashboard(self):
        self.assertEqual(self.code, 200)
        self.assertIn("2 active · 1 brief out · 1 reply waiting", self.page)
        self.assertIn('href="/effort/photo-backup"', self.page)
        self.assertIn("1/5", self.page)
        self.assertIn("waits on storage-upgrade", self.page)
        self.assertIn("last change", self.page)  # example vault isn't its own git repo

    def test_dashboard_drops_old_sections(self):
        for gone in ("Areas and topics", "Open tasks", "Recent notes", 'type="search"'):
            self.assertNotIn(gone, self.page)

    def test_everything_starts_closed(self):
        for path in ("/", "/effort/photo-backup"):
            self.assertNotIn("<details open", get(EXAMPLE, path)[1])

    def test_backburner(self):
        self.assertIn("<summary>Backburner (1)</summary>", self.page)
        self.assertIn("alert when a nightly dump is missing", self.page)

    def test_handoff(self):
        # The example brief has no reply yet; the example reply's brief is gone.
        self.assertIn('href="/brief/20260112-1"', self.page)
        self.assertIn("waiting", self.page)
        self.assertIn('href="/reply/20260111-2-local-agent"', self.page)
        self.assertIn('st-done">done', self.page)

    def test_effort_page(self):
        code, page = get(EXAMPLE, "/effort/photo-backup")
        self.assertEqual(code, 200)
        self.assertIn('<h1 class="title">photo-backup</h1>', page)
        self.assertIn('class="desc">Offsite copy', page)
        self.assertIn("<summary>Open tasks (4)</summary>", page)
        self.assertIn("<summary>Done (1)</summary>", page)
        self.assertIn("<summary>Notes (2)</summary>", page)
        self.assertIn('<a href="/effort/storage-upgrade">', page)

    def test_brief_page(self):
        code, page = get(EXAMPLE, "/brief/20260112-1")
        self.assertEqual(code, 200)
        self.assertIn("<h3>Steps</h3>", page)
        self.assertIn('<li value="2">Restore the newest', page)
        self.assertNotIn("Brief 20260112-1: photo database", page)  # H1 replaced by the name

    def test_reply_page(self):
        code, page = get(EXAMPLE, "/reply/20260111-2-local-agent")
        self.assertEqual(code, 200)
        self.assertIn('status <span class="st st-done">done', page)

    def test_not_found(self):
        for path in ("/effort/nope", "/effort/AGENTS", "/brief/..%2F..%2FAGENTS", "/effort/../AGENTS.md",
                     "/areas/homelab", "/favicon.ico"):
            self.assertEqual(get(EXAMPLE, path)[0], 404, path)

    def test_never_writes(self):
        for path in ("/", "/effort/photo-backup", "/brief/20260112-1"):
            get(EXAMPLE, path)
        after = {p: p.read_bytes() for p in EXAMPLE.rglob("*") if p.is_file()}
        self.assertEqual(after, self.before)


class TestEdgeCases(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmp.name) / "v"
        shutil.copytree(EXAMPLE, self.vault)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        (self.vault / rel).write_text(text)

    def test_reply_pairs_with_brief(self):
        self.write("handoff/replies/20260112-1-local-agent.md",
                   "---\nname: 20260112-1-local-agent\n---\nstatus: blocked\n")
        page = get(self.vault, "/")[1]
        self.assertIn('href="/reply/20260112-1-local-agent">reply in: <span class="st st-blocked">blocked', page)
        self.assertEqual(page.count('href="/reply/20260112-1-local-agent"'), 1)
        brief = get(self.vault, "/brief/20260112-1")[1]
        self.assertIn('href="/reply/20260112-1-local-agent"', brief)

    def test_effort_order(self):
        self.write("active/stuck.md", "---\nname: stuck\nstatus: blocked\nupdated: 2025-01-01\n---\n")
        self.write("active/finished.md", "---\nname: finished\nstatus: done\nupdated: 2027-01-01\n---\n")
        page = get(self.vault, "/")[1]
        order = [page.index(f'href="/effort/{s}"') for s in ("stuck", "photo-backup", "storage-upgrade", "finished")]
        self.assertEqual(order, sorted(order))
        self.assertIn('class="row dim" href="/effort/finished"', page)
        self.assertIn("3 active", page)  # blocked counts, done doesn't

    def test_empty_vault(self):
        empty = Path(self.tmp.name) / "empty"
        empty.mkdir()
        (empty / "AGENTS.md").write_text("# contract\n")
        code, page = get(empty, "/")
        self.assertEqual(code, 200)
        self.assertIn("No active efforts.", page)
        self.assertIn("Backburner (0)", page)

    def test_escapes_html(self):
        self.write("active/evil.md",
                   "---\nname: evil\ndescription: <script>alert(1)</script>\n---\n"
                   "## Tasks\n- [ ] <img src=x onerror=alert(1)> [[missing]]\n")
        for path in ("/", "/effort/evil"):
            page = get(self.vault, path)[1]
            self.assertNotIn("<script>alert", page)
            self.assertNotIn("<img", page)
        page = get(self.vault, "/effort/evil")[1]
        self.assertIn("&lt;img src=x", page)
        self.assertIn('<span class="wl">missing</span>', page)  # no page: plain text

    def test_markdown_code_block_escaped(self):
        self.write("handoff/briefs/20260113-1.md",
                   "---\nname: 20260113-1\n---\n# T\n```\n<b>raw</b>\n- [ ] not a task\n```\n")
        page = get(self.vault, "/brief/20260113-1")[1]
        self.assertIn("<pre><code>&lt;b&gt;raw&lt;/b&gt;\n- [ ] not a task</code></pre>", page)

    def test_inline_emphasis(self):
        out = mod.inline("say *not* or _not_, ~~old~~, keep snake_case_name and 2 * 3 * 4", {})
        self.assertIn("say <em>not</em> or <em>not</em>, <del>old</del>", out)
        self.assertIn("snake_case_name and 2 * 3 * 4", out)

    def test_multiline_frontmatter(self):
        meta, _ = mod.parse_frontmatter(
            ["---", "name: p", "description: first part", "  second part", "aliases:", "  - a", "  - b", "---"]
        )
        self.assertEqual(meta["description"], "first part second part")
        self.assertEqual(meta["aliases"], ["a", "b"])

    def test_fenced_tasks_ignored(self):
        self.write("active/fence.md", "---\nname: fence\n---\n## Tasks\n```\n- [ ] not a task\n```\n- [ ] real task\n")
        doc = mod.parse_doc(self.vault / "active" / "fence.md", "active/fence.md")
        self.assertEqual([t["text"] for t in doc["tasks"]], ["real task"])
