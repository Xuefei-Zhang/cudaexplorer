// 每个 block 处理一行。试着把 T 从 256 改成 128 或 512。
#include <cstdio>
#include <cmath>
#include <vector>
constexpr int rows=512, width=1024, T=256;
constexpr float eps=1e-5f;
#define CHECK(expr) do { auto err = (expr); if (err) { \
    printf("%s\n", cudaGetErrorString(err)); return 1; } } while (0)

extern "C" __global__ void rmsnorm(const float *x, float *y) {
    int base = blockIdx.x * width, t = threadIdx.x;
    __shared__ float sums[T];
    float sum=0;
    for (int i=t; i<width; i+=T) {
        float v = x[base+i];
        sum += v*v;
    }
    sums[t]=sum;
    __syncthreads();
    for (int stride=T/2; stride>0; stride>>=1) {
        if (t<stride) sums[t]+=sums[t+stride];
        __syncthreads();
    }
    float scale=rsqrtf(sums[0]/width + eps);
    for(int i=t;i<width;i+=T) y[base+i]=x[base+i]*scale;
}

// 独立 CUDA 参考实现，每行单线程，用 double 做归约。
extern "C" __global__ void reference(const float *x, float *y) {
    int base=(blockIdx.x*blockDim.x+threadIdx.x)*width;
    if (base>=rows*width) return;
    double sum=0;
    for(int i=0;i<width;i++) {
        double v=x[base+i];
        sum+=v*v;
    }
    double scale=1.0/sqrt(sum/width+eps);
    for(int i=0;i<width;i++) y[base+i]=x[base+i]*scale;
}

int main(){
    constexpr int n=rows*width, loops=50;
    size_t size=n*sizeof(float);
    float *x,*y,*ref;
    std::vector<float> h(n),gold(n);
    for (int i=0;i<n;i++) h[i]=((i*97)%1009-504)/512.f;
    CHECK(cudaMalloc(&x,size));
    CHECK(cudaMalloc(&y,size));
    CHECK(cudaMalloc(&ref,size));
    CHECK(cudaMemcpy(x,h.data(),size,cudaMemcpyHostToDevice));
    reference<<<(rows+31)/32,32>>>(x,ref);
    CHECK(cudaGetLastError());
    CHECK(cudaMemcpy(gold.data(),ref,size,cudaMemcpyDeviceToHost));
    constexpr float tolerance=2e-5f;
    float maxerr=0;
    for(int j=0;j<5;j++){
        rmsnorm<<<rows,T>>>(x,y);
        CHECK(cudaGetLastError());
        CHECK(cudaMemcpy(h.data(),y,size,cudaMemcpyDeviceToHost));
        for(int i=0;i<n;i++) {
            float e=fabsf(h[i]-gold[i]);
            if(!std::isfinite(e)||e>tolerance) {
                printf("FAIL: element %d, abs error %g\n",i,e);
                return 2;
            }
            maxerr=fmaxf(maxerr,e);
        }
    }
    printf("PASS · CUDA reference × 5 · %d values/run · max |Δ| = %.4g ≤ %.4g\n",n,maxerr,tolerance);
    cudaEvent_t begin,end;
    CHECK(cudaEventCreate(&begin));
    CHECK(cudaEventCreate(&end));
    CHECK(cudaEventRecord(begin));
    for(int i=0;i<loops;i++) rmsnorm<<<rows,T>>>(x,y);
    CHECK(cudaGetLastError());
    CHECK(cudaEventRecord(end));
    CHECK(cudaEventSynchronize(end));
    float ms=0;
    CHECK(cudaEventElapsedTime(&ms,begin,end));
    printf("CUDA Events · %d launches · mean %.3f µs (T=%d)\n",loops,ms*1000/loops,T);
    CHECK(cudaFree(x)); CHECK(cudaFree(y)); CHECK(cudaFree(ref));
}
