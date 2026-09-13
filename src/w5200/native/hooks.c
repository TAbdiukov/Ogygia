/* W5200 emulator host-side Unicorn observers, ABI version 1.
 * Build without the C runtime or Python headers. No firmware data/code is used.
 * The alignment callback preserves Unicorn's original guarded Python callback;
 * it only avoids the Python boundary for reads that need no ARM7 correction.
 * Block history is an observer: it never reads or changes guest state.
 */
typedef unsigned __int64 u64;
typedef __int64 i64;
typedef unsigned int u32;
typedef void (*memory_callback)(void *, int, u64, int, i64, void *);

typedef struct block_entry { u64 address; u32 size; } block_entry;
typedef struct block_ring {
    u64 total;
    u32 next;
    u32 count;
    block_entry entries[32];
} block_ring;

__declspec(dllexport) u32 w5200_hooks_abi(void) { return 1; }
__declspec(dllexport) u32 w5200_block_ring_size(void) {
    return (u32)sizeof(block_ring);
}

__declspec(dllexport) void w5200_alignment_filter(
    void *uc, int access, u64 address, int size, i64 value, void *context)
{
    if (size > 1 && address % (unsigned int)size != 0)
        ((memory_callback)context)(uc, access, address, size, value, (void *)0);
}

__declspec(dllexport) void w5200_block_history(
    void *uc, u64 address, u32 size, void *context)
{
    block_ring *ring = (block_ring *)context;
    ring->entries[ring->next].address = address;
    ring->entries[ring->next].size = size;
    ring->next = (ring->next + 1) & 31;
    if (ring->count < 32) ++ring->count;
    ++ring->total;
}
