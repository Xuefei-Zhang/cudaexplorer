"""Only fixed job types and CUDA text cross the web boundary."""

import json
from pathlib import Path
import secrets
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
IMAGE = "ubuntu@sha256:4f838adc7181d9039ac795a7d0aba05a9bd9ecd480d294483169c5def983b64d"


def execute(job):
    if not isinstance(job, dict) or job.get("mode") not in ("compile", "run", "trace"):
        raise ValueError("请选择编译、运行或追踪。")
    src = job.get("source")
    if not isinstance(src, str) or not src.strip() or len(src.encode()) > 131072:
        raise ValueError("源文件不能为空，最大 128 KiB。")
    job = dict(
        mode=job["mode"],
        source=src,
        fma=job.get("fma", True) is True,
        fast=job.get("fast") is True,
        debug=job.get("debug") is True,
    )
    name = "cuda-lab-" + secrets.token_hex(10)
    cmd = [
        str(ROOT / "deploy/isolate"),
        "cpu" if job["mode"] == "compile" else "gpu",
        "--name",
        name,
        "--volume",
        f"{ROOT}/runner.py:/runner.py:ro",
        "--volume",
        f"{ROOT}/trace.so:/trace.so:ro",
        IMAGE,
        "/usr/bin/timeout",
        "-k",
        "1",
        "55",
        "/usr/bin/python3",
        "-I",
        "/runner.py",
    ]
    with tempfile.TemporaryFile() as log:
        try:
            p = subprocess.run(
                cmd,
                input=json.dumps(job).encode(),
                stdout=log,
                stderr=subprocess.PIPE,
                timeout=65,
            )
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["/usr/bin/docker", "rm", "-f", name], timeout=12, capture_output=True
            )
            raise RuntimeError("运行超时，容器已停止。")
        if p.returncode:
            raise RuntimeError(
                f"容器退出码 {p.returncode}  "
                + p.stderr[:1500].decode(errors="replace")
            )
        log.seek(0)
        return json.loads(log.read(8_000_000))
