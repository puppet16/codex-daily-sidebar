"""两日会话入口。默认仅预览，不修改侧边栏。"""

import argparse
import fcntl
import json
import os
import sqlite3
import sys
from datetime import date

from desktop import BINDING, DATA, load_desktop
from grouping import apply_moves, layout
from rpc import Codex
from tree import build_tree
from view import OFFLINE, export_tree


def run(args):
    if not args.bind and not BINDING.is_file():
        if args.hook:
            return
        raise RuntimeError("尚未绑定，请先在桌面版创建今天和昨天分区")
    ids = args.bind or json.loads(BINDING.read_text(encoding="utf-8"))
    desktop = load_desktop(ids)
    with Codex() as api:
        today = date.today()
        writing = args.apply or args.hook
        update_file = writing and OFFLINE.is_file()
        snapshot = layout(api, desktop, today, with_titles=update_file)
        count = len(snapshot.moves)
        if writing:
            apply_moves(api, desktop, snapshot, today)
            if args.bind:
                temp = BINDING.with_suffix(".tmp")
                temp.write_text(json.dumps(ids), encoding="utf-8")
                temp.replace(BINDING)
            if update_file:
                export_tree(build_tree(today, desktop, snapshot))
        if not args.hook:
            summary = snapshot.summary()
            summary["已移动" if args.apply else "待移动"] = count
            if args.report:
                summary["sections"] = dict(zip(ids, snapshot.target.values()))
                summary["expired"] = [tid for tid, sid, _ in snapshot.moves if sid is None]
            print(json.dumps(summary, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", nargs=2, metavar=("TODAY_ID", "YESTERDAY_ID"),
                        help="桌面版的分区 ID，配合 --apply 保存绑定")
    parser.add_argument("--report", action="store_true", help="附加供原生侧边栏核对顺序的会话 ID")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="应用到原生侧边栏")
    mode.add_argument("--hook", action="store_true", help="只同步已绑定的分区，成功时保持安静")
    args = parser.parse_args()
    if args.hook and args.bind:
        parser.error("自动刷新不能更换绑定")
    os.umask(0o077)
    if args.hook and not BINDING.exists():
        return
    DATA.mkdir(mode=0o700, exist_ok=True)
    with (DATA / "sync.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if args.hook:
                return
            raise RuntimeError("另一次刷新尚未完成，请稍后重试")
        run(args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(f"两日会话同步失败，{exc}", file=sys.stderr)
        sys.exit(1)
