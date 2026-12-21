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
