"""Exercise PowerBridge through the official MCP client on a disposable instance."""

from contextlib import asynccontextmanager
import asyncio
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import uuid

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


BRIDGE = Path(__file__).with_name("bridge.py")
WORK = BRIDGE.parent / ".powerbridge"


def check(condition, label):
    if not condition:
        raise AssertionError(label)
    print(f"PASS  {label}", flush=True)


async def call(session, name, /, **args):
    response = await session.call_tool(name, args)
    if response.isError:
        raise AssertionError(f"MCP tool error in {name}: {response.content}")
    return response.structuredContent


async def result(session, identifier, until=None, **args):
    for _ in range(100):
        item = await call(session, "get_execution_result", execution_id=identifier, **args)
        if item["status"] == until or item["status"] not in {"queued", "running", "cancelling"}:
            return item
        await asyncio.sleep(0.1)
    raise AssertionError("Execution result did not reach the expected state")


@asynccontextmanager
async def client(url, headers):
    async with httpx.AsyncClient(headers=headers, trust_env=False) as http:
        async with streamable_http_client(f"{url}/mcp", http_client=http) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield session


async def test(state, port):
    def admin(*args):
        subprocess.run([sys.executable, str(BRIDGE), "--state", str(state), *args],
                       check=True, capture_output=True)

    def spawn():
        return subprocess.Popen(
            [sys.executable, str(BRIDGE), "--state", str(state), "serve", "--port", str(port)],
            env=os.environ | {"POWERBRIDGE_TEST_SECRET": "must-not-be-inherited"},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    admin("init")
    credential = (state / "local.key").read_text()
    auth = {"Authorization": f"Bearer {credential}"}
    tunnel = {"X-PowerBridge-Key": (state / "tunnel.key").read_text()}
    url = f"http://127.0.0.1:{port}"
    subdirectory = state / "workspace" / "test project"
    subdirectory.mkdir()
    process = spawn()
    try:
        async with httpx.AsyncClient(trust_env=False) as http:
            async def health(headers):
                return await http.get(f"{url}/healthz", headers=headers)

            for _ in range(50):
                try:
                    if (await health(auth)).status_code == 200:
                        break
                except httpx.ConnectError:
                    pass
                await asyncio.sleep(0.1)
            check((await health({})).status_code == 401
                  and (await health({"Authorization": "Bearer invalid"})).status_code == 401
                  and (await health(auth | tunnel)).status_code == 401
                  and (await http.post(f"{url}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})).status_code == 401,
                  "reject missing, wrong and conflicting credentials")
            async with client(url, auth) as mcp:
                tools = await mcp.list_tools()
                expected = {"execute_powershell", "execute_python", "get_system_status", "get_working_directory",
                            "set_working_directory", "get_execution_result", "cancel_execution",
                            "list_active_sessions", "get_execution_history", "health_check"}
                check({tool.name for tool in tools.tools} == expected, "MCP initializes and lists all ten tools")
                execution_tool = next(tool for tool in tools.tools if tool.name == "execute_powershell")
                check(execution_tool.annotations.readOnlyHint is False, "execution advertises write capability")
                await call(mcp, "set_working_directory", path=str(subdirectory), session="tests")
                key = uuid.uuid4().hex
                ps_args = {"command": "Set-Content -LiteralPath proof.txt -Value 'powerbridge'; Get-Content proof.txt",
                           "session": "tests", "request_id": key}
                ps = await call(mcp, "execute_powershell", **ps_args)
                done = await result(mcp, ps["id"])
                check(done["exit_code"] == 0 and done["stdout"]["text"].strip() == "powerbridge"
                      and (subdirectory / "proof.txt").exists(), "PowerShell write and stdout without approval")
                check((await call(mcp, "execute_powershell", **ps_args))["id"] == key
                      and "error" in await call(mcp, "execute_powershell", **(ps_args | {"command": "Get-Date"})),
                      "request IDs support safe retry and reject changed commands")

                source = ("import os, sys, ctypes\n"
                          "assert 'POWERBRIDGE_TEST_SECRET' not in os.environ\n"
                          "assert not ctypes.windll.shell32.IsUserAnAdmin()\n"
                          "print('ok-✓')\nprint('python diagnostic', file=sys.stderr)\nraise SystemExit(7)")
                py = await call(mcp, "execute_python", script=source)
                done = await result(mcp, py["id"])
                check(done["exit_code"] == 7 and "ok-✓" in done["stdout"]["text"]
                      and "python diagnostic" in done["stderr"]["text"],
                      "Python stdout, stderr, exit code and Unicode with limited privileges and environment")
                failed = await call(mcp, "execute_powershell", command="throw 'PowerBridge test error'")
                done = await result(mcp, failed["id"])
                check(done["exit_code"] == 1 and "PowerBridge test error" in done["stderr"]["text"], "PowerShell error handling")

                large = await call(mcp, "execute_python", script="print('abcdefgh' * 20000)" + " " * 10000)
                first = await result(mcp, large["id"], limit=4)
                second = await result(mcp, large["id"], stdout_offset=first["stdout"]["next_offset"], limit=4)
                check(first["stdout"]["text"] == "abcd" and second["stdout"]["text"] == "efgh"
                      and second["stdout"]["truncated"], "long input, bounded output and pagination")
                redaction_source = (
                    "from pathlib import Path\n"
                    "print(Path('../local.key').read_text())\n"
                    "print('password=' + 'mock-credential')\n"
                )
                scrubbed = await call(mcp, "execute_python", script=redaction_source)
                done = await result(mcp, scrubbed["id"])
                check(done["stdout"]["text"].count("[REDACTED]") == 2 and credential not in done["stdout"]["text"]
                      and "mock-credential" not in done["stdout"]["text"], "bridge key and sample password redaction")
                async with client(url, tunnel) as remote:
                    check((await call(remote, "health_check"))["status"] == "ready"
                          and "error" in await call(remote, "get_execution_result", execution_id=key),
                          "tunnel header authenticates with separate history")
                timed = await call(mcp, "execute_python", script="import time; time.sleep(15)", timeout_seconds=1)
                check((await result(mcp, timed["id"]))["status"] == "timed_out", "command timeout")

                child = "import time; from pathlib import Path; time.sleep(2); Path('escaped.txt').touch()"
                source = f"import subprocess, sys, time; subprocess.Popen([sys.executable, '-c', {child!r}]); print('spawned'); time.sleep(20)"
                job = await call(mcp, "execute_python", script=source, session="tests")
                await result(mcp, job["id"], "running")
                await asyncio.sleep(0.55)
                await call(mcp, "cancel_execution", execution_id=job["id"])
                cancelled = await result(mcp, job["id"])
                await asyncio.sleep(2.1)
                check(cancelled["status"] == "cancelled" and "spawned" in cancelled["stdout"]["text"]
                      and not (subdirectory / "escaped.txt").exists(), "cancellation kills the descendant process")

                stop = await call(mcp, "execute_powershell", command="Start-Sleep -Seconds 15")
                await result(mcp, stop["id"], "running")
                admin("stop")
                check((await health(auth)).status_code == 503, "emergency stop denies MCP access")
                await asyncio.sleep(0.25)
                admin("resume")
                check((await result(mcp, stop["id"]))["status"] == "cancelled", "emergency stop cancels active work")
                check(any(row["id"] == key for row in (await call(mcp, "get_execution_history"))["executions"]),
                      "execution history recorded")

            admin("shutdown")
            process.wait(timeout=10)
            process = spawn()
            for _ in range(50):
                try:
                    if (await health(auth)).status_code == 200:
                        break
                except httpx.ConnectError:
                    pass
                await asyncio.sleep(0.1)
            async with client(url, auth) as mcp:
                directory = await call(mcp, "get_working_directory", session="tests")
                sessions = await call(mcp, "list_active_sessions")
                check(Path(directory["cwd"]) == subdirectory
                      and any(item["id"] == "tests" for item in sessions["sessions"]),
                      "working directory and session list persist across service restart")
            admin("rotate", "local")
            replacement = {"Authorization": "Bearer " + (state / "local.key").read_text()}
            check((await health(auth)).status_code == 401 and (await health(replacement)).status_code == 200,
                  "old credential revoked immediately")
    finally:
        if process.poll() is None:
            admin("shutdown")
            process.wait(timeout=10)


if __name__ == "__main__":
    WORK.mkdir(exist_ok=True)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="powerbridge-test-", dir=WORK) as state:
        asyncio.run(test(Path(state), port))
