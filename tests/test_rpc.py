from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]
                       / "plugins/daily-sidebar/skills/daily-sidebar/scripts"))
from rpc import Codex


# 用独立进程验证 stdio 协议，测试不依赖本机的会话或账号。
SERVER = """
import json, sys, time
def read():
    return json.loads(sys.stdin.readline())
def reply(request, **fields):
    print(json.dumps(dict(id=request['id'], **fields)), flush=True)
init = read()
assert init['method'] == 'initialize'
assert init['params']['clientInfo']['name'] == 'daily_sidebar'
assert init['params']['capabilities'] == dict(experimentalApi=True, requestAttestation=False)
reply(init, result={})
assert read() == {'method':'initialized'}
"""


class RpcTests(unittest.TestCase):
    def server(self, script):
        popen = subprocess.Popen
        self.process = None

        def start(args, **kwargs):
            self.assertEqual(args, ["fake", "app-server", "--stdio"])
            self.process = popen([sys.executable, "-B", "-c", script], **kwargs)
            return self.process

        for stub in (patch("rpc._executable", return_value="fake"),
                     patch("rpc.subprocess.Popen", side_effect=start)):
            stub.start()
            self.addCleanup(stub.stop)

    def assert_closed(self):
        self.assertIsNotNone(self.process.poll())
        self.assertTrue(self.process.stdin.closed)
        self.assertTrue(self.process.stdout.closed)

    def test_pages_and_notifications(self):
        self.server(SERVER + """
for cursor in [None, 'b']:
    req = read()
    assert req['method'] == 'test/list'
    assert req['params'].get('cursor') == cursor
    assert req['params']['limit'] == 1
    print(json.dumps({'method':'notification'}))
    print(json.dumps({'id':-1,'result':{}}))
    reply(req, result={'data':[{'name':cursor or '项目'}], 'nextCursor':None if cursor else 'b'})
""")
        with Codex() as api:
            self.assertEqual(list(api.pages("test/list", limit=1)),
                             [{"name": "项目"}, {"name": "b"}])
        self.assert_closed()

    def test_repeating_cursor_is_an_error(self):
        self.server(SERVER + """
for cursor in ['a', 'b', 'a']:
    reply(read(), result={'data':[], 'nextCursor':cursor})
""")
        with Codex() as api, self.assertRaisesRegex(RuntimeError, "游标"):
            list(api.pages("test/list"))
        self.assert_closed()

    def test_failed_handshake_closes_process(self):
        self.server("import json; print(json.dumps({'id':1,'error':{'code':400,'message':'bad'}}))")
        with self.assertRaisesRegex(RuntimeError, "initialize.*400.*bad"):
            with Codex():
                self.fail("握手失败时不能继续调用")
        self.assert_closed()

    def test_partial_response_times_out(self):
        self.server(SERVER + """
read()
print('{', end='', flush=True)
sys.stdin.read()
""")
        with Codex() as api, self.assertRaises(TimeoutError):
            api.timeout = 0.2
            api.call("partial")
        self.assert_closed()

    def test_invalid_data_does_not_look_like_empty_list(self):
        self.server(SERVER + "reply(read(), result={'unexpected':[]})")
        with Codex() as api, self.assertRaisesRegex(RuntimeError, "分页数据"):
            list(api.pages("test/list"))
        self.assert_closed()

    def test_unexpected_eof(self):
        self.server(SERVER + "read()")
        with Codex() as api, self.assertRaisesRegex(RuntimeError, "提前退出"):
            api.call("test/list")
        self.assert_closed()

    def test_empty_result_and_invalid_reply(self):
        self.server(SERVER + """
reply(read(), result={})
read()
print('invalid-json', flush=True)
""")
        with Codex() as api:
            self.assertEqual(api.call("test/acknowledge"), {})
            with self.assertRaisesRegex(RuntimeError, "JSON"):
                api.call("test/invalid")
        self.assert_closed()


if __name__ == "__main__":
    unittest.main()
