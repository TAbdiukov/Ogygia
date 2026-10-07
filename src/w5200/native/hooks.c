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

__declspec(dllexport) u64 phoneemu_repeated_counter_read(
    void *uc, u64 offset, u32 width, void *context)
{
    repeated_counter_state *state = (repeated_counter_state *)context;
    return phoneemu_counter_mmio_read(uc, offset, width, state->counter);
}

/* The architectural memory-write observer precedes backend MMIO fragments.
 * An accepted aligned store skips the redundant bus callback and stages its
 * one expected fragment. No record is published before that fragment arrives.
 * Ordinary writes retain the full architectural-width callback and its guards. */
__declspec(dllexport) void phoneemu_repeated_store_filter(
    void *uc, int access, u64 address, int width, i64 value, void *context)
{
    repeated_counter_state *state = (repeated_counter_state *)context;
    counter_mmio_state *counter = state->counter;
    cached_mmio_state *cached = counter->cached;
    repeated_write_rule *rule;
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
    counter_record *record;
    u32 pc = 0, cpsr = 0;
    if (state->staged) {
        state->staged = 0;
        if (!state->fragment_error && offset == state->staged_offset
                && width == 2 && value == state->staged_value
                && counter->record_count < 64
                && ((register_read)cached->reg_read)(uc, (int)cached->pc_register, &pc) == 0
                && ((register_read)cached->reg_read)(uc, (int)cached->cpsr_register, &cpsr) == 0
                && pc == state->staged_pc && cpsr == state->staged_cpsr) {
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
        state->fragment_error = 1;
    }
    phoneemu_counter_mmio_write(uc, offset, width, value, counter);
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
