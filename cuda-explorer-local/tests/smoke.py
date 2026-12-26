"""Run manually from the project root with python -m tests.smoke."""

import json
from pathlib import Path
from lab import execute
from runner import parse_trace


def run():
    assert parse_trace("ordinary text")[1] == "ordinary text"
    assert execute(dict(mode="compile", source="__global__ void k( {"))["status"] != 0
    plain = execute(
        dict(
            mode="compile",
            source='extern "C" __global__ void inc(float *a){a[threadIdx.x]+=1;}',
        )
    )
    assert plain["status"] == 0 and "sm_120a" in plain["ptx"] and "STG" in plain["sass"]
    print("Compiler diagnostics and kernel-only compilation OK")
    s = execute(dict(mode="trace", source=Path("examples/saxpy.cu").read_text()))
    assert s["status"] == 0 and "PASS" in s["stdout"] and "FFMA" in s["sass"]
    assert [x["kind"] for x in s["events"]] == [
        "alloc",
        "alloc",
        "copy",
        "copy",
        "kernel",
        "copy",
        "free",
        "free",
    ]
    assert sum(x["size"] for x in s["events"] if x["kind"] == "copy") == 12582912
    print("CUPTI sample validation OK")
    t = execute(dict(mode="run", source=Path("examples/rmsnorm.cu").read_text()))
    assert t["status"] == 0 and "PASS" in t["stdout"] and "CUDA Events" in t["stdout"]
    print(t["stdout"])
    denied = execute(
        dict(
            mode="run",
            source=(
                '#include <unistd.h>\nint main(){return (getuid()==65534 && '
                'access("/var/run/docker.sock",F_OK)!=0 && '
                f'access({json.dumps(str(Path.home()))},F_OK)!=0) ? 0 : 1;}}'
            ),
        )
    )
    assert denied["status"] == 0
    print("Unprivileged process, no Docker socket or home directory exposed")


if __name__ == "__main__":
    run()
