// y = a * x + y · try switching FMA contraction off
#include <cstdio>
#include <vector>
#include <cmath>

extern "C" __global__ void saxpy(float a, const float *x,
                                float *y, int n) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < n) {
        y[i] = a * x[i] + y[i];
    }
}

#define CHECK(expr) do { auto err = (expr); if (err) { \
    printf("%s\n", cudaGetErrorString(err)); return 1; } } while (0)

int main() {
    constexpr int n = 1 << 20, threads = 256;
    constexpr size_t bytes = n * sizeof(float);
    std::vector<float> h(n, 2.0f);
    float *x, *y;
    CHECK(cudaMalloc(&x, bytes));
    CHECK(cudaMalloc(&y, bytes));
    CHECK(cudaMemcpy(x, h.data(), bytes, cudaMemcpyHostToDevice));
    CHECK(cudaMemcpy(y, h.data(), bytes, cudaMemcpyHostToDevice));

    saxpy<<<(n+threads-1)/threads, threads>>>(1.5f, x, y, n);
    CHECK(cudaGetLastError());
    CHECK(cudaMemcpy(h.data(), y, bytes, cudaMemcpyDeviceToHost));
    CHECK(cudaFree(x));
    CHECK(cudaFree(y));
    for (float v : h) if (v != 5.0f) return 2;
    printf("PASS  ·  %d / %d values checked  ·  y[0] = %.1f\n", n, n, h[0]);
}
