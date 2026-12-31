from pathlib import Path
import random
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                       / "plugins/daily-sidebar/skills/daily-sidebar/scripts"))
from order import plan_moves


def _common_length(left, right):
    # 用独立的动态规划算法计算最长公共子序列长度，作为最少移动次数的判据。
    row = [0] * (len(right) + 1)
    for a in left:
        previous, row = row, [0]
        for i, b in enumerate(right):
            row.append(previous[i] + 1 if a == b else max(row[-1], previous[i + 1]))
    return row[-1]


class OrderTests(unittest.TestCase):
    def check_plan(self, current, target):
        actual = {key: items.copy() for key, items in current.items()}
        expected = {key: items.copy() for key, items in target.items()}
        moves = plan_moves(current, target)
        self.assertEqual(current, actual)
        self.assertEqual(target, expected)
        moved = set()
        for thread, section, before in moves:
            self.assertNotIn(thread, moved)
            moved.add(thread)
            for items in actual.values():
                if thread in items:
                    items.remove(thread)
            if section is None:
                self.assertIsNone(before)
            elif before is None:
                actual[section].append(thread)
            else:
                items = actual[section]
                items.insert(items.index(before), thread)
        self.assertEqual(actual, target)
        all_ids = {t for state in (current, target) for items in state.values() for t in items}
        kept = sum(_common_length(items, target[key]) for key, items in current.items())
        self.assertEqual(len(moves), len(all_ids) - kept)
        self.assertEqual(plan_moves(actual, target), [])
        return moves

    def test_no_changes(self):
        for state in ({}, {"a": [], "b": []}, {"a": ["1"], "b": ["2", "3"]}):
            self.assertEqual(self.check_plan(state, state), [])

    def test_rollover(self):
        current = {"today": ["x", "y"], "yesterday": ["z", "old"]}
        target = {"today": ["z"], "yesterday": ["x", "y"]}
        self.assertCountEqual(self.check_plan(current, target), [
            ("old", None, None), ("z", "today", None),
            ("x", "yesterday", "y"), ("y", "yesterday", None),
        ])

    def test_insert_at_head(self):
        items = [str(i) for i in range(1000)]
        current = {"a": items, "b": []}
        target = {"a": ["new"] + items, "b": []}
        self.assertEqual(plan_moves(current, target), [("new", "a", "0")])

    def test_reorder(self):
        current = {"a": list("abcdef"), "b": list("ghij")}
        target = {"a": list("bcdefa"), "b": list("jigh")}
        self.assertEqual(len(self.check_plan(current, target)), 3)

    def test_reject_duplicate_ids(self):
        valid = {"a": [], "b": []}
        for bad in ({"a": ["x", "x"], "b": []}, {"a": ["x"], "b": ["x"]}):
            for pair in ((bad, valid), (valid, bad)):
                with self.assertRaisesRegex(ValueError, "重复"):
                    plan_moves(*pair)

    def test_reject_missing_section_or_invalid_ids(self):
        for bad in ({"a": []}, {"a": [None], "b": []}, {"a": [""], "b": []}):
            with self.assertRaises(ValueError):
                plan_moves({"a": [], "b": []}, bad)

    def test_random_transitions(self):
        rng = random.Random(20261231)

        def state():
            ids = rng.sample(list("abcdefghijklmnopqrst"), rng.randrange(21))
            cut = rng.randrange(len(ids) + 1)
            return {"a": ids[:cut], "b": ids[cut:]}

        for _ in range(500):
            self.check_plan(state(), state())


if __name__ == "__main__":
    unittest.main()
