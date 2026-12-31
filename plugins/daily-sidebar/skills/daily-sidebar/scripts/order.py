"""生成侧边栏的最少移动步骤，不修改输入列表。"""

from bisect import bisect_left
from typing import Optional


def _thread_ids(sections: dict[str, list[str]]) -> set[str]:
    seen = set()
    for section, threads in sections.items():
        if not isinstance(section, str) or not section or not isinstance(threads, list):
            raise ValueError("分区 ID 或会话列表无效")
        for thread in threads:
            if not isinstance(thread, str) or not thread:
                raise ValueError("会话 ID 无效")
            if thread in seen:
                raise ValueError("会话 ID 重复，无法确定唯一位置")
            seen.add(thread)
    return seen


def _stationary(current: list[str], target: list[str]) -> set[str]:
    # 会话 ID 唯一，按当前顺序读出的目标下标中，最长递增子序列就是可留在原地的最多会话。
    positions = {thread: i for i, thread in enumerate(target)}
    tails: list[int] = []
    previous: dict[int, Optional[int]] = {}
    for thread in current:
        if thread not in positions:
            continue
        pos = positions[thread]
        length = bisect_left(tails, pos)
        previous[pos] = tails[length - 1] if length else None
        if length == len(tails):
            tails.append(pos)
        else:
            tails[length] = pos

    keep = set()
    index = tails[-1] if tails else None
    while index is not None:
        keep.add(target[index])
        index = previous[index]
    return keep


def plan_moves(
    current: dict[str, list[str]], target: dict[str, list[str]]
) -> list[tuple[str, Optional[str], Optional[str]]]:
    """按执行顺序返回 (会话 ID, 目标分区或移出, 插到哪个会话前或末尾)。"""
    if current.keys() != target.keys():
        raise ValueError("当前与目标分区不一致，取消移动")
    _thread_ids(current)
    wanted = _thread_ids(target)
    moves: list[tuple[str, Optional[str], Optional[str]]] = []
    for threads in current.values():
        for thread in threads:
            if thread not in wanted:
                moves.append((thread, None, None))

    for section, threads in target.items():
        keep = _stationary(current[section], threads)
        # 从后往前放，保证参照会话已在目标分区。跨分区的会话可直接移入，无需先移出。
        before = None
        for thread in reversed(threads):
            if thread not in keep:
                moves.append((thread, section, before))
            before = thread
    return moves
