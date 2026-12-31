"""两日会话的本地 MCP 服务。仅通过标准输入输出与宿主通信。"""

import base64
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "skills/daily-sidebar/scripts"))
from tree import load_tree
from view import render_html


MODERN = "2026-07-28"
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
INFO = {"name": "daily-sidebar", "title": "两日会话",
        "version": json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))["version"]}
CAPABILITIES = {"tools": {}, "resources": {}}
RESOURCE = {
    "name": INFO["title"], "uri": "ui://daily-sidebar/days-v2",
    "mimeType": "text/html;profile=mcp-app",
    "_meta": {
        "ui": {"csp": {"connectDomains": [], "resourceDomains": []}},
        "openai/ui": {"availableDisplayModes": ["fullscreen", "inline"],
                      "preferredDisplayMode": "fullscreen"},
    },
}
ENTRYPOINTS = [{"type": "global"}, {"type": "thread"}]
ICON = base64.b64encode((ROOT / "assets/calendar.svg").read_bytes()).decode("ascii")
THREAD_ID = r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"


def _tool(name, title, description):
    opening = name == "open_daily_thread"
    schema = {"type": "object", "additionalProperties": False, "properties": {}}
    meta = {"ui": {"visibility": ["app"]}}
    if opening:
        schema["properties"]["threadId"] = {"type": "string", "pattern": f"^{THREAD_ID}$"}
        schema["required"] = ["threadId"]
    elif name == "show_daily_sidebar":
        meta = {"ui": {"visibility": ["model", "app"], "resourceUri": RESOURCE["uri"],
                       "entrypoints": ENTRYPOINTS}, "openai/ui": {"entrypoints": ENTRYPOINTS}}
    tool = {"name": name, "title": title, "description": description, "inputSchema": schema,
            "annotations": {"readOnlyHint": not opening, "destructiveHint": False,
                            "openWorldHint": False}, "_meta": meta}
    if name == "show_daily_sidebar":
        tool["icons"] = [{"src": f"data:image/svg+xml;base64,{ICON}", "mimeType": "image/svg+xml"}]
    return tool


TOOLS = [
    _tool("show_daily_sidebar", INFO["title"], "按日期查看两日会话，每天默认显示最近三条，可展开全部。"),
    _tool("read_daily_tree", "刷新列表", "重新读取今天和昨天的本机会话。"),
    _tool("open_daily_thread", "打开会话", "打开用户在列表中选择的 Codex 会话。"),
]


def _text(message, *, error=False):
    return {"content": [{"type": "text", "text": message}], "isError": error}


def _open_thread(args):
    tid = args.get("threadId")
    if set(args) != {"threadId"} or not isinstance(tid, str) or not re.fullmatch(THREAD_ID, tid):
        return _text("会话编号无效，请刷新列表。", error=True)
    # 不信任页面缓存。切换账号、归档或跨日后，只允许打开当前列表中的会话。
    if not any(thread["id"] == tid for day in load_tree()["days"]
               for project in day["projects"] for thread in project["threads"]):
        return _text("会话已不在列表中，请刷新。", error=True)
    try:
        subprocess.run(["/usr/bin/open", f"codex://threads/{tid}"], check=True, timeout=5,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return _text("未能打开会话，请检查桌面应用。", error=True)
    return _text("已请求打开会话。")


def _call(name, args):
    if not isinstance(args, dict):
        return _text("参数格式无效。", error=True)
    try:
        if name == "open_daily_thread":
            return _open_thread(args)
        if args:
            return _text("此工具无需参数。", error=True)
        # 仅供应用渲染。content 与 structuredContent 都不能包含会话标题或 ID。
        return {**_text("已加载两日会话列表。"), "_meta": {"tree": load_tree()}}
    except Exception:
        # RPC 和本地数据库异常可能包含私有路径或会话内容。
        return _text("无法读取会话，请检查分区绑定和登录状态后刷新。", error=True)


def _dispatch(method, params):
    if method == "initialize":
        requested = params.get("protocolVersion")
        return {"protocolVersion": requested if requested in LEGACY else LEGACY[0],
                "capabilities": CAPABILITIES, "serverInfo": INFO}
    if method == "server/discover":
        return {"supportedVersions": [MODERN, *LEGACY], "capabilities": CAPABILITIES}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "resources/list":
        return {"resources": [RESOURCE]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read":
        if params.get("uri") != RESOURCE["uri"]:
            raise _Error(-32002, "找不到该资源")
        return {"contents": [{**RESOURCE, "text": render_html()}]}
    if method == "tools/call":
        name = params.get("name")
        if not any(tool["name"] == name for tool in TOOLS):
            raise _Error(-32602, "未知工具")
        return _call(name, params.get("arguments", {}))
    raise _Error(-32601, "未知方法")


class _Error(Exception):
    def __init__(self, code, message, **extra):
        self.error = {"code": code, "message": message, **extra}


def handle(line):
    response = {"jsonrpc": "2.0", "id": None}
    try:
        try:
            req = json.loads(line)
        except (ValueError, RecursionError):
            raise _Error(-32700, "JSON 格式无效")
        if (not isinstance(req, dict) or req.get("jsonrpc") != "2.0"
                or not isinstance(req.get("method"), str)):
            raise _Error(-32600, "请求无效")
        if "id" not in req:
            return None
        if type(req["id"]) not in (str, int):
            raise _Error(-32600, "请求编号无效")
        response["id"] = req["id"]
        params = req.get("params", {})
        if not isinstance(params, dict) or not isinstance(params.get("_meta", {}), dict):
            raise _Error(-32602, "参数无效")
        version = params.get("_meta", {}).get("io.modelcontextprotocol/protocolVersion")
        if version is not None and version not in (MODERN, *LEGACY):
            raise _Error(-32022, "不支持的协议版本",
                         data={"requested": version, "supported": [MODERN, *LEGACY]})
        result = _dispatch(req["method"], params)
        if version == MODERN or req["method"] == "server/discover":
            result["resultType"] = "complete"
            result.setdefault("_meta", {})["io.modelcontextprotocol/serverInfo"] = INFO
            if req["method"] in ("server/discover", "tools/list", "resources/list",
                                  "resources/templates/list", "resources/read"):
                result.update(ttlMs=60000, cacheScope="private")
        response["result"] = result
    except _Error as exc:
        response["error"] = exc.error
    except Exception:
        response["error"] = {"code": -32603, "message": "无法处理请求"}
    return response


if __name__ == "__main__":
    for message in sys.stdin.buffer:
        reply = handle(message)
        if reply is not None:
            print(json.dumps(reply, separators=(",", ":")), flush=True)
