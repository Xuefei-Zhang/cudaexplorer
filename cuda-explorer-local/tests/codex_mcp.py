"""Handshake and direct stdio tool call. No model turn, no global config writes."""

import subprocess as sp
import os
import pathlib
import json
import tempfile
import signal

root = pathlib.Path(__file__).resolve().parents[1]


def run(p):
    def post(req):
        p.stdin.write(json.dumps(req) + "\n")
        p.stdin.flush()

    def call(i, method, params):
        post(dict(id=i, method=method, params=params))
        while True:
            line = p.stdout.readline()
            if not line:
                raise RuntimeError("Codex exited")
            x = json.loads(line)
            if x.get("id") != i:
                continue
            if "error" in x:
                raise RuntimeError(x["error"])
            return x["result"]

    call(
        1,
        "initialize",
        dict(
            clientInfo=dict(name="cudalab", version="1.0.0"),
            capabilities={"experimentalApi": True},
        ),
    )
    post(dict(method="initialized", params={}))
    th = call(
        2,
        "thread/start",
        dict(
            ephemeral=True, cwd=os.getcwd(), approvalPolicy="never", sandbox="read-only"
        ),
    )
    tid = th["thread"]["id"]
    print("Codex thread initialized without model turn")
    for i, (name, tool, args) in enumerate(
        [
            ("kernelscope", "list_kernels", {"limit": 2}),
            ("kernelbox", "gpu_catalog", {}),
        ]
    ):
        servers = call(
            3 + i * 2, "mcpServerStatus/list", dict(serverName=name, threadId=tid)
        )["data"]
        print(name, len(servers[0]["tools"]), "tools")
        result = call(
            4 + i * 2,
            "mcpServer/tool/call",
            dict(server=name, tool=tool, threadId=tid, arguments=args),
        )
        assert not result.get("isError"), str(result)[:300]
        content = result.get("structuredContent") or json.loads(
            result["content"][0]["text"]
        )
        assert content.get("ok") is not False, str(content)[:300]
        print(
            name,
            tool,
            "ok",
            content.get("total") if i == 0 else content.get("omitted_gpu_type_runs_on"),
        )


with tempfile.TemporaryDirectory(dir=pathlib.Path.home() / ".cache") as tmp:
    home = pathlib.Path(tmp)
    setup = sp.check_output([root / "deploy/cx", "config", "--for", "codex"])
    (home / "config.toml").write_bytes(setup)
    p = sp.Popen(
        ["codex", "app-server"],
        cwd=home,
        env={"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "CODEX_HOME": tmp},
        stdin=sp.PIPE,
        stdout=sp.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        run(p)
    finally:
        p.stdin.close()
        try:
            p.wait(timeout=6)
        except sp.TimeoutExpired:
            os.killpg(p.pid, signal.SIGTERM)
