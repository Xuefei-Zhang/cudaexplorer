// CUPTI is loaded by the CUDA driver only on a traced invocation.
#include <cupti.h>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cinttypes>

static std::atomic<unsigned> records{0};
static void CUPTIAPI request(uint8_t **p, size_t *bytes, size_t *count) {
    *bytes = 1 << 20;
    *p = (uint8_t*)std::malloc(*bytes);
    *count = 0;
}
static void CUPTIAPI complete(CUcontext ctx, uint32_t stream, uint8_t *p, size_t, size_t valid) {
    CUpti_Activity *rec = nullptr;
    while (cuptiActivityGetNextRecord(p, valid, &rec) == CUPTI_SUCCESS) {
        auto i = records++;
        if (i >= 4096) {
            if (i == 4096) std::fprintf(stderr, "CUPTI: trace limited to 4096 records\n");
            continue;
        }
        switch (rec->kind) {
        case CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL: {
            auto k = (CUpti_ActivityKernel11*)rec;
            std::fprintf(stderr, "@cx\tkernel\t%" PRIu64 "\t%" PRIu64 "\t%u\t0\t%u\t%u\t%ux%ux%u\t%ux%ux%u\t%.200s\n",
                k->start, k->end, k->streamId, k->registersPerThread,
                k->staticSharedMemory + k->dynamicSharedMemory,
                k->gridX,k->gridY,k->gridZ,k->blockX,k->blockY,k->blockZ,k->name);
            break;
        }
        case CUPTI_ACTIVITY_KIND_MEMCPY: {
            auto m = (CUpti_ActivityMemcpy6*)rec;
            auto label = m->copyKind == CUPTI_ACTIVITY_MEMCPY_KIND_HTOD ? "H → D" :
                         m->copyKind == CUPTI_ACTIVITY_MEMCPY_KIND_DTOH ? "D → H" :
                         m->copyKind == CUPTI_ACTIVITY_MEMCPY_KIND_DTOD ? "D → D" : "Copy";
            std::fprintf(stderr, "@cx\tcopy\t%" PRIu64 "\t%" PRIu64 "\t%u\t%" PRIu64 "\t%s\n",
                         m->start,m->end,m->streamId,m->bytes,label);
            break;
        }
        case CUPTI_ACTIVITY_KIND_MEMSET: {
            auto m = (CUpti_ActivityMemset4*)rec;
            std::fprintf(stderr, "@cx\tset\t%" PRIu64 "\t%" PRIu64 "\t%u\t%" PRIu64 "\tMemset\n",
                         m->start,m->end,m->streamId,m->bytes);
            break;
        }
        case CUPTI_ACTIVITY_KIND_MEMORY2: {
            auto m = (CUpti_ActivityMemory4*)rec;
            if (m->memoryKind != CUPTI_ACTIVITY_MEMORY_KIND_DEVICE) break;
            const char *type = m->memoryOperationType == CUPTI_ACTIVITY_MEMORY_OPERATION_TYPE_ALLOCATION ? "alloc" : "free";
            std::fprintf(stderr, "@cx\t%s\t%" PRIu64 "\t%" PRIu64 "\t%u\t%" PRIu64 "\t%s\n",
                         type,m->timestamp,m->timestamp,m->streamId,m->bytes,type);
            break;
        }
        default: break;
        }
    }
    size_t dropped=0;
    if (cuptiActivityGetNumDroppedRecords(ctx,stream,&dropped)==CUPTI_SUCCESS && dropped)
        std::fprintf(stderr,"CUPTI: dropped %zu records\n",dropped);
    std::free(p);
}
static void check(CUptiResult rc) {
    if (rc != CUPTI_SUCCESS) {
        const char *msg = nullptr;
        cuptiGetResultString(rc,&msg);
        std::fprintf(stderr, "CUPTI: %s\n", msg ? msg : "unknown error");
    }
}
extern "C" int InitializeInjection() {
    static std::atomic<bool> loaded{false};
    if (loaded.exchange(true)) return 1;
    check(cuptiActivityRegisterCallbacks(request, complete));
    check(cuptiActivityEnable(CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL));
    check(cuptiActivityEnable(CUPTI_ACTIVITY_KIND_MEMCPY));
    check(cuptiActivityEnable(CUPTI_ACTIVITY_KIND_MEMSET));
    check(cuptiActivityEnable(CUPTI_ACTIVITY_KIND_MEMORY2));
    std::atexit([](){check(cuptiActivityFlushAll(0));});
    return 1;
}
