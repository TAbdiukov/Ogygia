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
