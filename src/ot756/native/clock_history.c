/* Optional synchronous validation of the current OT756 retired IRQ history.
 * No guest execution, device values, mutable mirrors or successful-result cache.
 * Every noncanonical/invalid input declines to the unchanged Python validator.
 */
#define PY_SSIZE_T_CLEAN
#include <Python.h>

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

typedef unsigned long long u64;
static u64 calls = 0, accepted = 0;  /* Host diagnostics, never authorization. */
enum { GENERATION, TCB, KIND, BASE, SIZE, INTERRUPTED, SP, FIRST_TICKS,
       FIRST_EPOCH, RETIRED_TICKS, RETIRED_EPOCH, STATUS_FIRST, STATUS_FINAL,
       DEPTH, KEY_COUNT };
enum { SERVICED, FIRST_DUE, ARM_EPOCH, LAST_TICKS, LAST_EPOCH, HANDLER_SP,
       WORKSPACE_LOW, DISPATCH_R8, BOOT_BASE, BOOT_SIZE, LOW_END, MAIN_END,
       CONTEXT_COUNT };

static const char *names[KEY_COUNT] = {
    "generation", "tcb", "stack_kind", "stack_base", "stack_size",
    "interrupted_sp", "sp", "first_ticks", "first_epoch", "retired_ticks",
    "retired_epoch", "status_first", "status_final", "irq_depth"
};

static int number(PyObject *value, u64 *out) {
    if (!value || !PyLong_CheckExact(value)) return 0;
    *out = PyLong_AsUnsignedLongLong(value);
    if (PyErr_Occurred()) { PyErr_Clear(); return 0; }
    return 1;
}

static int tuple_numbers(PyObject *tuple, Py_ssize_t count, u64 *out) {
    Py_ssize_t i;
    if (!PyTuple_CheckExact(tuple) || PyTuple_Size(tuple) != count) return 0;
    for (i = 0; i < count; ++i)
        if (!number(PyTuple_GetItem(tuple, i), out+i)) return 0;
    return 1;
}

static int text(PyObject *value, const char *expected) {
    int equal;
    if (!value || !PyUnicode_CheckExact(value)) return 0;
    equal = PyUnicode_CompareWithASCIIString(value, expected) == 0;
    if (PyErr_Occurred()) { PyErr_Clear(); return 0; }
    return equal;
}

/* Inputs are freshly materialized canonical descriptor values, not an earlier
 * mapping authorization. No pointer or successful extent result is retained.
 */
static int mapped(PyObject *regions, PyObject *copies, u64 base, u64 size,
                  u64 low_end, u64 main_end) {
    Py_ssize_t i, count;
    u64 row[3], end;
    int covered = 0;
    if (!size || !((base < low_end && size <= low_end-base)
            || (0x03000000ULL <= base && base < main_end && size <= main_end-base))) return 0;
    end = base+size;
    count = PyTuple_Size(regions);
    for (i = 0; i < count; ++i) {
        PyObject *region = PyTuple_GetItem(regions, i), *perms;
        u64 start, extent;
        Py_ssize_t n, j;
        int readable = 0, writable = 0;
        if (!PyTuple_CheckExact(region) || PyTuple_Size(region) != 3
                || !number(PyTuple_GetItem(region,0), &start)
                || !number(PyTuple_GetItem(region,1), &extent)) return 0;
        perms = PyTuple_GetItem(region,2);
        if (!PyUnicode_CheckExact(perms)) return 0;
        n = PyUnicode_GetLength(perms);
        if (n < 0 || n > 8) { if (PyErr_Occurred()) PyErr_Clear(); return 0; }
        for (j = 0; j < n; ++j) {
            Py_UCS4 c = PyUnicode_ReadChar(perms,j);
            if (c == 'r') readable = 1;
            if (c == 'w') writable = 1;
        }
        if (PyErr_Occurred()) { PyErr_Clear(); return 0; }
        if (readable && writable && start <= base && extent >= end-start) covered = 1;
    }
    if (!covered) return 0;
    for (i = 0; i < PyTuple_Size(copies); ++i) {
        if (!tuple_numbers(PyTuple_GetItem(copies,i),3,row)
                || row[2] > (~0ULL)-row[0]) return 0;
        if (base < row[0]+row[2] && row[0] < end) return 0;
    }
    return 1;
}

API unsigned int ot756_clock_history_abi(void) { return 1; }
API void ot756_clock_history_counts(u64 *out) {
    if (out) { out[0] = calls; out[1] = accepted; }
}

/* Instruction observation only. Python publishes/drains around every Python
 * engine callback and CPU interval. No guest instruction, clock, IRQ, memory
 * or register is changed here. Special boundaries retain the Python hook.
 */
typedef void (*instruction_callback)(void *, u64, unsigned int, void *);
typedef int (*instruction_register_read)(void *, int, void *);
typedef int (*instruction_memory_read)(void *, u64, void *, u64);
typedef struct instruction_entry {
    u64 address;
    unsigned int width, thumb;
} instruction_entry;
typedef struct instruction_range { u64 start, end; } instruction_range;
typedef struct instruction_observer {
    instruction_callback callback;
    instruction_register_read reg_read;
    instruction_memory_read mem_read;
    u64 *sites;
    instruction_range *ranges;
    unsigned int site_count, range_count, active, cpsr_register;
    u64 count;
    unsigned int next, retained;
    instruction_entry entries[32];
} instruction_observer;

API unsigned int ot756_instruction_observer_size(void) { return sizeof(instruction_observer); }
API void ot756_instruction_observe(void *uc, u64 address, unsigned int width, void *context) {
    instruction_observer *s = (instruction_observer *)context;
    unsigned int i, cpsr = 0, opcode = 0, left = 0, right;
    int ordinary = s->active && (width == 2 || width == 4);
    if (ordinary) {
        right = s->site_count;
        while (left < right) {
            unsigned int mid = left+(right-left)/2;
            if (s->sites[mid] < address) left = mid+1; else right = mid;
        }
        if ((left < s->site_count && s->sites[left] == address)
                || (0x03B5E6C2 <= address && address < 0x03B5E6E4)
                || (0x3C6D2 <= address && address < 0x3C778)) ordinary = 0;
    }
    if (ordinary && width == 4) {
        if (s->reg_read(uc, s->cpsr_register, &cpsr)) ordinary = 0;
        if (ordinary && !(cpsr&32) && !(address&3)) {
            for (i = 0; i < s->range_count; ++i)
                if (s->ranges[i].start <= address && address+4 <= s->ranges[i].end) break;
            /* Unproved mappings never cause speculative reads. */
            if (i == s->range_count || s->mem_read(uc, address, &opcode, 4)
                    || opcode == 0xEE010E10) ordinary = 0;
        }
    }
    if (!ordinary) { s->callback(uc, address, width, 0); return; }
    s->entries[s->next].address = address;
    s->entries[s->next].width = width;
    s->entries[s->next].thumb = width == 2 || (cpsr&32);
    s->next = (s->next+1)&31;
    if (s->retained < 32) ++s->retained;
    ++s->count;
}

/* Fresh scalar-only queued25 proof. This deliberately accepts only
 * active writes/readbacks. Other grammars and every decline run the original Python
 * validator, preserving its diagnostics and arbitrary-integer semantics.
 * All numbers are below 2^48, so the bounded grid products cannot overflow.
 */
static int queued_numbers(PyObject *record, PyObject *keys, int count, u64 *out) {
    int i;
    Py_ssize_t position = 0;
    PyObject *key, *value;
    if (!PyDict_CheckExact(record)) return 0;
    /* No user equality/hash callback can enter during a canonical scan. */
    while (PyDict_Next(record, &position, &key, &value))
        if (!PyUnicode_CheckExact(key)) return 0;
    for (i = 0; i < count; ++i)
        if (!number(PyDict_GetItem(record, PyTuple_GetItem(keys, i)), out+i)
                || out[i] >= (1ULL << 48)) return 0;
    return 1;
}

static int queued_geometry(PyObject *record, PyObject *key, u64 sp, u64 *depth) {
    PyObject *value = PyDict_GetItem(record, key);
    if (!value) { *depth = 0; return sp == 0x3C2D0; }
    if (!number(value, depth) || *depth < 2 || *depth > 255 || (sp&3)) return 0;
    /* Source1 sibling SP -> the scalar handler SP, without reopening frames. */
    sp += 0x18;
    return sp >= 0x3BEFC+0x48 && sp+0x10+(*depth-1)*0x34 <= 0x3C2FC-4;
}

API int ot756_queued_history_validate(PyObject *history, PyObject *context, PyObject *keys) {
    static const char *record_keys[] = {"sequence", "write_sequence", "generation", "tcb", "sp",
        "first_ticks", "first_epoch", "retired_ticks", "retired_epoch", "low", "high"};
    static const char *program_keys[] = {"generation", "loaded", "prior_delta", "commit_frame",
        "commit_ticks", "commit_epoch", "duration_frames", "due_frame", "due_ticks",
        "arm_ticks", "arm_epoch", "node", "handle", "tcb", "sp", "source1_generation"};
    enum { R_SEQUENCE, R_WRITE, R_GENERATION, R_TCB, R_SP, R_FIRST_TICKS, R_FIRST_EPOCH,
           R_TICKS, R_EPOCH, R_LOW, R_HIGH, R_COUNT };
    enum { P_GENERATION, P_LOADED, P_DELTA, P_FRAME, P_TICKS, P_EPOCH, P_DURATION,
           P_DUE_FRAME, P_DUE_TICKS, P_ARM_TICKS, P_ARM_EPOCH, P_NODE, P_HANDLE,
           P_TCB, P_SP, P_SOURCE1, P_COUNT };
    enum { Q_WRITES, Q_READS, Q_GENERATION, Q_TICKS, Q_EPOCH, Q_ARM_TICKS,
           Q_ARM_EPOCH, Q_NUMERATOR, Q_DENOMINATOR, Q_COUNT };
    u64 c[Q_COUNT], r[R_COUNT], p[P_COUNT], previous_ticks = 0, previous_epoch = 0;
    u64 previous_generation = 0, previous_write = 0, sequence;
    Py_ssize_t i, count;
    PyObject *rkeys, *pkeys, *other;
    if (!PyTuple_CheckExact(history) || !tuple_numbers(context, Q_COUNT, c)
            || !PyTuple_CheckExact(keys) || PyTuple_Size(keys) != 3) return 0;
    rkeys = PyTuple_GetItem(keys, 0); pkeys = PyTuple_GetItem(keys, 1); other = PyTuple_GetItem(keys, 2);
    if (!PyTuple_CheckExact(rkeys) || PyTuple_Size(rkeys) != R_COUNT
            || !PyTuple_CheckExact(pkeys) || PyTuple_Size(pkeys) != P_COUNT
            || !PyTuple_CheckExact(other) || PyTuple_Size(other) != 5) return 0;
    for (i = 0; i < R_COUNT; ++i) if (!text(PyTuple_GetItem(rkeys, i), record_keys[i])) return 0;
    for (i = 0; i < P_COUNT; ++i) if (!text(PyTuple_GetItem(pkeys, i), program_keys[i])) return 0;
    if (!text(PyTuple_GetItem(other, 0), "operation") || !text(PyTuple_GetItem(other, 1), "program")
            || !text(PyTuple_GetItem(other, 2), "sampled_frame") || !text(PyTuple_GetItem(other, 3), "sampled_word")
            || !text(PyTuple_GetItem(other, 4), "irq_depth")) return 0;
    for (i = 0; i < Q_COUNT; ++i) if (c[i] >= (1ULL << 48)) return 0;
    if (!((c[Q_NUMERATOR] == 49152 && c[Q_DENOMINATOR] == 325)
            || (c[Q_NUMERATOR] == 1024 && c[Q_DENOMINATOR] == 1))) return 0;
    count = PyTuple_Size(history);
    if (count < 1 || count > 32 || c[Q_WRITES]+c[Q_READS] < (u64)count) return 0;
    sequence = c[Q_WRITES]+c[Q_READS]-(u64)count+1;
    for (i = 0; i < count; ++i, ++sequence) {
        PyObject *record = PyTuple_GetItem(history, i), *program;
        int writing;
        u64 sampled_frame = 0, sampled_word = 0, expected_frame, remaining, rdepth, pdepth;
        if (!queued_numbers(record, rkeys, R_COUNT, r)) return 0;
        writing = text(PyDict_GetItem(record, PyTuple_GetItem(other, 0)), "active-write");
        if (!writing && !text(PyDict_GetItem(record, PyTuple_GetItem(other, 0)), "active-read")) return 0;
        if (!queued_geometry(record, PyTuple_GetItem(other, 4), r[R_SP], &rdepth)
                || PyDict_Size(record) != R_COUNT+(writing ? 2 : 4)+(rdepth != 0)) return 0;
        if (!writing && (!number(PyDict_GetItem(record, PyTuple_GetItem(other, 2)), &sampled_frame)
                || !number(PyDict_GetItem(record, PyTuple_GetItem(other, 3)), &sampled_word)
                || sampled_frame >= (1ULL << 48) || sampled_word > 0x1FFFFFF)) return 0;
        program = PyDict_GetItem(record, PyTuple_GetItem(other, 1));
        if (!program || !queued_numbers(program, pkeys, P_COUNT, p)
                || !queued_geometry(program, PyTuple_GetItem(other, 4), p[P_SP], &pdepth)
                || PyDict_Size(program) != P_COUNT+(pdepth != 0)) return 0;
        if (r[R_SEQUENCE] != sequence || !r[R_WRITE] || r[R_WRITE] > c[Q_WRITES]
                || !r[R_GENERATION] || r[R_GENERATION] > c[Q_GENERATION]
                || r[R_TCB] < 0x1A3C || r[R_TCB] >= 0x26BC || (r[R_TCB]-0x1A3C)%0x40
                || !r[R_FIRST_EPOCH] || r[R_FIRST_EPOCH] > r[R_EPOCH] || r[R_EPOCH] > c[Q_EPOCH]
                || !r[R_FIRST_TICKS] || r[R_FIRST_TICKS] > r[R_TICKS] || r[R_TICKS] > c[Q_TICKS]
                || r[R_FIRST_EPOCH] > r[R_FIRST_TICKS] || r[R_EPOCH] > r[R_TICKS]
                || r[R_FIRST_TICKS] < c[Q_ARM_TICKS]
                || r[R_GENERATION] > (r[R_FIRST_TICKS]-c[Q_ARM_TICKS])*c[Q_DENOMINATOR]/c[Q_NUMERATOR]
                || !p[P_GENERATION] || p[P_GENERATION] > c[Q_WRITES]
                || p[P_LOADED] > 0x1FFFFFF || p[P_DELTA] > 0x2000000
                || p[P_LOADED] != (p[P_DELTA] ? p[P_DELTA]-1 : 0)
                || p[P_DURATION] != p[P_LOADED]+1 || p[P_DURATION] > 0x2000000
                || p[P_DUE_FRAME] != p[P_FRAME]+p[P_DURATION]
                || p[P_DUE_TICKS] != c[Q_ARM_TICKS]+(p[P_DUE_FRAME]*c[Q_NUMERATOR]+c[Q_DENOMINATOR]-1)/c[Q_DENOMINATOR]
                || p[P_ARM_TICKS] != c[Q_ARM_TICKS] || p[P_ARM_EPOCH] != c[Q_ARM_EPOCH]
                || !p[P_ARM_EPOCH] || p[P_ARM_EPOCH] > p[P_EPOCH] || p[P_EPOCH] > c[Q_EPOCH]
                || p[P_ARM_TICKS] > p[P_TICKS] || p[P_TICKS] > c[Q_TICKS] || p[P_EPOCH] > p[P_TICKS]
                || p[P_FRAME] != (p[P_TICKS]-p[P_ARM_TICKS])*c[Q_DENOMINATOR]/c[Q_NUMERATOR]
                || !p[P_SOURCE1] || p[P_SOURCE1] > p[P_FRAME]
                || p[P_TCB] < 0x1A3C || p[P_TCB] >= 0x26BC || (p[P_TCB]-0x1A3C)%0x40
                || p[P_NODE] < 0x58E8 || p[P_NODE] >= 0x5E48 || (p[P_NODE]-0x58E8)%0x20
                || p[P_HANDLE] > 0xFFFF || (p[P_HANDLE]&255) != (p[P_NODE]-0x58E8)/0x20
                || p[P_GENERATION] != r[R_WRITE]
                || (i && (r[R_FIRST_TICKS] < previous_ticks || r[R_FIRST_EPOCH] < previous_epoch
                    || r[R_GENERATION] < previous_generation || r[R_WRITE] != previous_write+writing))) return 0;
        if (writing) {
            if (r[R_LOW] != (p[P_LOADED]&0xFFFF) || r[R_HIGH] != p[P_LOADED] >> 16
                    || p[P_SOURCE1] != r[R_GENERATION] || p[P_TCB] != r[R_TCB] || p[P_SP] != r[R_SP] || pdepth != rdepth
                    || p[P_TICKS] != r[R_TICKS] || p[P_EPOCH] != r[R_EPOCH]) return 0;
        } else {
            expected_frame = (r[R_FIRST_TICKS]-p[P_ARM_TICKS])*c[Q_DENOMINATOR]/c[Q_NUMERATOR];
            if (sampled_frame != expected_frame || sampled_frame < p[P_FRAME]) return 0;
            remaining = p[P_DUE_FRAME] > sampled_frame ? p[P_DUE_FRAME]-sampled_frame-1 : 0;
            if (sampled_word != remaining || r[R_LOW] != (sampled_word&0xFFFF)
                    || r[R_HIGH] != sampled_word >> 16) return 0;
        }
        previous_ticks = r[R_TICKS]; previous_epoch = r[R_EPOCH];
        previous_generation = r[R_GENERATION]; previous_write = r[R_WRITE];
    }
    return 1;
}

/* PyType_GetDict is a public CPython API added in 3.12, outside our 3.11
 * limited-ABI import set. The GIL-held binding supplies its current runtime
 * address when available. It returns a new reference to a read-only namespace
 * dict; release that reference on every match/decline path.
 * No namespace pointer or successful comparison survives this call.
 */
typedef PyObject *(*type_dict_reader)(PyTypeObject *);

API int ot756_class_shapes_match(PyObject *classes, type_dict_reader get_dict) {
    Py_ssize_t i, count;
    if (!get_dict || !PyTuple_CheckExact(classes)) return 0;
    count = PyTuple_Size(classes);
    if (count < 1 || count > 128) return 0;
    for (i = 0; i < count; ++i) {
        PyObject *row = PyTuple_GetItem(classes, i), *cls, *shape, *current;
        PyObject *key, *value;
        Py_ssize_t length, j = 0, position = 0;
        int equal = 1;
        if (!PyTuple_CheckExact(row) || PyTuple_Size(row) != 2) return 0;
        cls = PyTuple_GetItem(row, 0);
        shape = PyTuple_GetItem(row, 1);
        /* A custom metaclass could change what vars(cls) means. Such owners
         * retain the original Python proof and its ordinary callbacks.
         */
        if (!PyType_CheckExact(cls) || !PyTuple_CheckExact(shape)) return 0;
        length = PyTuple_Size(shape);
        if (length < 0 || length > 4096) return 0;
        current = get_dict((PyTypeObject *)cls);
        if (!current || !PyDict_CheckExact(current) || PyDict_Size(current) != length) {
            Py_XDECREF(current);
            if (PyErr_Occurred()) PyErr_Clear();
            return 0;
        }
        /* Iterate the live dict without hashing, equality, attribute lookup
         * or descriptor execution. Changed order conservatively falls back;
         * the Python identity-map proof decides the final result.
         */
        while (PyDict_Next(current, &position, &key, &value)) {
            PyObject *expected;
            if (j >= length) { equal = 0; break; }
            expected = PyTuple_GetItem(shape, j++);
            if (!PyTuple_CheckExact(expected) || PyTuple_Size(expected) != 2
                    || !PyUnicode_CheckExact(PyTuple_GetItem(expected, 0))
                    || key != PyTuple_GetItem(expected, 0)
                    || value != PyTuple_GetItem(expected, 1)) { equal = 0; break; }
        }
        if (j != length) equal = 0;
        Py_DECREF(current);
        if (!equal) return 0;
    }
    return 1;
}

static int mro_matches(PyObject *type, PyObject *expected, PyObject *name) {
    PyObject *actual = PyObject_GetAttr(type, name);
    int match = actual == expected;
    if (!match && actual && PyTuple_CheckExact(actual) && PyTuple_CheckExact(expected)) {
        Py_ssize_t count = PyTuple_Size(expected), i;
        if (PyTuple_Size(actual) == count) {
            for (i = 0; i < count; ++i)
                if (PyTuple_GetItem(actual, i) != PyTuple_GetItem(expected, i)) break;
            match = i == count;
        }
    }
    Py_XDECREF(actual);
    return match;
}

/* The live class and inheritance proofs pin ordinary dictionaries and fields.
 * Check all live owner dictionaries in the same GIL-held call. A noncanonical
 * object or namespace declines to the original Python checks.
 */
API int ot756_ft17_owners_match(PyObject *machine, PyObject *view, PyObject *classes,
        PyObject *instances, PyObject *mro_name, type_dict_reader get_dict) {
    PyObject *dictionaries[16] = {0};
    Py_ssize_t i, count;
    int match = 0;
    if (!PyTuple_CheckExact(instances) || !text(mro_name, "__mro__")) return 0;
    count = PyTuple_Size(instances);
    if (count < 1 || count > 16 || !ot756_class_shapes_match(classes, get_dict)) return 0;
    for (i = 0; i < count; ++i) {
        PyObject *row = PyTuple_GetItem(instances, i), *owner, *field, *type, *methods;
        PyObject *selector, *key, *value;
        Py_ssize_t position = 0, j;
        long parent;
        if (!PyTuple_CheckExact(row) || PyTuple_Size(row) != 5) goto done;
        selector = PyTuple_GetItem(row, 0);
        if (!PyLong_CheckExact(selector)) goto done;
        parent = PyLong_AsLong(selector);
        field = PyTuple_GetItem(row, 1);
        type = PyTuple_GetItem(row, 2);
        methods = PyTuple_GetItem(row, 4);
        if (parent == -1 && field == Py_None) {
            owner = machine;
        } else if (parent == -2 && field == Py_None) {
            owner = view;
        } else if (parent >= 0 && parent < i && PyUnicode_CheckExact(field)) {
            owner = PyDict_GetItemWithError(dictionaries[parent], field);
        } else {
            goto done;
        }
        if (!owner || !PyType_CheckExact(type) || !Py_IS_TYPE(owner, (PyTypeObject *)type)
                || !mro_matches(type, PyTuple_GetItem(row, 3), mro_name)
                || !PyTuple_CheckExact(methods)) goto done;
        dictionaries[i] = PyObject_GenericGetDict(owner, NULL);
        if (!dictionaries[i] || !PyDict_CheckExact(dictionaries[i])) goto done;
        /* Foreign keys could invoke equality in a lookup. Detect them before
         * checking for method shadows or looking up an owner on a later row.
         */
        while (PyDict_Next(dictionaries[i], &position, &key, &value))
            if (!PyUnicode_CheckExact(key)) goto done;
        for (j = 0; j < PyTuple_Size(methods); ++j) {
            key = PyTuple_GetItem(methods, j);
            if (!PyUnicode_CheckExact(key) || PyDict_Contains(dictionaries[i], key) != 0)
                goto done;
        }
    }
    match = 1;
done:
    for (i = 0; i < count; ++i) Py_XDECREF(dictionaries[i]);
    if (PyErr_Occurred()) PyErr_Clear();
    return match;
}

API int ot756_clock_history_validate(PyObject *rows, PyObject *regions,
        PyObject *context, PyObject *copies, PyObject *keys) {
    u64 c[CONTEXT_COUNT], r[KEY_COUNT], previous_ticks = 0, previous_epoch = 0;
    Py_ssize_t count, i, j;
    ++calls;
    if (!PyTuple_CheckExact(rows) || !PyTuple_CheckExact(regions)
            || !PyTuple_CheckExact(copies) || !PyTuple_CheckExact(keys)
            || PyTuple_Size(keys) != KEY_COUNT
            || !tuple_numbers(context,CONTEXT_COUNT,c)) return 0;
    count = PyTuple_Size(rows);
    if (count < 1 || count > 32 || c[SERVICED] < (u64)count
            || PyTuple_Size(regions) > 128 || PyTuple_Size(copies) > 128
            || c[HANDLER_SP] > 0xFFFFFFFFULL || c[WORKSPACE_LOW] > 0xFFFFFFFFULL
            || c[DISPATCH_R8] < 4 || c[DISPATCH_R8] > 0xFFFFFFFFULL) return 0;
    for (j = 0; j < KEY_COUNT; ++j)
        if (!text(PyTuple_GetItem(keys,j),names[j])) return 0;
    for (i = 0; i < count; ++i) {
        PyObject *row = PyTuple_GetItem(rows,i), *key, *value, *kind;
        Py_ssize_t pos = 0, length;
        int nested;
        if (!PyDict_CheckExact(row)) return 0;
        length = PyDict_Size(row);
        if (length != 13 && length != 14) return 0;
        /* Reject foreign keys before hashing/lookups could invoke a custom
         * equality method. Exact strings and exact integers have no callbacks.
         */
        while (PyDict_Next(row,&pos,&key,&value))
            if (!PyUnicode_CheckExact(key)) return 0;
        kind = PyDict_GetItem(row,PyTuple_GetItem(keys,KIND));
        if (!text(kind,"task") && !text(kind,"bootstrap")) return 0;
        for (j = 0; j < KEY_COUNT; ++j) {
            if (j == KIND || j == DEPTH) continue;
            if (!number(PyDict_GetItem(row,PyTuple_GetItem(keys,j)),r+j)) return 0;
        }
        value = PyDict_GetItem(row,PyTuple_GetItem(keys,DEPTH));
        nested = value != NULL;
        if (length != 13+nested) return 0;
        if (nested) {
            if (!number(value,r+DEPTH) || r[DEPTH] < 2 || r[DEPTH] > 255
                    || r[SP]&3 || r[SP] < 0x48 || r[SP]-0x48 < c[WORKSPACE_LOW]
                    || r[SP] > c[DISPATCH_R8]-4
                    || 0x10+(r[DEPTH]-1)*0x34 > c[DISPATCH_R8]-4-r[SP]) return 0;
        } else if (r[SP] != c[HANDLER_SP]) return 0;
        if (r[GENERATION] != c[SERVICED]-(u64)count+(u64)i+1
                || r[TCB] < 0x1A3C || r[TCB] >= 0x26BC || (r[TCB]-0x1A3C)%0x40
                || !mapped(regions,copies,r[BASE],r[SIZE],c[LOW_END],c[MAIN_END])
                || r[INTERRUPTED] < r[BASE] || r[INTERRUPTED] > r[BASE]+r[SIZE]
                || 0x34 > r[BASE]+r[SIZE]-r[INTERRUPTED]
                || (text(kind,"bootstrap") && (r[BASE] != c[BOOT_BASE] || r[SIZE] != c[BOOT_SIZE]))
                || r[FIRST_TICKS] < c[FIRST_DUE] || r[FIRST_TICKS] >= r[RETIRED_TICKS]
                || r[RETIRED_TICKS] > c[LAST_TICKS]
                || r[FIRST_EPOCH] < c[ARM_EPOCH] || r[FIRST_EPOCH] >= r[RETIRED_EPOCH]
                || r[RETIRED_EPOCH] > c[LAST_EPOCH]
                || r[FIRST_EPOCH] > r[FIRST_TICKS] || r[RETIRED_EPOCH] > r[RETIRED_TICKS]
                || r[STATUS_FIRST] != 1 || r[STATUS_FINAL] != 0x8000
                || (i && (r[FIRST_TICKS] < previous_ticks || r[FIRST_EPOCH] < previous_epoch))) return 0;
        previous_ticks = r[RETIRED_TICKS]; previous_epoch = r[RETIRED_EPOCH];
    }
    ++accepted;
    return 1;
}
