# CUDA Lab · RTX PRO 6000 Blackwell

这个目录为 [CUDA Explorer](https://github.com/ademeure/cudaexplorer) 增加了一个可选的中文实验室。上游 Studio 以 CPU 模式提供原版 IDE、ISA Viewer 和编译工具。Lab 使用独立的 Docker 任务在本机 GPU 上运行 CUDA 程序，目标架构为 `sm_120a`。两者可以分开使用。

## 技术报告

- [CUDA Explorer 原站技术架构分析](reports/cuda-explorer-architecture.html) · [下载单文件 HTML](https://github.com/Xuefei-Zhang/cudaexplorer/raw/refs/heads/workstation-lab/cuda-explorer-local/reports/cuda-explorer-architecture.html)。下载后用浏览器打开，正文、代码和四张图均可离线阅读。
- [RTX PRO 6000 部署与真机验收](reports/workstation-verification.md) 记录了原版 GPU 模式的限制、个人版的实测结果和 RMSNorm 对照数据。

## 第一次实验

打开 SAXPY，点击「运行并追踪」。先检查输出中的 `PASS`，再点击 SASS 的 `FFMA` 查看对应源码。取消勾选 FMA 并重新编译，观察 `FMUL` 和 `FADD`。仅编译时可以只写 kernel，运行时需要包含 `main()`。

| 示例 | 可以观察的结果 |
| --- | --- |
| SAXPY | PTX、SASS、活跃寄存器、CUPTI 分配、拷贝和 kernel 活动 |
| RMSNorm | 与 CUDA 参考实现的误差、CUDA Events 平均耗时 |
| Warp 时间线 | 由每个 warp 的 lane 0 记录的插桩时间区间 |
| 线程与访存 | 32 个线程的地址落在哪些 32 字节区间 |

Warp 插桩会引入开销。地址区间只能用来分析访问模式。实际硬件事务数需要另行测量。Lab 目前没有实现动态 SASS 逐指令追踪或 Nsight Compute 报告。

## 构建和验证

本分支基于上游 `30e8390b813e60d0a82d1a1cb873379724b88dbc`。示例路径按仓库位于 `~/projects/cudaexplorer` 编写。使用其他路径时请同步调整 `deploy/` 下的 systemd 服务和 `cx`。

- 参考环境为 Ubuntu 24.04 x86-64、Python 3.12、uv、Node.js、npm、G++、Make 和 Docker。当前用户需要有运行 Docker 任务的权限。
- `deploy/isolate` 从 `~/cuda-13.5.37/usr/local/cuda-13.5` 只读挂载 CUDA 13.5.37 编译工具，从 `/usr/local/cuda-13.2/extras/CUPTI` 挂载 CUPTI。使用其他安装位置时，同时检查 `Makefile`、`deploy/isolate` 和 `deploy/cuda-studio.service`。
- 容器依赖宿主机的编译器、系统库和 NVIDIA 驱动，使用 `/dev/nvidia0`。先检查这些路径和设备是否对应目标工作站。

在仓库根目录执行下面的命令。首次构建需要下载依赖和固定摘要的 Ubuntu 镜像。

```bash
cd cuda-explorer-local
uv venv --no-project --python /usr/bin/python3
uv pip install --python .venv/bin/python -r requirements.txt
npm ci --ignore-scripts
npm run build
make
docker pull "$(.venv/bin/python -c 'from lab import IMAGE; print(IMAGE)')"
.venv/bin/python -m tests.smoke
```

测试会实际运行 GPU 任务，检查编译诊断、PTX、SASS、CUPTI、数值结果和部分容器权限。

## 私有 Web 访问

**仅供工作站所有者运行可信代码。** Docker 任务禁用网络，以非特权用户执行，使用只读根文件系统和临时工作区。它仍可读取挂载的宿主机工具和库，运行时还可访问 GPU。容器资源限制不限制 GPU 显存。请勿向公网开放或用作多用户代码执行服务。

Lab 要求工作站以个人账户接入 Tailscale，启用 MagicDNS 和 HTTPS。服务从本机 Tailscale 状态读取所有者，并校验 Serve 转发的身份和来源。先确认所需端口没有被其他 Serve 配置占用。以下命令在实验室目录执行。

```bash
mkdir -p ~/.config/systemd/user
systemctl --user link "$PWD/deploy/cuda-lab.service"
systemctl --user daemon-reload
systemctl --user start cuda-lab.service
tailscale serve --bg --https=8767 "unix:$XDG_RUNTIME_DIR/cuda-lab/lab.sock"
```

使用同一账户登录的设备可打开 Serve 输出的 HTTPS 地址。工作站的 Tailscale IPv4 地址上还有一个 HTTP 跳转入口，端口为 8768。请保留 Serve 的私有访问模式。

可选的「中文导师」调用本机 `127.0.0.1:9070` 的兼容接口，模型名称为 `Qwen3.6-27B-FP8`。提问时会发送问题、部分源码和实验摘要。模型未启动时仍可编译、运行及追踪。

## 可选的原版 Studio 与 Codex

先按 [上游本地部署指南](../docs/local.md) 准备依赖。以下命令从仓库根目录执行。Studio 使用本地端口 8764、8765 和 8766。只有 IDE 与 ISA Viewer 通过 Lab 的代理提供给浏览器。

```bash
export CUDA_HOME="$HOME/cuda-13.5.37/usr/local/cuda-13.5"
uv run local.py --cpu --kbox-port 8766 --prepare
cd cuda-explorer-local
systemctl --user link "$PWD/deploy/cuda-studio.service"
systemctl --user daemon-reload
systemctl --user start cuda-studio.service
tailscale serve --bg --https=8770 "unix:$XDG_RUNTIME_DIR/cuda-lab/studio.sock"
```

待 Studio 就绪后，在实验室目录执行 `.venv/bin/python -m tests.codex_mcp`，通过本机 Codex 检查两个 MCP 服务。运行 `./deploy/codex-cuda` 可为当前 Codex 进程加载相同配置。Lab 的 GPU 任务与原版 KernelBox 的 CPU 模式相互独立。
