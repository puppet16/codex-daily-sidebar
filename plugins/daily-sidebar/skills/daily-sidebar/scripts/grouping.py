"""以本地日历划分日期，按最后更新时间排列可管理的桌面会话。"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from desktop import DAYS, Desktop
from order import plan_moves


def section(row):
    return row["section"]["id"] if row["section"] is not None else None


def eligible(row, desktop):
    return (row.get("originator") == "Codex Desktop"
            and row.get("source") in ("vscode", "cli")
            and not row.get("parentThreadId") and not row.get("attachedToThreadId")
            and not row.get("ephemeral") and not row.get("archived")
            and row["id"] not in desktop.pinned
            and (section(row) is None or section(row) in desktop.sections))


def list_threads(api, **filters):
    return api.pages("thread/list", currentAccountOnly=True, archived=False,
                     useStateDbOnly=True, modelProviders=[], limit=100, **filters)


def current_order(api, desktop):
    return {
        sid: [r["id"] for r in list_threads(api, sectionId=sid, sortKey="section_position",
                                            sortDirection="asc") if eligible(r, desktop)]
        for sid in desktop.sections
    }


@dataclass
class Layout:
    current: dict
    target: dict
    groups: dict
    threads: dict

    @property
    def moves(self):
        return plan_moves(self.current, self.target)

    def summary(self):
        return {day: {"会话": sum(map(len, projects.values())), "项目": len(projects) - ("" in projects),
                      "无项目会话": len(projects.get("", []))}
                for day, projects in zip(DAYS, self.groups.values())}


def layout(api, desktop: Desktop, today: date, *, with_titles=False):
    names = {s["id"]: s["name"] for s in api.pages("threadSection/list", limit=100)}
    if tuple(names.get(sid) for sid in desktop.sections) != DAYS:
        raise RuntimeError("日期分区已更名或不可用，未修改会话")
    groups = {sid: {} for sid in desktop.sections}
    target = {sid: [] for sid in desktop.sections}
    yesterday = today - timedelta(days=1)
    destination = {today: desktop.sections[0], yesterday: desktop.sections[1]}
    recent = {}
    threads = {}
    for row in list_threads(api, sortKey="updated_at", sortDirection="desc"):
        day = date.fromtimestamp(row["updatedAt"])
        if day < yesterday:
            break
        if day <= today and eligible(row, desktop):
            recent.setdefault(row["id"], row)

    # 日期分区统一按更新时间排序。保留分项目的接口数据，供搜索和旧面板使用。
    for row in sorted(recent.values(), key=lambda r: (-r["updatedAt"], r["id"])):
        updated = datetime.fromtimestamp(row["updatedAt"])
        tid = row["id"]
        sid = destination[updated.date()]
        target[sid].append(tid)
        groups[sid].setdefault(desktop.project(row), []).append(tid)
        if with_titles:
            threads[tid] = {"id": tid, "title": (row.get("name") or "").strip() or "未命名会话",
                            "time": updated.strftime("%H:%M"), "rank": len(target[sid])}
    return Layout(current_order(api, desktop), target, groups, threads)


def apply_moves(api, desktop, snapshot, today):
    moves = snapshot.moves
    if not moves:
        return
    desktop.check_owner(tid for tid, _, _ in moves)
    previous = {tid: sid for sid, ids in snapshot.current.items() for tid in ids}
    expected = {today: desktop.sections[0], today - timedelta(days=1): desktop.sections[1]}
    # 只移动仍在预期分区的条目，避免用户刚置顶、归档或手动移走的会话又被拖回。
    for tid, sid, before in moves:
        rows = list(list_threads(api, includedThreadIds=[tid]))
        if (len(rows) != 1 or rows[0]["id"] != tid or not eligible(rows[0], desktop)
                or section(rows[0]) != previous.get(tid) or date.today() != today):
            raise RuntimeError("会话归属或日期已变化，请重新刷新")
        day = date.fromtimestamp(rows[0]["updatedAt"])
        if expected.get(day) != sid:
            raise RuntimeError("会话活动日期刚刚改变，请重新刷新")
        api.call("thread/section/move", threadId=tid, sectionId=sid, beforeThreadId=before)
    if current_order(api, desktop) != snapshot.target:
        raise RuntimeError("分区顺序发生变化，请重新刷新")
