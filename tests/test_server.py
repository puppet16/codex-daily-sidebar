import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

PLUGIN = Path(__file__).resolve().parents[1] / "plugins/daily-sidebar"
sys.path.insert(0, str(PLUGIN))
import server


THREAD = "0193cafe-0123-7845-a347-123456789abc"
TREE = {"days": [{"name": "今天", "date": "2026-12-31", "projects": [
    {"id": "test", "name": "私有项目",
     "threads": [{"id": THREAD, "title": "私有标题", "time": "10:15"}]}
]}]}


def request(method, **params):
    return json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})


def call(name, **args):
    return server.handle(request("tools/call", name=name, arguments=args))["result"]


class ServerTests(unittest.TestCase):
    def test_stdio(self):
        messages = [
            request("initialize", protocolVersion="2025-11-25"),
            '{"jsonrpc":"2.0","method":"notifications/initialized"}',
            request("tools/list"), request("resources/list"),
            request("resources/read", uri=server.RESOURCE["uri"]),
            request("tools/call", name="read_daily_tree", arguments={"invalid": 1}),
            "broken", request("ping"),
        ]
        run = subprocess.run([sys.executable, "-I", "-B", str(PLUGIN / "server.py")],
                             input="\n".join(messages) + "\n", text=True, capture_output=True,
                             check=True, timeout=10)
        self.assertEqual(run.stderr, "")
        init, tools, resources, view, bad, error, pong = [
            json.loads(line) for line in run.stdout.splitlines()]
        self.assertEqual(init["result"]["protocolVersion"], "2025-11-25")
        self.assertEqual(set(init["result"]["capabilities"]), {"tools", "resources"})
        uri = tools["result"]["tools"][0]["_meta"]["ui"]["resourceUri"]
        self.assertEqual(uri, resources["result"]["resources"][0]["uri"])
        html = view["result"]["contents"][0]
        self.assertEqual(html["uri"], uri)
        self.assertEqual(html["mimeType"], "text/html;profile=mcp-app")
        self.assertIn("<html", html["text"].lower())
        self.assertIn('id="snapshot" type="application/json">null</script>', html["text"])
        for token in ("ui/initialize", "open_daily_thread", "read_daily_tree"):
            self.assertIn(token, html["text"])
        self.assertTrue(bad["result"]["isError"])
        self.assertEqual(error["error"]["code"], -32700)
        self.assertEqual(pong, {"jsonrpc": "2.0", "id": 1, "result": {}})

    def test_discovery_and_versions(self):
        meta = {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}
        result = server.handle(request("server/discover", _meta=meta))["result"]
        self.assertEqual(result["resultType"], "complete")
        self.assertIn("2026-07-28", result["supportedVersions"])
        for method in ("server/discover", "tools/list", "resources/list",
                       "resources/templates/list", "resources/read"):
            args = {"uri": server.RESOURCE["uri"]} if method == "resources/read" else {}
            cache = server.handle(request(method, _meta=meta, **args))["result"]
            self.assertEqual(cache["cacheScope"], "private")
            self.assertGreaterEqual(cache["ttlMs"], 0)
        self.assertEqual(result["_meta"]["io.modelcontextprotocol/serverInfo"]["name"],
                         "daily-sidebar")
        meta["io.modelcontextprotocol/protocolVersion"] = "2030-01-01"
        self.assertEqual(server.handle(request("tools/list", _meta=meta))["error"]["code"],
                         -32022)
        for version in server.LEGACY:
            reply = server.handle(request("initialize", protocolVersion=version))
            self.assertEqual(reply["result"]["protocolVersion"], version)

    def test_tool_visibility(self):
        tools = server.handle(request("tools/list"))["result"]["tools"]
        show, read, open_thread = tools
        self.assertEqual(show["name"], "show_daily_sidebar")
        self.assertTrue(show["annotations"]["readOnlyHint"])
        for key in ("ui", "openai/ui"):
            self.assertEqual(show["_meta"][key]["entrypoints"],
                             [{"type": "global"}, {"type": "thread"}])
        self.assertIn("model", show["_meta"]["ui"]["visibility"])
        for tool in (read, open_thread):
            self.assertEqual(tool["_meta"]["ui"], {"visibility": ["app"]})
        self.assertFalse(open_thread["annotations"]["readOnlyHint"])

    @patch.object(server, "load_tree", return_value=TREE)
    def test_tree_only_in_private_metadata(self, load):
        for name in ("show_daily_sidebar", "read_daily_tree"):
            result = call(name)
            self.assertEqual(result.pop("_meta"), {"tree": TREE})
            self.assertFalse(result["isError"])
            self.assertNotIn("structuredContent", result)
            public = json.dumps(result, ensure_ascii=False)
            self.assertNotIn("私有", public)
            self.assertNotIn(THREAD, public)
        self.assertEqual(load.call_count, 2)

    @patch.object(server, "load_tree", side_effect=[TREE, {"days": []}])
    @patch.object(server.subprocess, "run")
    def test_open_checks_membership_each_time(self, run, load):
        self.assertFalse(call("open_daily_thread", threadId=THREAD)["isError"])
        self.assertTrue(call("open_daily_thread", threadId=THREAD)["isError"])
        self.assertEqual(load.call_count, 2)
        run.assert_called_once_with(["/usr/bin/open", f"codex://threads/{THREAD}"], check=True,
                                    timeout=5, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)

    @patch.object(server, "load_tree")
    @patch.object(server.subprocess, "run")
    def test_bad_arguments_and_notifications_have_no_side_effects(self, run, load):
        for bad in (None, 123, "", "codex://threads/" + THREAD, THREAD + "?x", THREAD + "\n"):
            self.assertTrue(call("open_daily_thread", threadId=bad)["isError"])
        self.assertTrue(call("open_daily_thread", threadId=THREAD, extra=True)["isError"])
        self.assertTrue(call("show_daily_sidebar", extra=True)["isError"])
        notification = json.loads(request("tools/call", name="open_daily_thread",
                                          arguments={"threadId": THREAD}))
        del notification["id"]
        self.assertIsNone(server.handle(json.dumps(notification)))
        load.assert_not_called()
        run.assert_not_called()

    def test_errors_hide_private_details(self):
        with patch.object(server, "load_tree", side_effect=RuntimeError("private")):
            result = call("show_daily_sidebar")
            self.assertTrue(result["isError"])
            self.assertNotIn("private", str(result))
        with patch.object(server, "load_tree", return_value=TREE), \
                patch.object(server.subprocess, "run", side_effect=OSError("private")):
            result = call("open_daily_thread", threadId=THREAD)
            self.assertTrue(result["isError"])
            self.assertNotIn("private", str(result))
        with patch.object(server, "render_html", side_effect=ValueError("private")):
            result = server.handle(request("resources/read", uri=server.RESOURCE["uri"]))
            self.assertEqual(result["error"]["code"], -32603)
            self.assertNotIn("private", str(result))

    def test_protocol_errors(self):
        for line, code in (("[]", -32600), ("{}", -32600), (request("bad"), -32601),
                           (request("tools/call", name="unknown"), -32602),
                           (request("resources/read", uri="file:///tmp/private"), -32002)):
            self.assertEqual(server.handle(line)["error"]["code"], code)


if __name__ == "__main__":
    unittest.main()
