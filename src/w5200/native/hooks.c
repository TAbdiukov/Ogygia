/* W5200 emulator host-side Unicorn observers, ABI version 1.
 * Build without the C runtime or Python headers. No firmware data/code is used.
 * The alignment callback preserves Unicorn's original guarded Python callback;
 * it only avoids the Python boundary for reads that need no ARM7 correction.
 * Block history is an observer: it never reads or changes guest state.
 */
typedef unsigned __int64 u64;
typedef __int64 i64;
typedef unsigned int u32;
typedef unsigned char u8;
typedef void (*memory_callback)(void *, int, u64, int, i64, void *);
typedef void (*code_callback)(void *, u64, u32, void *);
typedef u64 (*mmio_read_callback)(void *, u64, u32, void *);
typedef void (*mmio_write_callback)(void *, u64, u32, u64, void *);
typedef int (*register_read)(void *, int, void *);
typedef struct pending_code_state {
    void *callback;
    volatile u32 active;
} pending_code_state;

/* Opt-in observer ordering: independently armed consumers run in registration
 * order at one instruction boundary, before later code observers. */
typedef struct pending_code_group {
    volatile u32 active;
    u32 count;
    volatile u32 stopped;
    u32 reserved;
    void *callbacks[32];
} pending_code_group;

/* Exact-address observers opt in to one sorted lookup. Stable linked nodes
 * retain registration order while callbacks add or remove live consumers. */
typedef struct sparse_code_node {
    void *callback;
    struct sparse_code_node *volatile next;
    volatile u32 active;
    u32 reserved;
} sparse_code_node;
typedef struct sparse_code_address { u64 address; sparse_code_node *head; } sparse_code_address;
typedef struct sparse_code_state {
    sparse_code_address *addresses;
    u32 count;
    volatile u32 stopped;
    u32 meter_enabled;
    u32 last_size;
    u64 entries;
    u64 last_address;
    u64 last_seen_address;
    u32 last_seen_size;
    u32 last_seen_admitted;
} sparse_code_state;

typedef struct cached_mmio_state {
    void *read_callback;
    void *write_callback;
    void *reg_read;
    u64 offset;
    u64 value;
    u64 skipped;
    u64 remaining;
    u32 width;
    u32 pc;
    u32 cpsr;
    u32 pc_register;
    u32 cpsr_register;
    volatile u32 active;
    u32 expected_address;
    u32 address_register;
    i64 address_addend;
} cached_mmio_state;

typedef struct filtered_memory_read_state {
    void *callback;
    u64 begin;
    u64 end;
    u32 width_mask;
    volatile u8 active;
} filtered_memory_read_state;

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

__declspec(dllexport) u32 phoneemu_pending_group_size(void) {
    return (u32)sizeof(pending_code_group);
}

__declspec(dllexport) void phoneemu_pending_group_filter(
    void *uc, u64 address, u32 size, void *context)
{
    pending_code_group *group = (pending_code_group *)context;
    u32 index;
    if (!group->active) return;
    group->stopped = 0;
    for (index = 0; index < group->count; ++index) {
        /* Read the live mask: an earlier consumer may arm or disarm a later
         * consumer for this very boundary. Closed slots are never reused. */
        if (group->active & ((u32)1 << index)) {
            ((code_callback)group->callbacks[index])(uc, address, size, (void *)0);
            if (group->stopped) return;
        }
    }
}

__declspec(dllexport) u32 phoneemu_sparse_code_size(void) {
    return (u32)sizeof(sparse_code_state);
}

__declspec(dllexport) void phoneemu_sparse_code_filter(
    void *uc, u64 address, u32 size, void *context)
{
    sparse_code_state *state = (sparse_code_state *)context;
    u32 low = 0, high = state->count, middle;
    sparse_code_node *node;
    state->stopped = 0;
    if (state->meter_enabled) {
        state->last_seen_address = address;
        state->last_seen_size = size;
        state->last_seen_admitted = 0;
    }
    while (low < high) {
        middle = low + (high - low) / 2;
        if (state->addresses[middle].address < address) low = middle + 1;
        else high = middle;
    }
    if (low < state->count && state->addresses[low].address == address) {
        node = state->addresses[low].head;
        while (node) {
            if (node->active) {
                ((code_callback)node->callback)(uc, address, size, (void *)0);
                if (state->stopped) return;
            }
            node = node->next;
        }
    }
    /* These are admissions before the instruction, not committed work. Later
     * memory callbacks or CPU corrections may still cancel the instruction. */
    if (state->meter_enabled) {
        state->entries++;
        state->last_address = address;
        state->last_size = size;
        state->last_seen_admitted = 1;
    }
}

/* Optional ABI1 extension. The machine authorizes a stable register value,
 * exact original load context and finite callback budget. Loads still execute;
 * this filter suppresses only their unchanged host read callback. */
__declspec(dllexport) u32 phoneemu_cached_mmio_size(void) {
    return (u32)sizeof(cached_mmio_state);
}

__declspec(dllexport) u64 phoneemu_cached_mmio_read(
    void *uc, u64 offset, u32 width, void *context)
{
    cached_mmio_state *state = (cached_mmio_state *)context;
    u32 pc = 0, cpsr = 0, operand = 0;
    if (state->active && width == state->width && offset == state->offset
            && width != 0 && offset % width == 0 && state->remaining != 0
            && ((register_read)state->reg_read)(uc, (int)state->pc_register, &pc) == 0
            && ((register_read)state->reg_read)(uc, (int)state->cpsr_register, &cpsr) == 0
            && pc == state->pc && cpsr == state->cpsr
            && ((register_read)state->reg_read)(uc, (int)state->address_register, &operand) == 0
            && (u32)((u64)operand + (u64)state->address_addend) == state->expected_address) {
        --state->remaining;
        ++state->skipped;
        return state->value;
    }
    state->active = 0;
    return ((mmio_read_callback)state->read_callback)(uc, offset, width, (void *)0);
}

__declspec(dllexport) void phoneemu_cached_mmio_write(
    void *uc, u64 offset, u32 width, u64 value, void *context)
{
    cached_mmio_state *state = (cached_mmio_state *)context;
    state->active = 0;
    ((mmio_write_callback)state->write_callback)(uc, offset, width, value, (void *)0);
}

/* Optional ABI1 extension. The board arms this observer only when mapped
 * backing bytes are already the complete device read result. Every original
 * load still executes, including independent alignment compatibility hooks.
 * Width and whole-span checks preserve the original validation callback for
 * page padding, boundary crossings and unestablished transaction widths. */
__declspec(dllexport) u32 phoneemu_filtered_memory_read_size(void) {
    return (u32)sizeof(filtered_memory_read_state);
}

__declspec(dllexport) void phoneemu_filtered_memory_read(
    void *uc, int access, u64 address, int width, i64 value, void *context)
{
    filtered_memory_read_state *state = (filtered_memory_read_state *)context;
    if (state->active && width > 0 && width < 32
            && (state->width_mask & ((u32)1 << width)) != 0
            && address >= state->begin && address <= state->end
            && (u64)(width - 1) <= state->end - address)
        return;
    ((memory_callback)state->callback)(uc, access, address, width, value, (void *)0);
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
