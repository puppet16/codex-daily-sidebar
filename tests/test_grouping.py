import sys
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                       / "plugins/daily-sidebar/skills/daily-sidebar/scripts"))
from desktop import Desktop
from grouping import apply_moves, layout


def row(tid, day, hour=0, sid=None, **changes):
    return dict({
        "id": tid, "originator": "Codex Desktop", "source": "vscode",
        "cwd": "/work/app", "section": {"id": sid} if sid else None,
        "updatedAt": int(datetime.combine(day, time(hour)).timestamp()),
    }, **changes)


class Server:
    def __init__(self, rows):
        self.rows = rows
        self.sections = {"a": "今天", "b": "昨天"}
        self.moved = []

    def pages(self, method, **params):
        if method == "threadSection/list":
            return iter(dict(id=i, name=name) for i, name in self.sections.items())
        assert method == "thread/list" and params["currentAccountOnly"] and not params["archived"]
        if "sectionId" in params:
            return (r for r in self.rows if (r["section"] or {}).get("id") == params["sectionId"])
        if "includedThreadIds" in params:
            return (r for r in self.rows if r["id"] in params["includedThreadIds"])
        return iter(sorted(self.rows, key=lambda r: -r["updatedAt"]))

    def call(self, method, threadId, sectionId, beforeThreadId):
        assert method == "thread/section/move"
        index = next(i for i, r in enumerate(self.rows) if r["id"] == threadId)
        item = self.rows.pop(index)
        item["section"] = {"id": sectionId} if sectionId else None
        dest = next((i for i, r in enumerate(self.rows) if r["id"] == beforeThreadId), len(self.rows))
        self.rows.insert(dest, item)
        self.moved.append(threadId)


class GroupingTests(unittest.TestCase):
    def setUp(self):
        self.desktop = Desktop("owner", ("a", "b"), {
            "one": {"name": "app", "rootPaths": ["/work/app"]},
            "two": {"name": "app", "rootPaths": ["/work/app/sub"]},
        }, {"c": {"projectId": "one"}}, {"none"}, {"pinned"})
        self.desktop.check_owner = Mock()
        self.today = date.today()
        self.yesterday = self.today - timedelta(days=1)

    def test_local_midnight_and_year_boundary(self):
        for day in (date(2027, 1, 1), date(2026, 3, 9), date(2026, 11, 2), date(2024, 3, 1)):
            yesterday = day - timedelta(days=1)
            api = Server([row("x", yesterday, 23), row("y", day),
                          row("old", yesterday - timedelta(days=1), 23)])
            self.assertEqual(layout(api, self.desktop, day).target, {"a": ["y"], "b": ["x"]})

    def test_group_order_identity_explicit_project_and_longest_root(self):
        api = Server([row("a", self.today, 9), row("b", self.today, 8, cwd="/work/app/sub/x"),
                      row("c", self.today, 7, cwd="/work/app/sub"), row("none", self.today, 6),
                      row("outside", self.today, 5, cwd="/work/apple"), row("d", self.yesterday)])
        plan = layout(api, self.desktop, self.today)
        self.assertEqual(plan.groups["a"], {"one": ["a", "c"], "two": ["b"], "": ["none", "outside"]})
        self.assertEqual(plan.target, {"a": ["a", "b", "c", "none", "outside"], "b": ["d"]})
        self.assertEqual(plan.summary()["今天"], {"会话": 5, "项目": 2, "无项目会话": 2})

    def test_first_three_are_recent_across_projects_and_keep_complete_order(self):
        rows = [row("z", self.today, 12), row("a", self.today, 12, cwd="/work/app/sub"),
                row("early", self.today, 3), row("no-project", self.today, 8, cwd="/else"),
                row("y", self.yesterday, 17)]
        api = Server(rows)
        plan = layout(api, self.desktop, self.today, with_titles=True)
        self.assertEqual(plan.target["a"][:3], ["a", "z", "no-project"])
        self.assertEqual(plan.target["a"][3:], ["early"])
        self.assertEqual([plan.threads[tid]["rank"] for tid in plan.target["a"]], [1, 2, 3, 4])
        self.assertEqual(plan.threads["y"]["rank"], 1)
        apply_moves(api, self.desktop, plan, self.today)
        self.assertEqual(layout(api, self.desktop, self.today).moves, [])

    def test_preserve_unrelated(self):
        rows = [row("pinned", self.today), row("custom", self.today, sid="other"),
                row("bot", self.today, originator="other"), row("sub", self.today, parentThreadId="id"),
                row("side", self.today, attachedToThreadId="id"), row("archived", self.today, archived=True),
                row("hidden", self.today, ephemeral=True)]
        self.assertEqual(layout(Server(rows), self.desktop, self.today).moves, [])

    def test_rollover_and_noop(self):
        api = Server([row("old", self.yesterday - timedelta(days=1), sid="b"),
                      row("y", self.yesterday, sid="a"), row("t", self.today, sid="b"),
                      row("new", self.today, 1)])
        first = layout(api, self.desktop, self.today)
        apply_moves(api, self.desktop, first, self.today)
        self.assertCountEqual(api.moved, ["old", "y", "t", "new"])
        self.assertEqual(len(api.rows), 4)
        self.assertEqual(layout(api, self.desktop, self.today).moves, [])

    def test_name_change_fails_closed(self):
        api = Server([row("new", self.today)])
        api.sections["a"] = "工作"
        with self.assertRaises(RuntimeError):
            layout(api, self.desktop, self.today)

    def test_new_pin_and_account_change_fails_closed(self):
        api = Server([row("new", self.today)])
        first = layout(api, self.desktop, self.today)
        api.rows[0]["section"] = {"id": "pinned"}
        with self.assertRaises(RuntimeError):
            apply_moves(api, self.desktop, first, self.today)
        api.rows[0]["section"] = None
        self.desktop.check_owner.side_effect = RuntimeError("账号切换")
        with self.assertRaisesRegex(RuntimeError, "账号切换"):
            apply_moves(api, self.desktop, first, self.today)
        self.assertEqual(api.moved, [])


if __name__ == "__main__":
    unittest.main()
