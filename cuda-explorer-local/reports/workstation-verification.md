# RTX PRO 6000 上的 CUDA Explorer 部署与验收记录

2026-12-27 · 公开版

[上游版本 30e8390](https://github.com/ademeure/cudaexplorer/tree/30e8390b813e60d0a82d1a1cb873379724b88dbc) 的 Studio 通过了 CPU 编译与指令分析验收。原版 GPU 模式受 Landlock ABI 限制。下文中的真机计时、CUPTI 和教学实验来自 [CUDA Lab](../README.md) 的独立执行路径。两套服务经私有网络访问，未接入 Modal。

本报告只记录上述版本和测试环境的结果。安装步骤见 [部署说明](../README.md)。

## 第一课，观察一行代码

1. 打开中文实验室，选择 SAXPY。点击左侧的 `y[i] = a * x[i] + y[i]`，右边会标出该行对应的 SASS。切换 PTX，比较虚拟指令和目标 GPU 指令。勾选「机器码」查看编码。
2. 关闭 FMA，点「编译」。本机默认示例的 `FFMA` 变成了 `FMUL` 和 `FADD`。融合乘加只有一次最终舍入。示例用的数恰好可以精确表示，适合先验证指令变化。研究舍入误差可再看原版的 `demo_saxpy_fma`。
3. 点击「运行并追踪」。每个数组有 1,048,576 个 float，各占 4 MiB。两次上传和一次下载合计搬运 12 MiB。分配峰值记录为 8 MiB。两者含义不同，也都不代表芯片内部的 DRAM 流量。
4. 点击「中文导师」，试着问「为什么有些 CUDA 行对应多条 SASS，而另一些行没有机器指令？」模型只在提问时读取前 5,500 个源码字符及有限的实验摘要。测量结果以程序、编译器和 CUPTI 输出为准，模型可能误算数字或推断过度。

### 接下来三个实验

| 实验 | 改一处 | 先预测，再看实测 |
|---|---|---|
| RMSNorm | 将线程数 T 从 256 改到 128 | 先看 5 次参考比较，再看静态共享内存和 50 次启动的平均耗时。固定输入，只做行归一化，没有可学习的权重。 |
| Warp 时间线 | 将循环上限从 `64*(warp+1)` 改到 256 | 观察 8 个 warp 的区间能否趋近。每个 warp 由 lane 0 写回时间戳，区间包含等待和插桩成本。 |
| 线程与访存 | 把 stride 从 1 改为 8 | 同一 warp 的 32 个线程从覆盖 4 个 32 B 地址段变为 32 个。图按实测地址偏移计算，实际缓存命中或总线事务还需要计数器。 |

实验室支持单文件 CUDA C++17。纯 kernel 可编译，运行需要 `main()` 负责分配、传参和启动。构建使用 `nvcc --keep` 保存同一次编译的 PTX 与 cubin，再用 `nvdisasm` 读取 SASS、编码、行号和寄存器活跃情况，用 `cuobjdump`、PTXAS 日志查看资源。未展示所有私有编译 IR。草稿按浏览器和示例保存，重要修改请下载源码。原版 IDE 有独立项目库，两个编辑器不自动同步。

## 本机实测

| 检查项 | 结果 |
|---|---|
| GPU | NVIDIA RTX PRO 6000 Blackwell Workstation Edition，97,887 MiB，Compute Capability 12.0，目标 sm_120a |
| 系统 | x86-64 Linux 6.17.0-40-generic，驱动 595.112.07，Landlock 已启用，ABI 7 |
| 原有 CUDA | /usr/local/cuda 仍指向 13.2，NVCC、PTXAS、nvdisasm、cuobjdump 均为 13.2.78，NVRTC 13.2 |
| 并行工具链 | ~/cuda-13.5.37/usr/local/cuda-13.5，前述四个工具均为 13.5.37，NVRTC API 返回 13.5。20 个软件包按 NVIDIA 软件源校验值检查后解包。 |
| 其他工具 | GCC 13.3.0，uv 0.11.30，托管 Python 3.12.13，Nsight Compute 2026.1.1，Nsight Systems 2025.6.3，个人版使用系统 13.2 配套的 CUPTI |

### 原版路径

第一轮本地构建把用户的 Rust 镜像名嵌入了汇编器，导致 SHA-256 不同。通过用户主目录以外的干净工作副本构建，并将经核验的产物和清单同步到正式工作目录，原版再次检查通过。未重写上游校验值。以后升级时如遇相同情况，应在不继承用户 Cargo 镜像配置的干净目录构建。

- `uv run local.py --cpu --prepare` 成功。汇编器哈希和发布清单完全一致，10 个原生库全部通过，安装了 sm_120a 的首个样例。
- `uv run local.py --gpu --no-browser` 在主机检查阶段停止。[上游 GPU 沙箱](https://github.com/ademeure/cudaexplorer/blob/30e8390b813e60d0a82d1a1cb873379724b88dbc/docs/local.md#landlock) 要求 ABI 8，以便用 TSYNC 同步限制 CUDA 已创建的线程。当前 ABI 7。本次未升级内核，也没有关闭隔离。
- 验收时原版服务运行 `--cpu --kbox-port 8766`。原版可编辑、编译、查指令，页面中的 RTX PRO 6000 表示编译目标。KernelBox 报告没有可选 GPU。原版 Run、Perf、自动 Warp Timeline、CUDA 和 SASS 指令级动态 Trace 以及 GPU MCP 调度仍待验证。
- 用 Nsight Compute 采集 `sm__cycles_elapsed.avg`，即使在干净环境中仍返回 `ERR_NVGPUCTRPERM`。驱动 `RmProfilingAdminOnly=1`。需要单独安排有权限的受控采集，升级 Landlock 不会改变计数器权限。未给 Web 服务提权。参见 [NVIDIA 的权限说明](https://developer.nvidia.com/ERR_NVGPUCTRPERM)。

### 个人版真机路径

| 验收内容 | 结果 |
|---|---|
| GPU 执行、编译与映射 | 13.5.37 编译原生 sm_120a，SAXPY 全量校验通过。浏览器已验证源码定位、FMA 切换、PTX、SASS、活跃寄存器和真机执行。 |
| 参考正确性 | RMSNorm 与独立双精度累加的 CUDA 参考实现比较，5 轮，每轮 524,288 项，最大绝对误差 2.384e-7，容差 2e-5。只覆盖这组输入。 |
| 计时 | 一轮无 CUPTI 的 CUDA Events 实验，50 次启动平均 2.078 µs。共享工作站上有波动，不能当作稳定性能基准。 |
| 追踪 | SAXPY 的 CUPTI 时间线采到 2 次分配、3 次拷贝、1 次 kernel、2 次释放。另有 8 个 warp 的手动计时和线程读取地址插桩。CUPTI 活动不提供逐条 SASS 的执行记录。 |
| AI 和 MCP | 本机 Qwen 已基于实验输出返回中文解释。Codex 0.180.0 的独立 app-server 会话通过 stdio 调用 KernelScope 的 list_kernels 和 KernelBox 的 gpu_catalog，分别发现 80 和 31 个工具。没有发起模型回合。Codex 还提示 bubblewrap 用户命名空间受限，未更改主机策略。 |

### 补充实验 · RMSNorm 线程块大小

[示例源码](../examples/rmsnorm.cu) 固定为 512 行，每行 1,024 个元素。每轮先对照 CUDA 参考实现检查 5 次，再用 CUDA Events 记录 50 次启动的平均耗时。表中单位为微秒，三轮测试顺序依次为 128 → 256 → 512、512 → 128 → 256 和 256 → 512 → 128。

| 每块线程数 | 第 1 轮 | 第 2 轮 | 第 3 轮 | 三轮中位数 |
|---:|---:|---:|---:|---:|
| 128 | 2.451 | 2.401 | 2.431 | 2.431 |
| 256 | 2.115 | 2.074 | 2.136 | 2.115 |
| 512 | 2.385 | 2.392 | 2.386 | 2.386 |

九组结果全部通过，最大绝对误差均为 2.384 × 10⁻⁷。此表为独立的轮换实验。上表的 2.078 µs 来自首次验收。另一次独立采样在 T=256 时得到 13.670 µs，原因未确定。工作站负载会波动，这组结果只能描述当前形状下的观察。

## 运行与维护

原版的三个内部服务使用回环地址。私有 HTTPS 入口检查访问者身份与来源，IDE 代理不转发 MCP。浏览器验收从工作站本机经 Tailscale 地址完成，未在第二台实体设备上复测。

个人版 Docker 任务以非 root 用户执行，禁用网络，使用只读根文件系统和临时工作区。单任务上限为 4 GiB 主机内存、4 个 CPU 和 96 个进程，实验程序超时为 10 秒。GPU 显存和调度没有硬隔离，只适用于所有者运行可信代码。

按照 [部署说明](../README.md) 启动服务后，可在仓库的 `cuda-explorer-local/` 目录检查服务及 MCP 状态。

```bash
systemctl --user status cuda-studio cuda-lab
journalctl --user -u cuda-studio -u cuda-lab -n 60
./deploy/cx status
./deploy/cx --studio call list_kernels '{"limit":3}'
./deploy/codex-cuda mcp get kernelscope
```

## 后续开发顺序

1. 先把四个实验做成可保存的中文课程。每次编辑先预测结果，再运行和解释。为每个指标标明来源、单位、输入形状、是否启用追踪及编译参数。
2. 把原版 Launch Plan 的 grid、block、尾部掩码和显存布局引入课程。按源码行关联 PTX、SASS、cubin、设备链接和运行参数。明确标示哪些信息来自实测，哪些来自静态分析。
3. 具备 ABI 8 后，在独立项目目录验收原版 KernelBox。依次检查正确性、无插桩基准、自动 Warp Timeline、CUDA 与 SASS Trace 的输出一致性。另行验证 NCU 权限后再做带宽和停顿分析。
4. 让导师通过只读 MCP 引用实际构建版本和测量记录。误差、带宽换算和统计由程序完成。模型给出假设与下一次实验，避免把缺少硬件证据的猜测写成结论。

## 这次 GitHub 为什么慢

正式仓库在上述提交中有 6,346 个文件，原始文件合计约 642.6 MiB，指令表目录约 326.2 MiB，调度数据约 169.2 MiB。GitHub 统计的仓库大小约 260 MiB，与解包后的文件大小不同。

本次重复下载同一 1 MiB 片段时有两次 HTTP 503，一次约 95 KiB/s，另一次经其他路径约 454 KiB/s。长连接也出现过 TLS 中断。样本说明链路不稳定，无法据此确定故障环节。最后通过分批获取和 Git 对象校验完成检出。
