"""通过本机 Codex app-server 串行访问侧边栏数据。"""

import json
import os
import select
import shutil
import subprocess
import time
from typing import Iterator


def _executable() -> str:
    for app in ("ChatGPT", "Codex"):
        path = f"/Applications/{app}.app/Contents/Resources/codex-cli/bin/codex"
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    path = shutil.which("codex")
    if path:
        return path
    raise FileNotFoundError("找不到 Codex，请安装桌面版或将 codex 加入 PATH")


class Codex:
    def __init__(self, timeout: float = 20):
        self.timeout = timeout
        self._sequence = 0
        self._buffer = bytearray()
        self._process = None

    def __enter__(self):
        if self._process is not None:
            raise RuntimeError("Codex 已连接")
        self._buffer.clear()
        self._process = subprocess.Popen(
            [_executable(), "app-server", "--stdio"], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
        )
        try:
            self.call("initialize", clientInfo={"name": "daily_sidebar", "version": "1.0.2"},
                      capabilities={"experimentalApi": True, "requestAttestation": False})
            self._send({"method": "initialized"}, time.monotonic() + self.timeout)
            return self
        except BaseException:
            self.close()
            raise

    def __exit__(self, *_):
        self.close()

    def close(self):
        proc, self._process = self._process, None
        if proc is None:
            return
        proc.stdin.close()
        proc.stdout.close()
        try:
            proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

    @staticmethod
    def _wait(stream, deadline: float, *, writing=False):
        remaining = deadline - time.monotonic()
        readers, writers = ([], [stream]) if writing else ([stream], [])
        if remaining <= 0 or not any(select.select(readers, writers, [], remaining)):
            raise TimeoutError("等待 Codex app-server 响应超时")

    def _send(self, request: dict, deadline: float):
        stream = self._process.stdin
        data = memoryview((json.dumps(request, ensure_ascii=False) + "\n").encode())
        while data:
            self._wait(stream, deadline, writing=True)
            data = data[os.write(stream.fileno(), data[:select.PIPE_BUF]):]

    def _receive(self, deadline: float) -> dict:
        # 保留同一批读到的后续通知或响应，半行到达时仍受本次请求的超时约束。
        stream = self._process.stdout
        while b"\n" not in self._buffer:
            self._wait(stream, deadline)
            chunk = os.read(stream.fileno(), 65536)
            if not chunk:
                raise RuntimeError("Codex app-server 提前退出，请检查客户端版本与登录状态")
            self._buffer.extend(chunk)
        line, _, self._buffer = self._buffer.partition(b"\n")
        try:
            message = json.loads(line)
        except ValueError as exc:
            raise RuntimeError("Codex 返回的 RPC 消息不是有效 JSON") from exc
        if not isinstance(message, dict):
            raise RuntimeError("Codex 返回的 RPC 消息格式无效")
        return message

    def call(self, method: str, **params) -> dict:
        if self._process is None:
            raise RuntimeError("请在 with Codex() 内使用会话接口")
        self._sequence += 1
        deadline = time.monotonic() + self.timeout
        self._send({"id": self._sequence, "method": method, "params": params}, deadline)
        while True:
            message = self._receive(deadline)
            if message.get("id") != self._sequence or "method" in message:
                continue
            if "error" in message:
                error = message["error"]
                if not isinstance(error, dict):
                    raise RuntimeError(f"{method} 返回的错误信息格式无效")
                raise RuntimeError(f"{method} 调用失败 ({error.get('code')}) {error.get('message')}")
            if not isinstance(message.get("result"), dict):
                raise RuntimeError(f"{method} 未返回有效结果")
            return message["result"]

    def pages(self, method: str, **params) -> Iterator[dict]:
        seen = set()
        if params.get("cursor"):
            seen.add(params["cursor"])
        while True:
            result = self.call(method, **params)
            rows = result.get("data")
            if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
                raise RuntimeError(f"{method} 分页数据格式无效")
            yield from rows
            cursor = result.get("nextCursor")
            if cursor is None or cursor == "":
                return
            if not isinstance(cursor, str) or cursor in seen:
                raise RuntimeError(f"{method} 分页游标无效或重复")
            seen.add(cursor)
            params["cursor"] = cursor
