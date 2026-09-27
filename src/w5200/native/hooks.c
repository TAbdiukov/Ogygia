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
typedef void (*code_callback)(void *, u64, u32, void *);
typedef struct pending_code_state {
    void *callback;
    volatile u32 active;
} pending_code_state;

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

/* Optional ABI1 extension. Publication and execution share one host thread.
 * The callback retains all restoration, validation and exception semantics;
 * only an inactive flag avoids crossing into Python on every instruction. */
__declspec(dllexport) u32 phoneemu_pending_code_size(void) {
    return (u32)sizeof(pending_code_state);
}

__declspec(dllexport) void phoneemu_pending_code_filter(
    void *uc, u64 address, u32 size, void *context)
{
    pending_code_state *state = (pending_code_state *)context;
    if (state->active)
        ((code_callback)state->callback)(uc, address, size, (void *)0);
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
