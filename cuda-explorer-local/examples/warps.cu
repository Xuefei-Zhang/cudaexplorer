// 一个 block 内有 8 个 warp，用每个 warp 的 lane 0 记录时间。
// 这是插桩实验，计时本身有开销。修改 64 后观察各 warp 的差异。
#include <cstdio>
#include <cmath>
struct Sample { unsigned long long first, last; unsigned sm; };
__device__ __forceinline__ unsigned long long now() {
    unsigned long long n;
    asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(n) :: "memory");
    return n;
}
extern "C" __global__ void stages(Sample *samples, float *out) {
    int t=threadIdx.x, warp=t/32;
    float v=1.0f+t;
    unsigned sm;
    asm volatile("mov.u32 %0, %%smid;" : "=r"(sm));
    __syncthreads();
    auto a=now();
    #pragma unroll 1
    for (int j=0;j<64*(warp+1);j++)
        v=fmaf(v, 1.00001f, 0.01f);
    out[t]=v;
    __syncwarp();
    auto b=now();
    if ((t%32)==0) samples[warp]={a,b,sm};
}
#define CHECK(expr) do { auto err = (expr); if (err) { \
    printf("%s\n", cudaGetErrorString(err)); return 1; } } while (0)
int main(){
    Sample *samples,h[8];
    float *out;
    CHECK(cudaMalloc(&out,256*sizeof(float)));
    CHECK(cudaMalloc(&samples,sizeof(h)));
    stages<<<1,256>>>(samples,out);
    CHECK(cudaGetLastError());
    CHECK(cudaMemcpy(h,samples,sizeof(h),cudaMemcpyDeviceToHost));
    auto base=h[0].first;
    for(auto r:h) if(r.first<base) base=r.first;
    for(int i=0;i<8;i++) {
        if (h[i].last<=h[i].first) return 2;
        printf("warp %d  SM %u  start %llu ns  duration %llu ns\n",
            i,h[i].sm,h[i].first-base,h[i].last-h[i].first);
    }
    CHECK(cudaFree(out)); CHECK(cudaFree(samples));
}
