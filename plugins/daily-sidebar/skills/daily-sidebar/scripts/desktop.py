"""只读查询桌面端的分区映射和项目归属。"""

import json
import os
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

DAYS = ("今天", "昨天")
HOME = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser().resolve()
DATA = HOME / "daily-sidebar"
BINDING = DATA / "sections.json"


def read_only(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)


@dataclass
class Desktop:
    owner: str
    sections: tuple
    projects: dict
    assigned: dict
    projectless: set
    pinned: set

    def project(self, row):
        tid = row["id"]
        if tid in self.projectless:
            return ""
        assigned = self.assigned.get(tid, {})
        if assigned.get("projectId") or row.get("projectId"):
            return assigned.get("projectId") or row["projectId"]
        # 旧会话可能没有显式项目。按完整目录层级匹配，避免 app 误匹配 apple。
        cwd = Path(row["cwd"])
        matches = [(len(path.parts), pid) for pid, info in self.projects.items()
                   for root in info.get("rootPaths", []) if root
                   for path in [Path(root)] if cwd == path or path in cwd.parents]
        return max(matches)[1] if matches else ""

    def check_owner(self, thread_ids):
        # 账号切换时，旧分区仍可能存在。写入前再次核对每个候选会话的所属账号。
        with closing(read_only(HOME / "state_5.sqlite")) as db:
            for tid in thread_ids:
                record = db.execute("SELECT creator_account_id FROM threads WHERE id=?", (tid,)).fetchone()
                if record != (self.owner,):
                    raise RuntimeError("会话与绑定的分区不属于同一账号，已停止同步")


def load_desktop(ids):
    if len(ids) != 2 or len(set(ids)) != 2 or not all(isinstance(i, str) and i for i in ids):
        raise ValueError("需要两个不同的桌面分区 ID")
    with closing(read_only(HOME / ".codex-global-state.sqlite")) as db:
        db.execute("BEGIN")
        settings = {key: json.loads(value) for key, value in db.execute("""
            SELECT key, value FROM settings WHERE scope='global' AND key IN
            ('local-projects','thread-project-assignments','projectless-thread-ids','pinned-thread-ids')
        """)}
        matches = []
        for value, in db.execute("SELECT value FROM settings WHERE key='sidebar-custom-sections-v3'"):
            for owner, config in json.loads(value).items():
                sections = {s["id"]: s for s in config["sections"]}
                if all(i in sections and sections[i]["name"] == day for i, day in zip(ids, DAYS)):
                    local = tuple(sections[i].get("hostSectionIds", {}).get("local") for i in ids)
                    if all(local) and local[0] != local[1]:
                        matches.append((owner, local))
    if len(matches) != 1:
        raise RuntimeError("未找到唯一的本机日期分区，请在桌面版检查名称并重新绑定")
    return Desktop(*matches[0], settings["local-projects"], settings["thread-project-assignments"],
                   set(settings["projectless-thread-ids"]), set(settings["pinned-thread-ids"]))
