import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                       / "plugins/daily-sidebar/skills/daily-sidebar/scripts"))
from desktop import load_desktop


class DesktopTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        home_patch = patch("desktop.HOME", self.home)
        home_patch.start()
        self.addCleanup(home_patch.stop)
        sections = [{"id": key, "name": name, "hostSectionIds": {"local": "host" + key}}
                    for key, name in zip(("a", "b"), ("今天", "昨天"))]
        self.data = {"owner": {"sections": sections}}
        self.globals = self.home / ".codex-global-state.sqlite"
        with closing(sqlite3.connect(self.globals)) as db, db:
            db.execute("CREATE TABLE settings(scope, key, value)")
            db.executemany("INSERT INTO settings VALUES('global', ?, ?)", [
                ("local-projects", "{}"), ("thread-project-assignments", "{}"),
                ("projectless-thread-ids", "[]"), ("pinned-thread-ids", '["pin"]')])
            db.execute("INSERT INTO settings VALUES ('scoped','sidebar-custom-sections-v3',?)",
                       (json.dumps(self.data),))

    def test_resolve_ids_and_check_account(self):
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db, db:
            db.execute("CREATE TABLE threads(id, creator_account_id)")
            db.execute("INSERT INTO threads VALUES ('1','owner'),('2','other')")
        desktop = load_desktop(["a", "b"])
        self.assertEqual(desktop.sections, ("hosta", "hostb"))
        self.assertEqual(desktop.pinned, {"pin"})
        desktop.check_owner(["1"])
        for ids in (["2"], ["1", "missing"]):
            with self.assertRaises(RuntimeError):
                desktop.check_owner(ids)

    def test_wrong_order_missing_ambiguous(self):
        for ids in (["b", "a"], ["x", "y"], ["a", "a"]):
            with self.assertRaises((RuntimeError, ValueError)):
                load_desktop(ids)
        with closing(sqlite3.connect(self.globals)) as db, db:
            db.execute("INSERT INTO settings VALUES ('other','sidebar-custom-sections-v3',?)",
                       (json.dumps(self.data),))
        with self.assertRaises(RuntimeError):
            load_desktop(["a", "b"])


if __name__ == "__main__":
    unittest.main()
