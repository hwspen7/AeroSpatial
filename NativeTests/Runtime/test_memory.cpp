#include "../Kernel/include/aerospatial_memory.h"
#include "test_common.h"
#include <cstdint>
#include <thread>
#include <vector>
int main() {
    auto *pool = as_memory_pool_create(16, 8);
    REQUIRE(pool);
    const uint8_t source[]={1,2,3,4,5,6,7,8};
    auto *a=as_memory_pool_copy(pool,source,8);
    auto *b=as_memory_lease_retain(a);
    REQUIRE(a && b);
    size_t size=0;
    REQUIRE(as_memory_lease_data(b,&size)[0]==1 && size==8);
    REQUIRE(as_memory_pool_copy(pool,source,9)==nullptr);
    auto *c=as_memory_pool_copy(pool,source,8);
    REQUIRE(c && as_memory_pool_copy(pool,source,8)==nullptr);
    ASMemoryStats stats{};
    REQUIRE(as_memory_pool_stats(pool,&stats)==1 && stats.live_bytes==16);
    as_memory_lease_release(a);
    REQUIRE(as_memory_pool_stats(pool,&stats)==1 && stats.live_bytes==16);
    as_memory_lease_release(b);
    REQUIRE(as_memory_pool_stats(pool,&stats)==1 && stats.live_bytes==8);
    as_memory_pool_destroy(pool);
    REQUIRE(as_memory_lease_data(c,&size)[7]==8);
    as_memory_lease_release(c);
    return 0;
}
