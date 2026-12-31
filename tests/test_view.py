from pathlib import Path
import json
import re
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                       / "plugins/daily-sidebar/skills/daily-sidebar/scripts"))
from view import export_tree, render_html


class ViewTests(unittest.TestCase):
    @staticmethod
    def snapshot(page):
        return json.loads(re.search('<script id="snapshot" type="application/json">(.+?)</script>',
                                    page, re.S).group(1))

    def test_safe_html_data(self):
        tree = {"days": [{"name": "</script><script>alert('x')</script>/* app */"}]}
        self.assertIsNone(self.snapshot(render_html()))
        page = render_html(tree)
        self.assertNotIn("<script>alert", page)
        self.assertEqual(self.snapshot(page), tree)
        self.assertEqual(page.count("</script>"), 3)
        self.assertIn("default-src 'none'", page)

    def test_private_export_and_update(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "projects.html"
            with patch("view.DATA", path.parent), patch("view.OFFLINE", path):
                for data in ({"days": []}, {"days": [{"name": "今天"}]}):
                    self.assertEqual(export_tree(data), path)
                    self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
                    self.assertEqual(self.snapshot(path.read_text()), data)
                    self.assertEqual(list(path.parent.iterdir()), [path])
