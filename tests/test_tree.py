import sys
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                       / "plugins/daily-sidebar/skills/daily-sidebar/scripts"))
from desktop import Desktop
from tree import load_tree


class Metadata(dict):
    def __getitem__(self, key):
        if key in ("preview", "turns", "title", "firstUserMessage"):
            raise AssertionError("不应访问正文或预览")
        return super().__getitem__(key)

    def get(self, key, default=None):
        return self[key] if key in self else default


def row(tid, day, hour, pid=None, name=None):
    return Metadata(id=tid, originator="Codex Desktop", source="vscode", section=None,
                    projectId=pid, cwd="/test", name=name, preview="不可读", turns=[],
                    title="不可读", updatedAt=int(datetime.combine(day, time(hour, 5)).timestamp()))


class TreeTests(unittest.TestCase):
    def stub(self, target, **kwargs):
        stub = patch("tree." + target, **kwargs)
        self.addCleanup(stub.stop)
        return stub.start()

    def setUp(self):
        self.today = date(2027, 1, 1)
        self.yesterday = self.today - timedelta(days=1)
        self.rows = []
        self.desktop = Desktop("owner", ("a", "b"), {
            "p1": {"name": "项目", "rootPaths": ["/private/location"]},
            "p2": {"name": "项目"},
        }, {}, set(), {"pin"})
        self.desktop.check_owner = Mock()
        self.binding = self.stub("BINDING")
        self.binding.read_text.return_value = '["first", "second"]'
        self.settings = self.stub("load_desktop", return_value=self.desktop)
        self.clock = self.stub("date", wraps=date)
        self.clock.today.return_value = self.today
        self.api = self.stub("Codex").return_value.__enter__.return_value
        self.api.pages.side_effect = self.pages

    def pages(self, method, **params):
        if method == "threadSection/list":
            return [{"id": "a", "name": "今天"}, {"id": "b", "name": "昨天"}]
        self.assertEqual(method, "thread/list")
        self.assertTrue(params["currentAccountOnly"])
        self.assertTrue(params["useStateDbOnly"])
        self.assertFalse(params["archived"])
        if "sectionId" in params:
            return []
        return sorted(self.rows, key=lambda r: -r["updatedAt"])

    def test_exact_shape_order_titles_and_identity(self):
        self.rows = [row("old", self.yesterday, 23, "p2", "昨天的会话"),
                     row("pin", self.today, 23), row("empty", self.today, 7, name=" "),
                     row("late", self.today, 9, "p1", "记录"),
                     row("new", self.today, 10, "p2", "  更新 "),
                     row("early", self.today, 8, "p2")]
        self.assertEqual(load_tree(), {"days": [
            {"name": "今天", "date": "2027-01-01", "projects": [
                {"id": "p2", "name": "项目 (2)", "threads": [
                    {"id": "new", "title": "更新", "time": "10:05", "rank": 1},
                    {"id": "early", "title": "未命名会话", "time": "08:05", "rank": 3}]},
                {"id": "p1", "name": "项目", "threads": [
                    {"id": "late", "title": "记录", "time": "09:05", "rank": 2}]},
                {"id": "", "name": "未分配项目", "threads": [
                    {"id": "empty", "title": "未命名会话", "time": "07:05", "rank": 4}]}]},
            {"name": "昨天", "date": "2026-12-31", "projects": [
                {"id": "p2", "name": "项目 (2)", "threads": [
                    {"id": "old", "title": "昨天的会话", "time": "23:05", "rank": 1}]}]},
        ]})
        self.api.call.assert_not_called()
        self.assertCountEqual(self.desktop.check_owner.call_args.args[0],
                              ["early", "late", "new", "empty", "old"])

    def test_empty_days_and_no_binding(self):
        self.assertEqual([day["projects"] for day in load_tree()["days"]], [[], []])
        self.binding.is_file.return_value = False
        with self.assertRaisesRegex(RuntimeError, "未绑定"):
            load_tree()

    def test_owner_mismatch_stops_before_return(self):
        self.rows = [row("x", self.today, 12)]
        self.desktop.check_owner.side_effect = RuntimeError("账号不符")
        with self.assertRaisesRegex(RuntimeError, "账号不符"):
            load_tree()

    def test_midnight_reloads_once(self):
        self.rows = [row("x", self.yesterday, 23)]
        self.clock.today.side_effect = [self.yesterday, self.today, self.today, self.today]
        days = load_tree()["days"]
        self.assertEqual(days[0]["projects"], [])
        self.assertEqual(days[1]["projects"][0]["threads"][0]["id"], "x")

    def test_unstable_settings_do_not_return_stale_data(self):
        self.settings.side_effect = [self.desktop, object(), self.desktop, object()]
        with self.assertRaisesRegex(RuntimeError, "正在变化"):
            load_tree()


if __name__ == "__main__":
    unittest.main()
