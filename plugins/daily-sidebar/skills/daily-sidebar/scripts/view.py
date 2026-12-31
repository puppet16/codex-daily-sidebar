"""共用一套两日会话界面。MCP 通过宿主取数，独立页面内嵌本机快照。"""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from desktop import DATA

ASSETS = Path(__file__).resolve().parents[3] / "ui"
VERSION = json.loads((ASSETS.parent / "plugin.json").read_text(encoding="utf-8"))["version"]
OFFLINE = DATA / "projects.html"


def render_html(tree=None):
    def read(name):
        return (ASSETS / name).read_text(encoding="utf-8")

    data = json.dumps(tree, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return (read("index.html").replace("/* styles */", read("style.css"))
            .replace("/* bridge */", read("bridge.js")).replace("/* app */", read("app.js"))
            .replace("__PLUGIN_VERSION__", VERSION).replace("/* data */", data))


def export_tree(tree):
    # 文件内含会话标题，仅本机用户可读，写完后原子替换。
    DATA.mkdir(mode=0o700, parents=True, exist_ok=True)
    page = render_html(tree)
    with NamedTemporaryFile(mode="w", dir=DATA, encoding="utf-8", delete=False) as temp:
        try:
            temp.write(page)
            temp.close()
            os.replace(temp.name, OFFLINE)
        finally:
            Path(temp.name).unlink(missing_ok=True)
    return OFFLINE


if __name__ == "__main__":
    from tree import load_tree
    print(export_tree(load_tree()))
