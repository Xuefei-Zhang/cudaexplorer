// 比较 stride = 1、2、4、8，观察一个 warp 的读地址分布。
// 每个格子表示一个线程。相同编号表示落在同一段 32 字节的地址范围内。
#include <cstdio>
#include <cstdint>
constexpr int stride = 1;
static_assert(stride >= 1 && stride <= 32);
struct Read { unsigned bytes; int value; };

extern "C" __global__ void gather(const int *in, Read *trace) {
    unsigned lane = threadIdx.x;
    const int *addr = in + lane*stride;
    int value = *addr;
    trace[lane] = {unsigned(uintptr_t(addr)-uintptr_t(in)), value};
}

#define CHECK(expr) do { auto err = (expr); if (err) { \
    printf("%s\n", cudaGetErrorString(err)); return 1; } } while (0)
int main() {
    int data[32*stride], *in;
    Read h[32], *trace;
    for (int i=0; i<32*stride; i++) data[i]=10+i;
    CHECK(cudaMalloc(&in,sizeof(data)));
    CHECK(cudaMalloc(&trace,sizeof(h)));
    CHECK(cudaMemcpy(in,data,sizeof(data),cudaMemcpyHostToDevice));
    gather<<<1,32>>>(in,trace);
    CHECK(cudaGetLastError());
    CHECK(cudaMemcpy(h,trace,sizeof(h),cudaMemcpyDeviceToHost));
    for (int t=0;t<32;t++) {
        if (h[t].value!=data[t*stride]) return 2;
        printf("lane %d  offset %u  value %d\n",t,h[t].bytes,h[t].value);
    }
    CHECK(cudaFree(trace));
    CHECK(cudaFree(in));
}
