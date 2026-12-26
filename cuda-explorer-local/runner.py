"""Executed as nobody inside an ephemeral, disconnected container."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def read(f, limit):
    f.seek(0)
    data = f.read(limit + 1)
    return data[:limit].decode(errors="replace") + (
        "\n… [已截断]" if len(data) > limit else ""
    )


def invoke(cmd, timeout=12, env=None, limit=1_000_000):
    with tempfile.TemporaryFile() as log:
        try:
            p = subprocess.run(
                cmd,
                timeout=timeout,
                stdout=log,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                env=env,
            )
            return p.returncode, read(log, limit)
        except subprocess.TimeoutExpired:
            return 124, read(log, limit) + "\n超时，已终止任务。"


def parse_trace(log):
    events, lines = [], []
    for line in log.splitlines():
        if line.startswith("@cx\t"):
            try:
                _, kind, start, end, stream, size, *detail = line.split("\t")
                event = dict(
                    kind=kind,
                    start=int(start),
                    duration=int(end) - int(start),
                    stream=int(stream),
                    size=int(size),
                    name=detail[-1],
                )
                if kind == "kernel":
                    event.update(
                        reg=int(detail[0]),
                        shared=int(detail[1]),
                        grid=detail[2],
                        block=detail[3],
                    )
                events.append(event)
                continue
            except (ValueError, IndexError):
                pass
        lines.append(line)
    events.sort(key=lambda e: e["start"])
    if events:
        base = events[0]["start"]
        for e in events:
            e["start"] -= base
    return events, "\n".join(lines)


def main():
    job = json.load(sys.stdin)
    Path("main.cu").write_text(job["source"])
    run = job["mode"] != "compile"
    args = [
        "nvcc",
        "-gencode",
        "arch=compute_120a,code=sm_120a",
        "-std=c++17",
        "--keep",
        "-lineinfo",
        "--source-in-ptx",
        "-Xptxas=-v",
        "--fmad=" + ("true" if job["fma"] else "false"),
    ]
    if job["fast"]:
        args.insert(-1, "--use_fast_math")
    if job["debug"]:
        args.append("-Xptxas=-O0")
    args += ["-o", "app", "main.cu"] if run else ["-c", "main.cu"]
    start = time.monotonic()
    rc, log = invoke(args, timeout=30, limit=64000)
    res = dict(
        command=" ".join(args),
        log=log,
        build_ms=round((time.monotonic() - start) * 1000),
        status=rc,
        events=[],
        stdout="",
        mode=job["mode"],
    )
    if Path("main.ptx").exists():
        with open("main.ptx", "rb") as ptx:
            res["ptx"] = read(ptx, 1_000_000)
    if Path("main.cubin").exists():
        res["cubin_bytes"] = Path("main.cubin").stat().st_size
        for name, cmd in (
            ("sass", ["nvdisasm", "-g", "-c", "-hex"]),
            ("live", ["nvdisasm", "-c", "-lrm", "count"]),
            ("resources", ["cuobjdump", "-res-usage"]),
        ):
            code, output = invoke(cmd + ["main.cubin"])
            res[name] = output
            if code:
                res["log"] += f"\n{name} exit {code}: {output[:500]}"
    if not rc and run:
        env = dict(os.environ, CUDA_CACHE_DISABLE="1")
        if job["mode"] == "trace":
            env["CUDA_INJECTION64_PATH"] = "/trace.so"
        rc, out = invoke(["./app"], timeout=10, env=env, limit=600_000)
        res["events"], res["stdout"] = parse_trace(out)
        res.update(exit=rc, status=rc)
    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
