# Check a CPU-only CUDA Explorer installation

These checks use the local Linux IDE, ISA Viewer and KernelBox. They compile and
inspect code without launching a GPU kernel. Run them from the repository root
after [installing CUDA 13.5.37](local.md#install-cuda-13537) and setting
`CUDA_HOME`. Use the same checkout and account in both terminals.

## Start the services

The first command needs a network connection. Once it reports that the tools
and examples are ready for `sm_120a`, the second can start offline.

```sh
uv run local.py --cpu --kbox-port 8766 --prepare
uv run --offline local.py --cpu --kbox-port 8766 --offline --no-browser
```

Leave this terminal open. In the [IDE](http://127.0.0.1:8764/), open the
unchanged `demo_saxpy_fma` starter and choose **Build**. Check for `FMUL` and
`FADD` in the SASS pane. In the [ISA Viewer](http://127.0.0.1:8765/#arch:sm_89/view:browse/FFMA),
wait for the FFMA page to load, then choose **SASS Static Check** and **Try FFMA**.
The encoded word should be `000fc200000000030000000201007223`.

## Check the compiler and KernelBox separately

In the second terminal, copy the `CX_CONFIG=...` assignment printed by the
launcher. Keep the configuration file private. The status response should show
`studio.cpu_only` as true and `kbox.gpu_available` as false.

```sh
export PATH="$CUDA_HOME/bin:$PATH"
uv run --offline cx.py --config "$CX_CONFIG" status
```

To inspect the compiler output independently, extract the `scale` example
into a fresh directory and compile it for SM 89.

```sh
out=$(mktemp -d)
python3 -c 'import json; print(json.load(open("examples/disassemble.json"))["kernel_source"])' > "$out/scale.cu"
nvcc -arch=sm_89 -ptx "$out/scale.cu" -o "$out/scale.ptx"
nvcc -arch=sm_89 -cubin "$out/scale.cu" -o "$out/scale.cubin"
nvdisasm "$out/scale.cubin" > "$out/scale.sass"
grep -E 'mul\.f32|st\.global' "$out/scale.ptx"
grep -E 'FMUL|STG' "$out/scale.sass"
```

If KernelBox refuses a source request with `cannot jail or limit`, the host
may lack Landlock. Keep the sandbox enabled. The following helper compiles
the same kernel locally and sends only the cubin and its metadata to KernelBox.

```sh
uv run --offline examples/scale_cubin.py --arch sm_89 |
  uv run --offline cx.py --config "$CX_CONFIG" --kbox call sass_analyze -
```

Look for `FMUL` and `STG.E` in the returned rows. With CUDA 13.5.37 at
revision `30e8390b813e`, this example produced 24 instructions. Other targets
or compiler versions may produce a different count. These checks provide no
evidence about runtime correctness or GPU performance.
