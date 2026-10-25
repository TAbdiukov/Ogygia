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
/* MSVC/Clang emit this marker for SSE floating arithmetic. There are no CRT
 * calls or startup initialization requirements in the optional audio loops. */
int _fltused = 0;
typedef void (*memory_callback)(void *, int, u64, int, i64, void *);
typedef void (*code_callback)(void *, u64, u32, void *);
typedef u64 (*mmio_read_callback)(void *, u64, u32, void *);
typedef void (*mmio_write_callback)(void *, u64, u32, u64, void *);
typedef int (*register_read)(void *, int, void *);
typedef int (*memory_read)(void *, u64, void *, u64);
typedef struct memory_byte_proof {
    const u8 *actual, *expected;
    u64 size;
} memory_byte_proof;

__declspec(dllexport) u32 phoneemu_memory_byte_proof_size(void) {
    return (u32)sizeof(memory_byte_proof);
}

/* The address-space owner supplies only complete, live shared allocations.
 * Read all current bytes on every invocation; never cache a comparison result
 * or execute supplied data. Return the first unequal span, one based. */
__declspec(dllexport) u32 phoneemu_memory_first_mismatch(
    const memory_byte_proof *proofs, u32 count)
{
    u32 span;
    u64 byte;
    if (!proofs || !count || count > 1024) return count+1;
    for (span = 0; span < count; ++span) {
        if (!proofs[span].actual || !proofs[span].expected || !proofs[span].size)
            return count+1;
        for (byte = 0; byte < proofs[span].size; ++byte)
            if (proofs[span].actual[byte] != proofs[span].expected[byte]) return span+1;
    }
    return 0;
}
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
typedef struct pending_sparse_state {
    pending_code_group group;
    void *tail_callback, *tail_context;
} pending_sparse_state;
typedef struct native_code_entry { void *callback, *context; u32 prior_python, reserved; } native_code_entry;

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

/* Optional lookup extension. Keep the complete sorted-table prefix/layout so
 * existing helpers and consumers of the admission meter remain compatible. */
typedef struct sparse_code_hash_state {
    sparse_code_state sparse;
    sparse_code_address *buckets;
} sparse_code_hash_state;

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

/* Device policy lives in the caller. These optional scalar operations are
 * authorized only for a proved aligned LDRH and a bounded diagnostic batch. */
typedef struct counter_rule {
    u64 offset;
    i64 addend;
    u32 pc, cpsr, opcode, code_size, address_register, operation, poll_index, reserved;
} counter_rule;
typedef struct counter_poll { u64 offset; u32 pc, value, repeat, valid; } counter_poll;
typedef struct counter_record { u64 offset; u32 pc, cpsr, value, repeat; } counter_record;
typedef struct counter_mmio_state {
    cached_mmio_state *cached;
    void *mem_read;
    volatile u32 value;
    u32 maximum;
    volatile u32 release_clear_mask;
    volatile u32 active;
    u32 base, rule_count, poll_count, record_count;
    counter_rule rules[128];
    counter_poll polls[128];
    counter_record records[64];
} counter_mmio_state;
typedef struct mmio_transaction_state {
    volatile u32 mode;
    u32 reserved;
    u64 device, next, end;
} mmio_transaction_state;
typedef struct fragment_transport_state {
    cached_mmio_state *cached;
    counter_mmio_state *counter;
    mmio_transaction_state *transaction;
    void *fallback;
    u64 device, base, consumed;
} fragment_transport_state;
typedef struct transport_cached_state {
    cached_mmio_state cached;
    fragment_transport_state *fragment;
} transport_cached_state;

typedef struct passive_write_rule {
    i64 addend;
    u32 pc, cpsr, opcode, code_size, address_register, source_register;
} passive_write_rule;
typedef struct passive_write_record {
    u64 address, time;
    u32 pc, cpsr, value, width;
} passive_write_record;
typedef struct passive_write_state {
    fragment_transport_state *fragment;
    counter_mmio_state *peer;
    void *fallback, *mem_read;
    const volatile u32 *guard;
    u64 address, remaining, time, accepted;
    u32 guard_value;
    volatile u32 active;
    u32 rule_count, record_count, peer_suspended, peer_was_active;
    passive_write_rule rules[16];
    passive_write_record records[256];
} passive_write_state;

/* Optional wrapper: caller-proved no-effect stores share the existing ordered
 * transaction ring. A zero repeat marks a write; counter reads always have a
 * positive repeat. The original counter mapper/layout remains unchanged. */
typedef struct repeated_write_rule {
    u64 offset;
    i64 addend;
    u64 value;
    u32 pc, cpsr, opcode, code_size, address_register, source_register, enabled, reserved;
} repeated_write_rule;
typedef struct repeated_counter_state {
    counter_mmio_state *counter;
    void *write_observer;
    volatile u32 active;
    u32 rule_count;
    u64 staged_offset, staged_value;
    u32 staged_pc, staged_cpsr;
    volatile u32 staged, fragment_error;
    repeated_write_rule rules[16];
} repeated_counter_state;

/* Optional stable-value layer. The board proves values for a CPU interval;
 * every load still executes and rechecks its live original instruction and
 * effective-address register. Exact contexts survive intervals, values do not.
 * flags bit0 authorizes this interval; bit1 is an explicit board proof that
 * all MMIO writes leave this read-only value unchanged within the interval. */
typedef struct scalar_read_rule {
    u64 offset;
    i64 addend;
    u32 pc, cpsr, opcode, code_size, address_register, value, poll_index, flags;
} scalar_read_rule;
typedef struct scalar_repeated_state {
    repeated_counter_state *repeated;
    volatile u32 active;
    u32 rule_count;
    scalar_read_rule rules[128];
} scalar_repeated_state;
/* Optional tail extension; all existing scalar/committed/latch prefixes keep
 * their ABI. Live reads sample a board-owned scalar only after the ordinary
 * instruction, context, address and diagnostic proofs have succeeded. */
typedef struct live_scalar_repeated_state {
    scalar_repeated_state scalar;
    volatile u32 *sources[128];
    u32 shifts[128];
} live_scalar_repeated_state;
typedef struct scalar_value { u64 offset; u32 value, reserved; } scalar_value;
typedef struct committed_poll_state {
    scalar_repeated_state *scalar;
    pending_code_group *group;
    sparse_code_state *sparse;
    void *stop, *fallback;
    u32 slot_mask;
    volatile u32 active, pending, accepted, committed, fallback_used, error;
    u32 pc, successor, address, address_register;
    i64 addend;
    u32 result_register, cpsr_mask, cpsr_value, read_cpsr, code_size, poll_index, write_pending;
    u8 code[16];
    u64 epoch, read_epoch, write_next, write_end;
} committed_poll_state;
typedef int (*emulator_stop)(void *);
typedef struct request_latch_values {
    volatile u32 requested, word, due_valid;
    u32 reserved;
    u64 due;
} request_latch_values;
typedef struct request_latch_state {
    committed_poll_state *poll;
    request_latch_values *values;
    u64 request_offset, status_offset, ticks, delay;
    volatile u32 active;
    u32 allow_wait, rule_count, staged, fragment_error, reserved;
    u64 staged_offset, staged_value;
    repeated_write_rule rules[16];
} request_latch_state;

/* Additive transport for caller-proved halfword mask operations. Sources and
 * the projection into a read scalar / counter release condition belong to the
 * board; this layer knows no device addresses, routes, clocks or CPU flags. */
typedef struct bit_mask_rule {
    repeated_write_rule store;
    volatile u32 *shadow;
    u32 operation, shift, allowed_mask, reserved;
} bit_mask_rule;
typedef struct bit_mask_record {
    u32 old_mask, new_mask, pending, routes, status, release_clear_mask;
} bit_mask_record;
typedef struct bit_mask_state {
    request_latch_state *latch;
    volatile u32 *mask, *pending, *routes, *status;
    u32 input_mask, primary_clear_bit, routed_clear_bit, live_reads;
    volatile u32 active;
    u32 rule_count, staged, fragment_error, staged_pc, staged_cpsr;
    u64 staged_offset, staged_value;
    bit_mask_rule rules[16];
    bit_mask_record records[64];
} bit_mask_state;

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
    u32 index, python_seen = 0;
    if (!group->active) return;
    group->stopped = 0;
    for (index = 0; index < group->count; ++index) {
        /* Read the live mask: an earlier consumer may arm or disarm a later
         * consumer for this very boundary. Closed slots are never reused. */
        if (group->active & ((u32)1 << index)) {
            if (group->reserved & ((u32)1 << index)) {
                native_code_entry *entry = (native_code_entry *)group->callbacks[index];
                entry->prior_python = python_seen;
                ((code_callback)entry->callback)(uc, address, size, entry);
            } else {
                ((code_callback)group->callbacks[index])(uc, address, size, (void *)0);
                python_seen = 1;
            }
            if (group->stopped) return;
        }
    }
}

/* Explicit consecutive installation only: the original pending dispatcher
 * still runs before the exact-PC dispatcher. A live tail supports independent
 * owner closure without removing the remaining owner's Unicorn hook. */
__declspec(dllexport) u32 phoneemu_pending_sparse_size(void) {
    return (u32)sizeof(pending_sparse_state);
}
__declspec(dllexport) void phoneemu_pending_sparse_filter(
    void *uc, u64 address, u32 size, void *context)
{
    pending_sparse_state *state = (pending_sparse_state *)context;
    if (state->group.active) {
        phoneemu_pending_group_filter(uc, address, size, &state->group);
        if (state->group.stopped) return;
    }
    if (state->tail_callback)
        ((code_callback)state->tail_callback)(uc, address, size, state->tail_context);
}

__declspec(dllexport) u32 phoneemu_sparse_code_size(void) {
    return (u32)sizeof(sparse_code_state);
}

static void sparse_code_begin(sparse_code_state *state, u64 address, u32 size)
{
    state->stopped = 0;
    if (state->meter_enabled) {
        state->last_seen_address = address;
        state->last_seen_size = size;
        state->last_seen_admitted = 0;
    }
}

static void sparse_code_dispatch(
    void *uc, u64 address, u32 size, sparse_code_state *state, sparse_code_node *node)
{
    while (node) {
        if (node->active) {
            ((code_callback)node->callback)(uc, address, size, (void *)0);
            if (state->stopped) return;
        }
        node = node->next;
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

__declspec(dllexport) void phoneemu_sparse_code_filter(
    void *uc, u64 address, u32 size, void *context)
{
    sparse_code_state *state = (sparse_code_state *)context;
    u32 low = 0, high = state->count, middle;
    sparse_code_node *node = (sparse_code_node *)0;
    sparse_code_begin(state, address, size);
    while (low < high) {
        middle = low + (high - low) / 2;
        if (state->addresses[middle].address < address) low = middle + 1;
        else high = middle;
    }
    if (low < state->count && state->addresses[low].address == address)
        node = state->addresses[low].head;
    sparse_code_dispatch(uc, address, size, state, node);
}

__declspec(dllexport) u32 phoneemu_sparse_code_hash_size(void) {
    return (u32)sizeof(sparse_code_hash_state);
}

__declspec(dllexport) void phoneemu_sparse_code_hash_filter(
    void *uc, u64 address, u32 size, void *context)
{
    sparse_code_hash_state *hash = (sparse_code_hash_state *)context;
    sparse_code_state *state = &hash->sparse;
    sparse_code_node *node = (sparse_code_node *)0;
    u32 index = (u32)(((address >> 1) * (u64)11400714819323198485ULL) >> 53);
    u32 probes;
    sparse_code_begin(state, address, size);
    /* At most 1024 distinct addresses occupy 2048 buckets. A non-null head
     * marks occupancy, so every u64 address, including zero, is representable.
     * Nodes are never reclaimed while the dispatcher is installed. */
    for (probes = 0; probes < 2048; ++probes) {
        sparse_code_address *bucket = &hash->buckets[index];
        if (!bucket->head) break;
        if (bucket->address == address) {
            node = bucket->head;
            break;
        }
        index = (index + 1) & 2047;
    }
    sparse_code_dispatch(uc, address, size, state, node);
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
    /* Existing guarded Python callbacks ignore userdata and still pass None
     * to their public callback. The optional transport owns this prefix. */
    ((mmio_write_callback)state->write_callback)(uc, offset, width, value, state);
}

__declspec(dllexport) u32 phoneemu_counter_mmio_size(void) {
    return (u32)sizeof(counter_mmio_state);
}

/* Optional ABI1 extension: identical invalidation without crossing the Python
 * boundary once per learned poll key. Preserve values/repeats and all counter,
 * rule and buffered-history state. Never walk past the fixed array capacity. */
__declspec(dllexport) void phoneemu_counter_mmio_clear_polls(void *context) {
    counter_mmio_state *state = (counter_mmio_state *)context;
    u32 index, count = state->poll_count < 128 ? state->poll_count : 128;
    for (index = 0; index < count; ++index) state->polls[index].valid = 0;
}

__declspec(dllexport) u32 phoneemu_fragment_cached_size(void) {
    return (u32)sizeof(transport_cached_state);
}
__declspec(dllexport) u32 phoneemu_fragment_transport_size(void) {
    return (u32)sizeof(fragment_transport_state);
}
__declspec(dllexport) u32 phoneemu_fragment_transaction_size(void) {
    return (u32)sizeof(mmio_transaction_state);
}
__declspec(dllexport) void phoneemu_fragment_transport_write(
    void *uc, u64 offset, u32 width, u64 value, void *context)
{
    fragment_transport_state *state = ((transport_cached_state *)context)->fragment;
    mmio_transaction_state *transaction = state->transaction;
    counter_mmio_state *counter = state->counter;
    u64 address = state->base+offset;
    if (transaction->mode == 1 && transaction->device == state->device
            && address == transaction->next && width && address <= ~(u64)0-width
            && address+width <= transaction->end && !state->cached->skipped
            && (!counter || !counter->record_count)) {
        if (counter) phoneemu_counter_mmio_clear_polls(counter);
        transaction->next = address+width;
        if (transaction->next == transaction->end) transaction->mode = 0;
        ++state->consumed;
        return;
    }
    ((mmio_write_callback)state->fallback)(uc, offset, width, value, (void *)0);
}

/* Optional bounded transport for a board-proved passive byte sink. The board
 * owns device validation and replay; this observer only retains the exact
 * architectural store before its matching mapped fragment and observers.
 * A peer journal is suspended before a later native transaction can reorder
 * histories. No device clock, command, framebuffer or phone address is known. */
__declspec(dllexport) u32 phoneemu_passive_write_size(void) {
    return (u32)sizeof(passive_write_state);
}
__declspec(dllexport) void phoneemu_passive_write_filter(
    void *uc, int access, u64 address, int width, i64 value, void *context)
{
    passive_write_state *state = (passive_write_state *)context;
    fragment_transport_state *fragment = state->fragment;
    counter_mmio_state *peer = state->peer;
    cached_mmio_state *cached = fragment->cached;
    mmio_transaction_state *transaction = fragment->transaction;
    passive_write_rule *rule;
    passive_write_record *record;
    u32 pc = 0, cpsr = 0, opcode = 0, operand = 0, source = 0, index;
    u32 count = state->rule_count < 16 ? state->rule_count : 16;
    if (state->active && width == 1 && value >= 0 && value <= 255
            && address == state->address && state->remaining && state->record_count < 256
            && !transaction->mode && !cached->active && !cached->skipped
            && peer && !peer->cached->active && !peer->cached->skipped && !peer->record_count
            && (!state->peer_suspended || !peer->active)
            && state->guard && *state->guard == state->guard_value
            && ((register_read)cached->reg_read)(uc, (int)cached->pc_register, &pc) == 0
            && ((register_read)cached->reg_read)(uc, (int)cached->cpsr_register, &cpsr) == 0) {
        for (index = 0; index < count; ++index) {
            rule = &state->rules[index];
            if (rule->pc != pc || rule->cpsr != cpsr) continue;
            if (((memory_read)state->mem_read)(uc, pc, &opcode, rule->code_size) != 0
                    || opcode != rule->opcode
                    || ((register_read)cached->reg_read)(uc, (int)rule->address_register, &operand) != 0
                    || (u32)((u64)operand+(u64)rule->addend) != address
                    || ((register_read)cached->reg_read)(uc, (int)rule->source_register, &source) != 0
                    || (source & 255u) != (u32)value) break;
            if (!state->peer_suspended) {
                state->peer_was_active = peer->active;
                state->peer_suspended = 1;
            }
            peer->active = 0;
            peer->cached->active = 0;
            record = &state->records[state->record_count++];
            record->address = address;
            record->time = state->time;
            record->pc = pc;
            record->cpsr = cpsr;
            record->value = (u32)value;
            record->width = 1;
            --state->remaining;
            ++state->accepted;
            transaction->device = fragment->device;
            transaction->next = address;
            transaction->end = address+1;
            transaction->mode = 1;
            return;
        }
    }
    state->active = 0;
    ((memory_callback)state->fallback)(uc, access, address, width, value, (void *)0);
}

__declspec(dllexport) u64 phoneemu_counter_mmio_read(
    void *uc, u64 offset, u32 width, void *context)
{
    counter_mmio_state *state = (counter_mmio_state *)context;
    cached_mmio_state *cached = state->cached;
    counter_rule *rule;
    counter_poll *poll;
    counter_record *record;
    u32 pc = 0, cpsr = 0, operand = 0, opcode = 0, index, value, repeat;
    if (state->active && width == 2 && !(offset & 1)
            && state->record_count < 64 && cached->skipped == 0
            && ((register_read)cached->reg_read)(uc, (int)cached->pc_register, &pc) == 0
            && ((register_read)cached->reg_read)(uc, (int)cached->cpsr_register, &cpsr) == 0) {
        for (index = 0; index < state->rule_count; ++index) {
            rule = &state->rules[index];
            if (rule->pc != pc || rule->cpsr != cpsr || rule->offset != offset) continue;
            /* Validate live code and the original effective address before any
             * side effect. Misaligned fragments, changed code, or canceled
             * loads retain the complete Python transaction/replay route. */
            if (((memory_read)state->mem_read)(uc, pc, &opcode, rule->code_size) != 0
                    || opcode != rule->opcode
                    || ((register_read)cached->reg_read)(uc, (int)rule->address_register, &operand) != 0
                    || (u32)((u64)operand + (u64)rule->addend) != state->base + offset)
                break;
            value = state->value;
            if (rule->operation == 1) {
                if (value >= state->maximum) break;
                ++value;
            } else if (rule->operation == 2) {
                /* A board-supplied clear-bit mask represents currently pending
                 * interrupt eligibility; an outer release must replay natively
                 * through its original callback before arbitration. */
                if (value == 1 && (state->release_clear_mask & ~cpsr)) break;
                if (value) --value;
            } else if (rule->operation != 3) break;
            poll = &state->polls[rule->poll_index];
            repeat = poll->valid && poll->value == value ? poll->repeat + 1 : 1;
            /* Keep warning/blocker instruction boundaries on the established
             * diagnostic path, even when detailed MMIO trace is disabled. */
            if (repeat == 4096 || repeat >= 65536) break;
            cached->active = 0;
            state->value = value;
            poll->value = value;
            poll->repeat = repeat;
            poll->valid = 1;
            record = &state->records[state->record_count++];
            record->offset = offset;
            record->pc = pc;
            record->cpsr = cpsr;
            record->value = value;
            record->repeat = repeat;
            return value;
        }
    }
    /* A pending counter row cannot be overtaken by an old unchanged-value
     * cache hit. Its guarded callback drains both histories in order. */
    if (state->record_count) cached->active = 0;
    return phoneemu_cached_mmio_read(uc, offset, width, cached);
}

__declspec(dllexport) void phoneemu_counter_mmio_write(
    void *uc, u64 offset, u32 width, u64 value, void *context)
{
    counter_mmio_state *state = (counter_mmio_state *)context;
    phoneemu_cached_mmio_write(uc, offset, width, value, state->cached);
}

__declspec(dllexport) u32 phoneemu_repeated_counter_size(void) {
    return (u32)sizeof(repeated_counter_state);
}
__declspec(dllexport) u32 phoneemu_repeated_store_publication(void) { return 1; }

__declspec(dllexport) u64 phoneemu_repeated_counter_read(
    void *uc, u64 offset, u32 width, void *context)
{
    repeated_counter_state *state = (repeated_counter_state *)context;
    return phoneemu_counter_mmio_read(uc, offset, width, state->counter);
}

/* The architectural memory-write observer precedes backend MMIO fragments.
 * An accepted aligned store skips the redundant bus callback and stages its
 * one expected fragment. Like the ordinary architectural callback, the write
 * journal and diagnostic poll reset precede all later memory observers.
 * Ordinary writes retain the full architectural-width callback and its guards. */
__declspec(dllexport) void phoneemu_repeated_store_filter(
    void *uc, int access, u64 address, int width, i64 value, void *context)
{
    repeated_counter_state *state = (repeated_counter_state *)context;
    counter_mmio_state *counter = state->counter;
    cached_mmio_state *cached = counter->cached;
    repeated_write_rule *rule;
    counter_record *record;
    u64 offset = address - counter->base;
    u32 pc = 0, cpsr = 0, operand = 0, source = 0, opcode = 0, index, candidate = 0;
    u32 count = state->rule_count < 16 ? state->rule_count : 16;
    if (state->staged) {
        state->fragment_error = 1;
        ((memory_callback)state->write_observer)(uc, access, address, width, value, (void *)0);
        return;
    }
    if (state->active && counter->active && width == 2 && !(offset & 1)
            && counter->record_count < 64 && cached->skipped == 0) {
        /* Obvious noncandidate transactions keep the ordinary route without
         * reading CPU state; matching stores still undergo every live guard. */
        for (index = 0; index < count; ++index) {
            rule = &state->rules[index];
            if (rule->enabled && rule->offset == offset && rule->value == (u64)value) {
                candidate = 1;
                break;
            }
        }
    }
    if (candidate && ((register_read)cached->reg_read)(uc, (int)cached->pc_register, &pc) == 0
            && ((register_read)cached->reg_read)(uc, (int)cached->cpsr_register, &cpsr) == 0) {
        for (index = 0; index < count; ++index) {
            rule = &state->rules[index];
            if (!rule->enabled || rule->pc != pc || rule->cpsr != cpsr
                    || rule->offset != offset || rule->value != (u64)value) continue;
            if (((memory_read)counter->mem_read)(uc, pc, &opcode, rule->code_size) != 0
                    || opcode != rule->opcode
                    || ((register_read)cached->reg_read)(uc, (int)rule->address_register, &operand) != 0
                    || (u32)((u64)operand + (u64)rule->addend) != counter->base + offset
                    || ((register_read)cached->reg_read)(uc, (int)rule->source_register, &source) != 0
                    || source != (u64)value) break;
            state->staged_offset = offset;
            state->staged_value = (u64)value;
            state->staged_pc = pc;
            state->staged_cpsr = cpsr;
            state->staged = 1;
            cached->active = 0;
            phoneemu_counter_mmio_clear_polls(counter);
            record = &counter->records[counter->record_count++];
            record->offset = offset;
            record->pc = pc;
            record->cpsr = cpsr;
            record->value = (u32)value;
            record->repeat = 0;
            return;
        }
    }
    /* Any overlapping unfiltered write invalidates its previous-value proof
     * before the ordinary callback. Unrelated registers keep their proofs. */
    for (index = 0; index < count; ++index) {
        rule = &state->rules[index];
        if (width > 0 && offset < rule->offset + 2 && rule->offset < offset + (u64)width)
            rule->enabled = 0;
    }
    ((memory_callback)state->write_observer)(uc, access, address, width, value, (void *)0);
}

__declspec(dllexport) void phoneemu_repeated_counter_write(
    void *uc, u64 offset, u32 width, u64 value, void *context)
{
    repeated_counter_state *state = (repeated_counter_state *)context;
    counter_mmio_state *counter = state->counter;
    cached_mmio_state *cached = counter->cached;
    u32 pc = 0, cpsr = 0;
    if (state->staged) {
        state->staged = 0;
        if (!state->fragment_error && offset == state->staged_offset
                && width == 2 && value == state->staged_value
                && ((register_read)cached->reg_read)(uc, (int)cached->pc_register, &pc) == 0
                && ((register_read)cached->reg_read)(uc, (int)cached->cpsr_register, &cpsr) == 0
                && pc == state->staged_pc && cpsr == state->staged_cpsr) {
            return;
        }
        state->fragment_error = 1;
    }
    phoneemu_counter_mmio_write(uc, offset, width, value, counter);
}

__declspec(dllexport) u32 phoneemu_scalar_repeated_size(void) {
    return (u32)sizeof(scalar_repeated_state);
}

__declspec(dllexport) u32 phoneemu_live_scalar_repeated_size(void) {
    return (u32)sizeof(live_scalar_repeated_state);
}

__declspec(dllexport) void phoneemu_scalar_begin(void *context) {
    scalar_repeated_state *state = (scalar_repeated_state *)context;
    u32 index, count = state->rule_count < 128 ? state->rule_count : 128;
    for (index = 0; index < count; ++index) state->rules[index].flags &= ~1u;
    state->active = state->repeated->counter->active != 0;
}

__declspec(dllexport) void phoneemu_scalar_refresh(void *context, u64 offset, u32 value) {
    scalar_repeated_state *state = (scalar_repeated_state *)context;
    u32 index, count = state->rule_count < 128 ? state->rule_count : 128;
    for (index = 0; index < count; ++index) {
        if (state->rules[index].offset == offset) {
            state->rules[index].value = value;
            state->rules[index].flags |= 1u;
        }
    }
}

__declspec(dllexport) void phoneemu_scalar_publish(void *context, const scalar_value *values, u32 amount) {
    scalar_repeated_state *state = (scalar_repeated_state *)context;
    u32 index, item, count = state->rule_count < 128 ? state->rule_count : 128;
    if (!values || amount > 128) return;
    for (index = 0; index < count; ++index) {
        for (item = 0; item < amount; ++item) {
            if (state->rules[index].offset == values[item].offset) {
                state->rules[index].value = values[item].value;
                state->rules[index].flags |= 1u;
                break;
            }
        }
    }
}

static void scalar_before_write(scalar_repeated_state *state) {
    u32 index, count = state->rule_count < 128 ? state->rule_count : 128;
    for (index = 0; index < count; ++index)
        if (!(state->rules[index].flags & 2u)) state->rules[index].flags &= ~1u;
}

static u64 scalar_repeated_read(
    void *uc, u64 offset, u32 width, scalar_repeated_state *state,
    live_scalar_repeated_state *live)
{
    counter_mmio_state *counter = state->repeated->counter;
    cached_mmio_state *cached = counter->cached;
    scalar_read_rule *rule;
    counter_poll *poll;
    counter_record *record;
    u32 index, candidate = 0, pc = 0, cpsr = 0, opcode = 0, operand = 0, repeat, value;
    u32 count = state->rule_count < 128 ? state->rule_count : 128;
    if (state->active && counter->active && width == 2 && !(offset & 1)
            && counter->record_count < 64 && cached->skipped == 0) {
        for (index = 0; index < count; ++index)
            if ((state->rules[index].flags & 1u) && state->rules[index].offset == offset) {
                candidate = 1;
                break;
            }
    }
    if (candidate && ((register_read)cached->reg_read)(uc, (int)cached->pc_register, &pc) == 0
            && ((register_read)cached->reg_read)(uc, (int)cached->cpsr_register, &cpsr) == 0) {
        for (index = 0; index < count; ++index) {
            rule = &state->rules[index];
            if (!(rule->flags & 1u) || rule->offset != offset || rule->pc != pc
                    || rule->cpsr != cpsr) continue;
            if (rule->poll_index >= counter->poll_count || rule->poll_index >= 128
                    || ((memory_read)counter->mem_read)(uc, pc, &opcode, rule->code_size) != 0
                    || opcode != rule->opcode
                    || ((register_read)cached->reg_read)(uc, (int)rule->address_register, &operand) != 0
                    || (u32)((u64)operand + (u64)rule->addend) != counter->base + offset)
                break;
            poll = &counter->polls[rule->poll_index];
            if (poll->offset != offset || poll->pc != pc) break;
            value = rule->value;
            if (rule->flags & 4u) {
                if (!live || !live->sources[index]
                        || (live->shifts[index] != 0 && live->shifts[index] != 16)) break;
                value = (*live->sources[index] >> live->shifts[index]) & 0xffffu;
            }
            repeat = poll->valid && poll->value == value ? poll->repeat + 1 : 1;
            if (!repeat || repeat == 4096 || repeat >= 65536) break;
            cached->active = 0;
            poll->value = value;
            poll->repeat = repeat;
            poll->valid = 1;
            record = &counter->records[counter->record_count++];
            record->offset = offset;
            record->pc = pc;
            record->cpsr = cpsr;
            record->value = value;
            /* Existing poll state keeps its true repetition; only ordered
             * history reserves bit31 to identify this scalar read kind. */
            record->repeat = repeat | 0x80000000u;
            return value;
        }
    }
    return phoneemu_repeated_counter_read(uc, offset, width, state->repeated);
}

__declspec(dllexport) u64 phoneemu_scalar_repeated_read(
    void *uc, u64 offset, u32 width, void *context)
{
    return scalar_repeated_read(uc, offset, width, (scalar_repeated_state *)context, 0);
}

__declspec(dllexport) u64 phoneemu_live_scalar_repeated_read(
    void *uc, u64 offset, u32 width, void *context)
{
    live_scalar_repeated_state *state = (live_scalar_repeated_state *)context;
    return scalar_repeated_read(uc, offset, width, &state->scalar, state);
}

__declspec(dllexport) void phoneemu_scalar_store_filter(
    void *uc, int access, u64 address, int width, i64 value, void *context)
{
    scalar_repeated_state *state = (scalar_repeated_state *)context;
    scalar_before_write(state);
    phoneemu_repeated_store_filter(uc, access, address, width, value, state->repeated);
}

__declspec(dllexport) void phoneemu_scalar_repeated_write(
    void *uc, u64 offset, u32 width, u64 value, void *context)
{
    scalar_repeated_state *state = (scalar_repeated_state *)context;
    scalar_before_write(state);
    phoneemu_repeated_counter_write(uc, offset, width, value, state->repeated);
}

/* An optional native pending member uses the existing reserved slot mask.
 * The ABI/layout and ordinary reserved=0 group remain unchanged. Older helpers
 * do not expose this capability, so they never receive native entry pointers. */
__declspec(dllexport) u32 phoneemu_native_pending_support(void) { return 2; }
__declspec(dllexport) u32 phoneemu_committed_poll_size(void) {
    return (u32)sizeof(committed_poll_state);
}

static int committed_poll_code(void *uc, committed_poll_state *state, counter_mmio_state *counter) {
    u8 actual[16];
    u32 index;
    if (!state->code_size || state->code_size > 16
            || ((memory_read)counter->mem_read)(uc, state->pc, actual, state->code_size) != 0)
        return 0;
    for (index = 0; index < state->code_size; ++index)
        if (actual[index] != state->code[index]) return 0;
    return 1;
}

static u64 committed_poll_read(
    void *uc, u64 offset, u32 width, committed_poll_state *state,
    live_scalar_repeated_state *live)
{
    counter_mmio_state *counter = state->scalar->repeated->counter;
    cached_mmio_state *cached = counter->cached;
    counter_poll *poll;
    counter_record *record;
    u32 pc = 0, cpsr = 0, operand = 0, repeat;
    if (state->active && state->group && state->slot_mask && !state->pending
            && counter->active && width == 2 && !(offset & 1)
            && counter->base + offset == state->address
            && counter->record_count < 64 && cached->skipped == 0
            && state->poll_index < counter->poll_count && state->poll_index < 128
            && ((register_read)cached->reg_read)(uc, (int)cached->pc_register, &pc) == 0
            && pc == state->pc
            && ((register_read)cached->reg_read)(uc, (int)cached->cpsr_register, &cpsr) == 0
            && (cpsr & state->cpsr_mask) == state->cpsr_value
            && committed_poll_code(uc, state, counter)
            && ((register_read)cached->reg_read)(uc, (int)state->address_register, &operand) == 0
            && (u32)((u64)operand + (u64)state->addend) == state->address) {
        poll = &counter->polls[state->poll_index];
        repeat = poll->valid && poll->value == 0 ? poll->repeat + 1 : 1;
        if (poll->pc == pc && poll->offset == offset && repeat && repeat != 4096 && repeat < 65536) {
            cached->active = 0;
            poll->value = 0;
            poll->repeat = repeat;
            poll->valid = 1;
            record = &counter->records[counter->record_count++];
            record->offset = offset;
            record->pc = pc;
            record->cpsr = cpsr;
            record->value = 0;
            record->repeat = repeat | 0x40000000u;
            state->read_cpsr = cpsr;
            state->read_epoch = state->epoch;
            state->accepted = state->pending = 1;
            state->active = 0;
            state->group->active |= state->slot_mask;
            return 0;
        }
    }
    return scalar_repeated_read(uc, offset, width, state->scalar, live);
}

__declspec(dllexport) u64 phoneemu_committed_poll_read(
    void *uc, u64 offset, u32 width, void *context)
{
    return committed_poll_read(uc, offset, width, (committed_poll_state *)context, 0);
}

__declspec(dllexport) u64 phoneemu_live_committed_poll_read(
    void *uc, u64 offset, u32 width, void *context)
{
    committed_poll_state *state = (committed_poll_state *)context;
    return committed_poll_read(uc, offset, width, state,
                              (live_scalar_repeated_state *)state->scalar);
}

__declspec(dllexport) void phoneemu_committed_poll_boundary(
    void *uc, u64 address, u32 size, void *context)
{
    native_code_entry *entry = (native_code_entry *)context;
    committed_poll_state *state = (committed_poll_state *)entry->context;
    counter_mmio_state *counter = state->scalar->repeated->counter;
    cached_mmio_state *cached = counter->cached;
    u32 pc = 0, cpsr = 0, operand = 0, result = 1;
    state->group->active &= ~state->slot_mask;
    if (!state->pending) return;
    state->pending = 0;
    if (!entry->prior_python && state->accepted && state->read_epoch == state->epoch
            && address == state->successor && size == state->successor-state->pc
            && ((register_read)cached->reg_read)(uc, (int)cached->pc_register, &pc) == 0
            && pc == state->successor
            && ((register_read)cached->reg_read)(uc, (int)cached->cpsr_register, &cpsr) == 0
            && cpsr == state->read_cpsr && committed_poll_code(uc, state, counter)
            && ((register_read)cached->reg_read)(uc, (int)state->address_register, &operand) == 0
            && (u32)((u64)operand + (u64)state->addend) == state->address
            && ((register_read)cached->reg_read)(uc, (int)state->result_register, &result) == 0
            && result == 0) {
        state->committed = 1;
        state->group->stopped = 1;
        if (state->sparse && state->sparse->meter_enabled) {
            state->sparse->last_seen_address = address;
            state->sparse->last_seen_size = size;
            state->sparse->last_seen_admitted = 0;
        }
        state->error = ((emulator_stop)state->stop)(uc);
        return;
    }
    /* Invoke the original guarded Python pending member at this very boundary.
     * Its board proof and exception/stop semantics remain the fallback policy. */
    state->fallback_used = 1;
    ((code_callback)state->fallback)(uc, address, size, (void *)0);
}

static void committed_poll_disarm(committed_poll_state *state) {
    state->active = state->pending = 0;
    if (state->group) state->group->active &= ~state->slot_mask;
}

__declspec(dllexport) void phoneemu_committed_poll_store(
    void *uc, int access, u64 address, int width, i64 value, void *context)
{
    committed_poll_state *state = (committed_poll_state *)context;
    counter_mmio_state *counter = state->scalar->repeated->counter;
    committed_poll_disarm(state);
    state->write_pending = width > 0;
    state->write_next = address-counter->base;
    state->write_end = state->write_next+(width > 0 ? (u64)width : 0);
    phoneemu_scalar_store_filter(uc, access, address, width, value, state->scalar);
}

__declspec(dllexport) void phoneemu_committed_poll_write(
    void *uc, u64 offset, u32 width, u64 value, void *context)
{
    committed_poll_state *state = (committed_poll_state *)context;
    /* A normal architectural callback already ran before these fragments and
     * may have primed a new board predicate. Keep that fresh proof. A direct
     * host mapped write has no architectural observer and must revoke first. */
    if (state->write_pending && offset == state->write_next
            && width && offset+width <= state->write_end) {
        state->write_next += width;
        if (state->write_next == state->write_end) state->write_pending = 0;
    } else {
        state->write_pending = 0;
        committed_poll_disarm(state);
    }
    phoneemu_scalar_repeated_write(uc, offset, width, value, state->scalar);
}

/* Optional request/release latch. The board supplies its shared state and
 * constant clock interval. Original guarded stores perform the same mutation
 * as the ordinary device at the architectural observer, before any later
 * Python observer. The ordered row publishes events/diagnostics separately.
 * No clock advances, ready completion, CPU register or instruction changes. */
__declspec(dllexport) u32 phoneemu_request_latch_size(void) {
    return (u32)sizeof(request_latch_state);
}
__declspec(dllexport) u32 phoneemu_request_latch_values_size(void) {
    return (u32)sizeof(request_latch_values);
}
__declspec(dllexport) u64 phoneemu_request_latch_read(
    void *uc, u64 offset, u32 width, void *context)
{
    request_latch_state *state = (request_latch_state *)context;
    return phoneemu_committed_poll_read(uc, offset, width, state->poll);
}

__declspec(dllexport) u64 phoneemu_live_request_latch_read(
    void *uc, u64 offset, u32 width, void *context)
{
    request_latch_state *state = (request_latch_state *)context;
    return phoneemu_live_committed_poll_read(uc, offset, width, state->poll);
}

__declspec(dllexport) void phoneemu_request_latch_store(
    void *uc, int access, u64 address, int width, i64 value, void *context)
{
    request_latch_state *state = (request_latch_state *)context;
    committed_poll_state *commit = state->poll;
    scalar_repeated_state *scalar = commit->scalar;
    repeated_counter_state *repeated = scalar->repeated;
    counter_mmio_state *counter = repeated->counter;
    cached_mmio_state *cached = counter->cached;
    request_latch_values *values = state->values;
    repeated_write_rule *rule;
    counter_record *record;
    u64 offset = address-counter->base;
    u32 pc = 0, cpsr = 0, operand = 0, source = 0, opcode = 0, index, aborted;
    u32 count = state->rule_count < 16 ? state->rule_count : 16;
    if (state->staged) {
        state->fragment_error = 1;
        ((memory_callback)repeated->write_observer)(uc, access, address, width, value, (void *)0);
        return;
    }
    if (state->active && values && counter->active && width == 2 && !(offset & 1)
            && offset == state->request_offset && (value == 0 || value == 1)
            && !repeated->staged && !commit->write_pending
            && counter->record_count < 64 && cached->skipped == 0
            && state->delay && state->ticks <= ~(u64)0-state->delay
            && (value == 0 || !values->requested)
            && ((register_read)cached->reg_read)(uc, (int)cached->pc_register, &pc) == 0
            && ((register_read)cached->reg_read)(uc, (int)cached->cpsr_register, &cpsr) == 0) {
        for (index = 0; index < count; ++index) {
            rule = &state->rules[index];
            if (!rule->enabled || rule->pc != pc || rule->cpsr != cpsr
                    || rule->offset != offset || rule->value != (u64)value) continue;
            if (((memory_read)counter->mem_read)(uc, pc, &opcode, rule->code_size) != 0
                    || opcode != rule->opcode
                    || ((register_read)cached->reg_read)(uc, (int)rule->address_register, &operand) != 0
                    || (u32)((u64)operand+(u64)rule->addend) != address
                    || ((register_read)cached->reg_read)(uc, (int)rule->source_register, &source) != 0
                    || source != (u64)value) break;
            scalar_before_write(scalar);
            for (index = 0; index < scalar->rule_count && index < 128; ++index)
                if (scalar->rules[index].offset == state->status_offset)
                    scalar->rules[index].flags &= ~1u;
            cached->active = 0;
            phoneemu_counter_mmio_clear_polls(counter);
            commit->active = 0;
            aborted = values->due_valid != 0;
            values->requested = value != 0;
            values->word = 0;
            values->due_valid = value != 0;
            if (value) values->due = state->ticks+state->delay;
            record = &counter->records[counter->record_count++];
            record->offset = offset;
            record->pc = pc;
            record->cpsr = cpsr;
            record->value = (u32)value;
            record->repeat = 0x20000000u | (!value && aborted ? 0x10000000u : 0);
            state->staged_offset = offset;
            state->staged_value = (u64)value;
            state->staged = 1;
            /* A prepared board-owned zero proof keeps its existing epoch.
             * The first request journal row authorizes its newly latched due. */
            if (value && state->allow_wait && commit->group && commit->slot_mask
                    && commit->code_size && !commit->accepted && !commit->pending)
                commit->active = 1;
            return;
        }
    }
    phoneemu_committed_poll_store(uc, access, address, width, value, commit);
}

__declspec(dllexport) void phoneemu_request_latch_write(
    void *uc, u64 offset, u32 width, u64 value, void *context)
{
    request_latch_state *state = (request_latch_state *)context;
    if (state->staged) {
        state->staged = 0;
        if (!state->fragment_error && offset == state->staged_offset
                && width == 2 && value == state->staged_value) return;
        state->fragment_error = 1;
    }
    phoneemu_committed_poll_write(uc, offset, width, value, state->poll);
}

__declspec(dllexport) u32 phoneemu_bit_mask_size(void) {
    return (u32)sizeof(bit_mask_state);
}
__declspec(dllexport) u64 phoneemu_bit_mask_read(
    void *uc, u64 offset, u32 width, void *context)
{
    bit_mask_state *state = (bit_mask_state *)context;
    return state->live_reads
        ? phoneemu_live_request_latch_read(uc, offset, width, state->latch)
        : phoneemu_request_latch_read(uc, offset, width, state->latch);
}

__declspec(dllexport) void phoneemu_bit_mask_store(
    void *uc, int access, u64 address, int width, i64 value, void *context)
{
    bit_mask_state *state = (bit_mask_state *)context;
    request_latch_state *latch = state->latch;
    committed_poll_state *commit = latch->poll;
    scalar_repeated_state *scalar = commit->scalar;
    repeated_counter_state *repeated = scalar->repeated;
    counter_mmio_state *counter = repeated->counter;
    cached_mmio_state *cached = counter->cached;
    bit_mask_rule *rule;
    counter_record *record;
    bit_mask_record *details;
    u64 offset = address-counter->base;
    u32 pc = 0, cpsr = 0, operand = 0, source = 0, opcode = 0, index;
    u32 old_mask, new_mask, bits, pending, routes, eligible, status, release;
    u32 count = state->rule_count < 16 ? state->rule_count : 16;
    if (state->staged) {
        state->fragment_error = 1;
        ((memory_callback)repeated->write_observer)(uc, access, address, width, value, (void *)0);
        return;
    }
    if (state->active && state->mask && state->pending && state->routes && state->status
            && counter->active && width == 2 && !(offset & 1)
            && value >= 0 && (u64)value <= 0xffffu
            && !latch->staged && !repeated->staged && !commit->write_pending
            && counter->record_count < 64 && !cached->skipped) {
        for (index = 0; index < count; ++index)
            if (state->rules[index].store.enabled && state->rules[index].store.offset == offset) break;
        if (index == count) {
            phoneemu_request_latch_store(uc, access, address, width, value, latch);
            return;
        }
        if (((register_read)cached->reg_read)(uc, (int)cached->pc_register, &pc) == 0
            && ((register_read)cached->reg_read)(uc, (int)cached->cpsr_register, &cpsr) == 0) {
        for (index = 0; index < count; ++index) {
            rule = &state->rules[index];
            if (!rule->store.enabled || rule->store.pc != pc || rule->store.cpsr != cpsr
                    || rule->store.offset != offset) continue;
            if ((rule->operation != 1 && rule->operation != 2)
                    || (rule->shift != 0 && rule->shift != 16) || !rule->shadow
                    || ((memory_read)counter->mem_read)(uc, pc, &opcode, rule->store.code_size) != 0
                    || opcode != rule->store.opcode
                    || ((register_read)cached->reg_read)(uc, (int)rule->store.address_register, &operand) != 0
                    || (u32)((u64)operand+(u64)rule->store.addend) != address
                    || ((register_read)cached->reg_read)(uc, (int)rule->store.source_register, &source) != 0
                    || (source & 0xffffu) != (u32)value) break;
            old_mask = *state->mask;
            if (old_mask & ~rule->allowed_mask) break;
            bits = (u32)value << rule->shift;
            new_mask = (rule->operation == 1 ? old_mask | bits : old_mask & ~bits)
                       & rule->allowed_mask;
            pending = *state->pending;
            routes = *state->routes;
            eligible = pending & ~new_mask & state->input_mask;
            status = eligible & ~routes;
            release = (status ? state->primary_clear_bit : 0)
                      | ((eligible & routes) ? state->routed_clear_bit : 0);
            committed_poll_disarm(commit);
            scalar_before_write(scalar);
            for (index = 0; index < repeated->rule_count && index < 16; ++index)
                if (offset < repeated->rules[index].offset+2 && repeated->rules[index].offset < offset+2)
                    repeated->rules[index].enabled = 0;
            cached->active = 0;
            phoneemu_counter_mmio_clear_polls(counter);
            details = &state->records[counter->record_count];
            details->old_mask = old_mask;
            details->new_mask = new_mask;
            details->pending = pending;
            details->routes = routes;
            details->status = status;
            details->release_clear_mask = release;
            record = &counter->records[counter->record_count++];
            record->offset = offset;
            record->pc = pc;
            record->cpsr = cpsr;
            record->value = (u32)value;
            record->repeat = 0x08000000u;
            *rule->shadow = (u32)value;
            *state->mask = new_mask;
            *state->status = status;
            counter->release_clear_mask = release;
            state->staged_offset = offset;
            state->staged_value = (u64)value;
            state->staged_pc = pc;
            state->staged_cpsr = cpsr;
            state->staged = 1;
            return;
        }
        }
    }
    phoneemu_request_latch_store(uc, access, address, width, value, latch);
}

__declspec(dllexport) void phoneemu_bit_mask_write(
    void *uc, u64 offset, u32 width, u64 value, void *context)
{
    bit_mask_state *state = (bit_mask_state *)context;
    cached_mmio_state *cached = state->latch->poll->scalar->repeated->counter->cached;
    u32 pc = 0, cpsr = 0;
    if (state->staged) {
        state->staged = 0;
        if (!state->fragment_error && offset == state->staged_offset
                && width == 2 && value == state->staged_value
                && ((register_read)cached->reg_read)(uc, (int)cached->pc_register, &pc) == 0
                && ((register_read)cached->reg_read)(uc, (int)cached->cpsr_register, &cpsr) == 0
                && pc == state->staged_pc && cpsr == state->staged_cpsr) return;
        state->fragment_error = 1;
    }
    phoneemu_request_latch_write(uc, offset, width, value, state->latch);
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

/* Optional generic host audio arithmetic. No guest memory, timing, hardware
 * defaults or firmware data enters this API. The caller supplies bounded
 * oscillator segments and resets their recurrence at absolute sample times.
 * Keeping segments short bounds drift; no CRT or transcendental calls are
 * required in the sample loop. Existing observer ABI/functions are unchanged. */
typedef struct audio_oscillator {
    double sine, cosine, sine_step, cosine_step;
    double decay, decay_step, sustain, amplitude;
} audio_oscillator;

__declspec(dllexport) u32 phoneemu_audio_oscillator_size(void) {
    return (u32)sizeof(audio_oscillator);
}

__declspec(dllexport) int phoneemu_audio_mix_segment(
    double *output, u32 frames, audio_oscillator *oscillators, u32 count,
    double gain, double envelope, double envelope_step,
    double release, double release_step)
{
    u32 i, n;
    if (!output || !oscillators || !frames || frames > 2048 || !count || count > 16)
        return 1;
    for (n = 0; n < frames; ++n) {
        double value = 0;
        double attack = envelope < 1 ? envelope : 1;
        for (i = 0; i < count; ++i) {
            audio_oscillator *p = oscillators + i;
            double sine = p->sine;
            value += p->amplitude * (p->sustain + (1 - p->sustain) * p->decay) * sine;
            p->sine = sine * p->cosine_step + p->cosine * p->sine_step;
            p->cosine = p->cosine * p->cosine_step - sine * p->sine_step;
            p->decay *= p->decay_step;
        }
        output[n] += gain * value * attack * release;
        envelope += envelope_step;
        release *= release_step;
    }
    return 0;
}

__declspec(dllexport) int phoneemu_audio_quantize(const double *input, short *output, u32 frames) {
    u32 n;
    if (!input || !output || frames > 5760000) return 1;
    for (n = 0; n < frames; ++n) {
        double value = input[n];
        int integer;
        double fraction;
        /* Saturation also bounds the cast; NaN is an explicit error. */
        if (value != value) return 2;
        if (value >= 32767) { output[n] = 32767; continue; }
        if (value <= -32768) { output[n] = -32768; continue; }
        integer = (int)value;
        fraction = value - integer;
        /* Match Python's ties-to-even rounding rather than lround's rule. */
        if (fraction > .5 || (fraction == .5 && (integer & 1))) ++integer;
        if (fraction < -.5 || (fraction == -.5 && (integer & 1))) --integer;
        output[n] = (short)integer;
    }
    return 0;
}

/* Optional wide-float band-limited reconstruction. Python supplies a bounded
 * analytic interpolation kernel; no waveform, device data, clock, guest state
 * or completion policy belongs to this arithmetic helper. Source extension is
 * zero and exact integer positions preserve their original samples. ABI1 and
 * all existing observer/audio entry points retain their preceding behavior. */
__declspec(dllexport) int phoneemu_audio_reconstruct(
    const double *source, u32 source_frames, const double *kernels,
    u32 phase_count, u32 radius, double origin, double step,
    double *output, u32 frames)
{
    u32 n, tap, taps = 2 * radius;
    if (!source || !kernels || !output || source_frames > 5760002
            || phase_count < 2 || phase_count > 4096 || !radius || radius > 64
            || frames > 5760000 || (u64)frames * taps > 737280000
            || !(origin >= -5760002 && origin <= 5760002)
            || !(step >= 0 && step <= 16)) return 1;
    for (n = 0; n < frames; ++n) {
        double position = origin + (double)n * step;
        double value = 0;
        u32 left, phase;
        const double *weights;
        if (!(position >= 0 && position < source_frames)) {
            output[n] = 0;
            continue;
        }
        left = (u32)position;
        phase = (u32)((position - left) * phase_count + .5);
        if (phase == phase_count) { ++left; phase = 0; }
        if (!phase) {
            output[n] = left < source_frames ? source[left] : 0;
            continue;
        }
        weights = kernels + (u64)phase * taps;
        for (tap = 0; tap < taps; ++tap) {
            int index = (int)left - (int)radius + 1 + (int)tap;
            if (index >= 0 && (u32)index < source_frames)
                value += source[index] * weights[tap];
        }
        output[n] = value;
    }
    return 0;
}

/* Host-only SDL_mixer effect. Gain is continuous across callback blocks, rather
 * than SDL's blockwise fade steps. No Python/GIL, allocation, mixer lock or
 * guest state is touched on the audio thread. Existing DLL ABI is unchanged.
 * The main thread keeps this state alive until the effect is detached. */
typedef void *(*audio_get_chunk)(int);
typedef struct audio_ramp {
    u32 channels, attack_frames, release_frames;
    volatile u32 release_requested;
    u32 position, release_position;
    volatile u32 released, complete;
    double gain, release_gain;
    void *expected_chunk;
    audio_get_chunk get_chunk;
} audio_ramp;

__declspec(dllexport) u32 phoneemu_audio_ramp_size(void) {
    return (u32)sizeof(audio_ramp);
}

__declspec(dllexport) void phoneemu_audio_ramp_request(audio_ramp *state) {
    /* Aligned u32 loads/stores are atomic on this x64-only helper. The audio
     * thread owns all envelope arithmetic; this is its sole command word. */
    if (state) state->release_requested = 1;
}

__declspec(dllexport) void phoneemu_audio_ramp_done(int channel, void *userdata) {
    audio_ramp *state = (audio_ramp *)userdata;
    (void)channel;
    if (state) state->complete = 1;
}

__declspec(dllexport) void phoneemu_audio_ramp_effect(
    int channel, void *stream, int length, void *userdata)
{
    audio_ramp *state = (audio_ramp *)userdata;
    short *samples = (short *)stream;
    u32 frames, frame, component;
    if (!state || !stream || length <= 0 || state->complete
            || !state->channels || state->channels > 8
            || length % (2 * state->channels)) return;
    /* Mix_GetChunk is a lock-free lookup, unlike halt/register/expire. An EOF
     * race must never apply our envelope to another owner's recycled slot. */
    if (state->get_chunk && state->get_chunk(channel) != state->expected_chunk) return;
    frames = (u32)length / (2 * state->channels);
    if (state->release_requested && !state->released) {
        state->released = 1;
        state->release_gain = state->gain;
    }
    for (frame = 0; frame < frames; ++frame) {
        double gain, t;
        if (state->released) {
            if (state->release_frames <= 1
                    || state->release_position >= state->release_frames - 1) {
                gain = 0;
                state->released = 2;
            } else {
                t = (double)state->release_position / (state->release_frames - 1);
                gain = state->release_gain * (1 - t*t*(3 - 2*t));
                ++state->release_position;
            }
        } else if (state->attack_frames <= 1
                || state->position >= state->attack_frames - 1) {
            gain = 1;
        } else {
            t = (double)state->position / (state->attack_frames - 1);
            gain = t*t*(3 - 2*t);
        }
        for (component = 0; component < state->channels; ++component) {
            u32 index = frame * state->channels + component;
            samples[index] = (short)(samples[index] * gain);
        }
        state->gain = gain;
        if (state->position != 0xffffffffU) ++state->position;
    }
}

/* Optional held oscillator on the same owned-channel/ramp contract. A bounded
 * table represents one cycle; a fractional phase preserves the requested
 * frequency across arbitrary SDL blocks and silent backing-chunk loops.
 * This state is host presentation only, never a guest timer or completion. */
typedef struct audio_held {
    audio_ramp ramp;
    const short *table;
    u32 table_frames;
    double phase, step, level;
} audio_held;

__declspec(dllexport) u32 phoneemu_audio_held_size(void) {
    return (u32)sizeof(audio_held);
}

__declspec(dllexport) void phoneemu_audio_held_effect(
    int channel, void *stream, int length, void *userdata)
{
    audio_held *state = (audio_held *)userdata;
    short *samples = (short *)stream;
    u32 frames, frame, component;
    if (!state || !stream || length <= 0 || state->ramp.complete
            || !state->ramp.channels || state->ramp.channels > 8
            || length % (2 * state->ramp.channels)
            || !state->table || state->table_frames < 64 || state->table_frames > 8192
            || !(state->phase >= 0 && state->phase < state->table_frames)
            || !(state->step > 0 && state->step < state->table_frames / 2.0)
            || !(state->level >= 0 && state->level <= 1)) return;
    if (state->ramp.get_chunk
            && state->ramp.get_chunk(channel) != state->ramp.expected_chunk) return;
    frames = (u32)length / (2 * state->ramp.channels);
    for (frame = 0; frame < frames; ++frame) {
        u32 left = (u32)state->phase;
        u32 right = left + 1 == state->table_frames ? 0 : left + 1;
        double fraction = state->phase - left;
        double value = (state->table[left] * (1 - fraction)
                        + state->table[right] * fraction) * state->level;
        int integer = (int)value;
        double part = value - integer;
        if (part > .5 || (part == .5 && (integer & 1))) ++integer;
        if (part < -.5 || (part == -.5 && (integer & 1))) --integer;
        for (component = 0; component < state->ramp.channels; ++component)
            samples[frame * state->ramp.channels + component] = (short)integer;
        state->phase += state->step;
        if (state->phase >= state->table_frames) state->phase -= state->table_frames;
    }
    phoneemu_audio_ramp_effect(channel, stream, length, &state->ramp);
}

/* Single producer/main thread, single consumer/SDL thread. This x64 helper
 * publishes cursors with interlocked operations: buffered bytes become visible
 * before write_cursor, and cannot be reused before read_cursor is published.
 * Only transport moves here; the input PCM has its final format and gain. */
i64 _InterlockedCompareExchange64(volatile i64 *, i64, i64);
i64 _InterlockedExchange64(volatile i64 *, i64);
#pragma intrinsic(_InterlockedCompareExchange64)
#pragma intrinsic(_InterlockedExchange64)

typedef struct audio_pcm {
    audio_ramp ramp;
    u8 *data;
    u64 capacity;
    volatile i64 read_cursor, write_cursor;
    u64 underrun_bytes;
    volatile i64 finished;
    u64 callback_bytes, startup_silence_bytes;
    u32 started, reserved;
} audio_pcm;

static u64 audio_pcm_load(volatile i64 *cursor) {
    return (u64)_InterlockedCompareExchange64(cursor, 0, 0);
}

__declspec(dllexport) u32 phoneemu_audio_pcm_size(void) {
    return (u32)sizeof(audio_pcm);
}

__declspec(dllexport) i64 phoneemu_audio_pcm_pending(audio_pcm *state) {
    u64 read, write;
    if (!state) return -1;
    read = audio_pcm_load(&state->read_cursor);
    write = audio_pcm_load(&state->write_cursor);
    if (write < read || write - read > state->capacity) return -1;
    return (i64)(write - read);
}

__declspec(dllexport) void phoneemu_audio_pcm_finish(audio_pcm *state) {
    if (state) _InterlockedExchange64(&state->finished, 1);
}

__declspec(dllexport) int phoneemu_audio_pcm_append(
    audio_pcm *state, const u8 *source, u64 length)
{
    u64 read, write, at, first, index;
    volatile u8 *target;
    if (!state || !state->data || !state->capacity || !source
            || !state->ramp.channels || state->ramp.channels > 8
            || length % (2 * state->ramp.channels)
            || state->capacity % (2 * state->ramp.channels) || state->ramp.complete)
        return -1;
    read = audio_pcm_load(&state->read_cursor);
    write = audio_pcm_load(&state->write_cursor);
    if (write < read || write - read > state->capacity
            || length > state->capacity - (write - read)
            || write > 0x7fffffffffffffffULL - length) return -1;
    at = write % state->capacity;
    first = state->capacity - at;
    if (first > length) first = length;
    target = state->data;
    /* Volatile byte stores keep this CRT-free and bounded. Publication is a
     * single release operation after both contiguous spans are complete. */
    for (index = 0; index < first; ++index) target[at + index] = source[index];
    for (; index < length; ++index) target[index - first] = source[index];
    _InterlockedExchange64(&state->write_cursor, (i64)(write + length));
    return 0;
}

__declspec(dllexport) void phoneemu_audio_pcm_effect(
    int channel, void *stream, int length, void *userdata)
{
    audio_pcm *state = (audio_pcm *)userdata;
    volatile u8 *target = (volatile u8 *)stream;
    u64 read, write, available, at, first, index;
    if (!state || !stream || length <= 0 || state->ramp.complete
            || !state->ramp.channels || state->ramp.channels > 8
            || length % (2 * state->ramp.channels) || !state->data || !state->capacity
            || state->capacity % (2 * state->ramp.channels)) return;
    if (state->ramp.get_chunk
            && state->ramp.get_chunk(channel) != state->ramp.expected_chunk) return;
    read = audio_pcm_load(&state->read_cursor);
    write = audio_pcm_load(&state->write_cursor);
    if (write < read || write - read > state->capacity) return;
    available = write - read;
    if (!state->started) {
        if ((u64)length > state->callback_bytes) state->callback_bytes = (u64)length;
        /* SDL renders a complete callback ahead of playback. Starting with
         * just one source frame can exhaust it before the next timely frame
         * arrives. Prime two actual callback extents once; EOF flushes short
         * streams. Never re-prime after a later underrun or alter its samples. */
        if (!audio_pcm_load(&state->finished) && available < 2 * state->callback_bytes) {
            for (index = 0; index < (u64)length; ++index) target[index] = 0;
            state->startup_silence_bytes += (u64)length;
            return;
        }
        state->started = 1;
    }
    if (available > (u64)length) available = (u64)length;
    at = read % state->capacity;
    first = state->capacity - at;
    if (first > available) first = available;
    for (index = 0; index < first; ++index) target[index] = state->data[at + index];
    for (; index < available; ++index) target[index] = state->data[index - first];
    for (; index < (u64)length; ++index) target[index] = 0;
    state->underrun_bytes += (u64)length - available;
    _InterlockedExchange64(&state->read_cursor, (i64)(read + available));
    /* Retain only an explicitly requested existing host attack/release.
     * Ordinary PCM (including VOX) never performs gain/sample arithmetic. */
    if (state->ramp.attack_frames > 1 || state->ramp.release_requested)
        phoneemu_audio_ramp_effect(channel, stream, length, &state->ramp);
}

/* Optional passive RAM-write observation. The caller proves that its normal
 * observer only increments a diagnostic counter in this interval. Original
 * guest stores execute unchanged. Live ownership bytes are checked at every
 * accepted access; all other accesses retain the original guarded callback. */
typedef struct counted_memory_write_state {
    void *callback;
    const memory_byte_proof *proofs;
    u64 begin, end, value, accepted;
    u32 proof_count;
    volatile u32 active;
} counted_memory_write_state;

__declspec(dllexport) u32 phoneemu_counted_memory_write_size(void) {
    return (u32)sizeof(counted_memory_write_state);
}

__declspec(dllexport) void phoneemu_counted_memory_write_filter(
    void *uc, int access, u64 address, int width, i64 value, void *context)
{
    counted_memory_write_state *state = (counted_memory_write_state *)context;
    if (state->active && width > 0 && width <= 8 && address >= state->begin
            && address < state->end && (u64)width <= state->end-address
            && state->value != ~(u64)0 && state->proof_count
            && state->proof_count <= 16
            && !phoneemu_memory_first_mismatch(state->proofs, state->proof_count)) {
        ++state->value;
        ++state->accepted;
        return;
    }
    ((memory_callback)state->callback)(uc, access, address, width, value, (void *)0);
}
