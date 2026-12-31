"""生成只读的两日会话树，供可折叠列表使用。"""

import json
from datetime import date, timedelta

from desktop import BINDING, DAYS, load_desktop
from grouping import layout
from rpc import Codex


def _project_names(desktop, groups):
    # 同名项目按固定 ID 顺序区分，两天共用一份名称表，不暴露根目录。
    labels = {"": "未分配项目"}
    for pid in sorted({pid for projects in groups.values() for pid in projects if pid}):
        name = (desktop.projects.get(pid, {}).get("name") or "").strip() or "未命名项目"
        label, number = name, 1
        while label in labels.values():
            number += 1
            label = f"{name} ({number})"
        labels[pid] = label
    return labels


def build_tree(today, desktop, snapshot):
    groups, threads = snapshot.groups, snapshot.threads
    desktop.check_owner(threads.keys())
    names = _project_names(desktop, groups)
    days = []
    for index, (day, sid) in enumerate(zip(DAYS, desktop.sections)):
        projects = [
            {"id": pid, "name": names[pid], "threads": [threads[tid] for tid in ids]}
            for pid, ids in groups[sid].items()
        ]
        days.append({"name": day, "date": (today - timedelta(days=index)).isoformat(),
                     "projects": projects})
    return {"days": days}


def _bound_desktop():
    if not BINDING.is_file():
        raise RuntimeError("尚未绑定今天和昨天分区，请先绑定后再打开列表")
    return load_desktop(json.loads(BINDING.read_text(encoding="utf-8")))


def load_tree() -> dict:
    for _ in range(2):
        desktop = _bound_desktop()
        today = date.today()
        with Codex() as api:
            snapshot = layout(api, desktop, today, with_titles=True)
        # 跨午夜、重新绑定或用户刚更改项目时，丢弃旧结果并重读一次。
        if desktop == _bound_desktop() and today == date.today():
            return build_tree(today, desktop, snapshot)
    raise RuntimeError("日期或侧边栏设置正在变化，请稍后刷新")
