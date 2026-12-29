"""The Focus server: one JSON object per line, Focus semantics, disconnect ends Focus."""

import asyncio
import json
import tempfile
from pathlib import Path

import pytest

from godox_control.socket import FocusServer


@pytest.fixture
def tmp_path():
    with tempfile.TemporaryDirectory() as d:
        yield Path(d)


async def _client_request(path, request):
    reader, writer = await asyncio.open_unix_connection(path=str(path))
    writer.write(json.dumps(request).encode() + b"\n")
    await writer.drain()
    line = await reader.readline()
    writer.close()
    return json.loads(line)


async def _start(tmp_path, state=False, calls=None):
    calls = calls if calls is not None else []

    async def handler(on):
        calls.append(on)
        return True, f"focus {'on' if on else 'off'}"

    async def state_handler():
        return {"focus": True, "brightness": 100, "cct": 5600, "message": "state"}

    server = FocusServer(
        tmp_path / "control.sock", handler, state_handler if state else None
    )
    assert await server.start()
    return server


async def test_focus_on_off(tmp_path):
    calls = []
    server = await _start(tmp_path, calls=calls)
    reader, writer = await asyncio.open_unix_connection(path=str(server.path))
    writer.write(json.dumps({"focus": True}).encode() + b"\n")
    await writer.drain()
    line = await reader.readline()
    reply = json.loads(line)
    assert reply["ok"] and reply["focus"]
    assert calls == [True]
    writer.write(json.dumps({"focus": False}).encode() + b"\n")
    await writer.drain()
    line = await reader.readline()
    reply = json.loads(line)
    assert reply["ok"] and not reply["focus"]
    assert calls == [True, False]
    writer.close()
    await server.close()


async def test_bad_request(tmp_path):
    server = await _start(tmp_path)
    reply = await _client_request(server.path, {"nope": True})
    assert not reply["ok"]
    assert reply["message"] == "bad request"
    await server.close()


async def test_state_reply(tmp_path):
    server = await _start(tmp_path, state=True)
    reply = await _client_request(server.path, {"state": True})
    assert reply["ok"]
    assert reply["brightness"] == 100
    assert reply["cct"] == 5600
    await server.close()


async def test_disconnect_ends_focus(tmp_path):
    calls = []
    server = await _start(tmp_path, calls=calls)
    reader, writer = await asyncio.open_unix_connection(path=str(server.path))
    writer.write(b'{"focus": true}\n')
    await writer.drain()
    await reader.readline()
    writer.close()
    # disconnect while Focus is on: the server must end it
    await asyncio.sleep(0.2)
    assert calls == [True, False]
    await server.close()


async def test_second_window_refused(tmp_path):
    server = await _start(tmp_path)

    async def handler(on):
        return True, ""

    other = FocusServer(server.path, handler)
    assert not await other.start()
    await server.close()
