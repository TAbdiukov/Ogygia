/* Optional CPython stable-ABI replay of already accepted OT715 LCD bytes.
 * This is the existing write-only host observer, not guest execution or a
 * replacement renderer. Original guest instructions and native acceptance
 * proofs remain outside this companion. Build against Python's 3.11 ABI. */
#define Py_LIMITED_API 0x030B0000
#include <Python.h>

typedef unsigned long long u64;
#define API __declspec(dllexport)
#define DATA_PORT 0x02880000UL
#define PANEL 0x03CF13A8UL
#define MAX_ROWS 256
#define MAX_COUNTER ((~(u64)0)-256)

API unsigned int ot715_lcd_observer_abi(void) { return 2; }

static int invalid(const char *message) {
    PyErr_SetString(PyExc_ValueError, message);
    return -1;
}
static int integer(PyObject *value, u64 *result) {
    if (!value || !PyLong_Check(value)) return invalid("LCD replay requires integer state");
    *result = PyLong_AsUnsignedLongLong(value);
    return PyErr_Occurred() ? -1 : 0;
}
static int attr_integer(PyObject *object, const char *name, u64 *result) {
    PyObject *value = PyObject_GetAttrString(object, name);
    int error;
    if (!value) return -1;
    error = integer(value, result);
    Py_DECREF(value);
    return error;
}
static int set_integer(PyObject *object, const char *name, u64 value) {
    PyObject *number = PyLong_FromUnsignedLongLong(value);
    int error;
    if (!number) return -1;
    error = PyObject_SetAttrString(object, name, number);
    Py_DECREF(number);
    return error;
}
static int dict_number(PyObject *dict, PyObject *key, u64 value) {
    PyObject *number = PyLong_FromUnsignedLongLong(value);
    int error;
    if (!number) return -1;
    error = PyDict_SetItem(dict, key, number);
    Py_DECREF(number);
    return error;
}
static int call_one(PyObject *callable, PyObject *value) {
    PyObject *result = PyObject_CallFunctionObjArgs(callable, value, NULL);
    if (!result) return -1;
    Py_DECREF(result);
    return 0;
}
static int trace_row(PyObject *trace, PyObject *args, PyObject *row) {
    PyObject *result = PyObject_Call(trace, args, row);
    if (!result) return -1;
    Py_DECREF(result);
    return 0;
}

typedef struct filtered_trace {
    PyObject *dict, *append, *counts, *suppressed;
    PyObject *seq_key, *category_key, *event_key;
    PyObject *sample_key, *byte_key, *suppressed_key;
    PyObject *one, *zero, *hundred, *ten_thousand;
} filtered_trace;

static void filtered_trace_clear(filtered_trace *state) {
    Py_XDECREF(state->dict); Py_XDECREF(state->append);
    Py_XDECREF(state->counts); Py_XDECREF(state->suppressed);
    Py_XDECREF(state->seq_key); Py_XDECREF(state->category_key); Py_XDECREF(state->event_key);
    Py_XDECREF(state->sample_key); Py_XDECREF(state->byte_key); Py_XDECREF(state->suppressed_key);
    Py_XDECREF(state->one); Py_XDECREF(state->zero); Py_XDECREF(state->hundred);
    Py_XDECREF(state->ten_thousand);
}

static int plain_value(PyObject *value) {
    return value == Py_None || value == Py_True || value == Py_False
        || PyLong_CheckExact(value) || PyUnicode_CheckExact(value) || PyBytes_CheckExact(value)
        || PyFloat_CheckExact(value);
}

static int plain_counter(PyObject *counter, int string_keys) {
    PyObject *key, *value, *part;
    Py_ssize_t position = 0, index;
    while (PyDict_Next(counter, &position, &key, &value)) {
        if (!PyLong_CheckExact(value)) return 0;
        if (string_keys) {
            if (!PyUnicode_CheckExact(key)) return 0;
        } else {
            if (!PyTuple_CheckExact(key) || PyTuple_Size(key) != 5) return 0;
            for (index = 0; index < 5; ++index) {
                part = PyTuple_GetItem(key, index);
                if (part != Py_None && !PyLong_CheckExact(part) && !PyUnicode_CheckExact(part)) return 0;
            }
        }
    }
    return 1;
}

/* A deque eviction must not enter injected Python destructors that can alter
 * the canonical trace between append and counting. Complex prior diagnostics
 * retain the original callable until they leave the bounded recent deque. */
static int plain_recent(PyObject *recent) {
    PyObject *items = PySequence_List(recent), *row, *key, *value;
    Py_ssize_t index, position;
    int valid = 0;
    if (!items) return 0;
    for (index = 0; index < PyList_Size(items); ++index) {
        row = PyList_GetItem(items, index);
        if (!PyDict_CheckExact(row)) goto done;
        position = 0;
        while (PyDict_Next(row, &position, &key, &value))
            if (!PyUnicode_CheckExact(key) || !plain_value(value)) goto done;
    }
    valid = 1;
done:
    Py_DECREF(items);
    return valid;
}

static int exact_named_type(PyObject *value, const char *module_name, const char *type_name) {
    PyObject *module = PyImport_ImportModule(module_name), *expected = NULL, *actual = NULL;
    int valid = 0;
    if (module) expected = PyObject_GetAttrString(module, type_name);
    if (expected) actual = PyObject_Type(value);
    if (actual) valid = actual == expected;
    Py_XDECREF(module); Py_XDECREF(expected); Py_XDECREF(actual);
    return valid;
}

static int filtered_trace_init(filtered_trace *state, PyObject *trace, PyObject *bus,
                               PyObject *rows, PyObject *time_unit) {
    PyObject *recent = NULL, *categories = NULL, *seq = NULL, *item, *iterator = NULL;
    PyObject *actual_trace = NULL, *bus_recent = NULL;
    Py_ssize_t index, field, count;
    int valid = 0;
    if (!PyUnicode_CheckExact(time_unit) || !exact_named_type(trace, "phoneemu.trace", "Trace")) goto done;
    actual_trace = PyObject_GetAttrString(bus, "trace");
    if (actual_trace != trace) goto done;
    bus_recent = PyObject_GetAttrString(bus, "recent");
    if (!bus_recent || !exact_named_type(bus_recent, "collections", "deque")
            || !plain_recent(bus_recent)) goto done;
    state->dict = PyObject_GetAttrString(trace, "__dict__");
    recent = PyObject_GetAttrString(trace, "recent");
    categories = PyObject_GetAttrString(trace, "categories");
    state->counts = PyObject_GetAttrString(trace, "counts");
    state->suppressed = PyObject_GetAttrString(trace, "suppressed");
    seq = PyObject_GetAttrString(trace, "seq");
    if (!state->dict || !recent || !categories || !state->counts || !state->suppressed || !seq
            || !PyDict_CheckExact(state->dict) || !PyLong_CheckExact(seq)
            || !exact_named_type(recent, "collections", "deque")
            || !exact_named_type(state->counts, "collections", "Counter")
            || !exact_named_type(state->suppressed, "collections", "Counter")
            || !PySet_CheckExact(categories) || !plain_counter(state->counts, 0)
            || !plain_counter(state->suppressed, 1) || !plain_recent(recent)) goto done;
    iterator = PyObject_GetIter(categories);
    if (!iterator) goto done;
    while ((item = PyIter_Next(iterator))) {
        valid = PyUnicode_CheckExact(item)
            && PyUnicode_CompareWithASCIIString(item, "lcd") != 0
            && PyUnicode_CompareWithASCIIString(item, "lcd_bytes") != 0;
        Py_DECREF(item);
        if (!valid) goto done;
    }
    if (PyErr_Occurred()) goto done;
    valid = 0;
    count = PyList_CheckExact(rows) ? PyList_Size(rows) : PyTuple_CheckExact(rows) ? PyTuple_Size(rows) : -1;
    if (count < 0 || count > MAX_ROWS) goto done;
    for (index = 0; index < count; ++index) {
        item = PyList_CheckExact(rows) ? PyList_GetItem(rows, index) : PyTuple_GetItem(rows, index);
        if (!PyTuple_CheckExact(item) || PyTuple_Size(item) != 6) goto done;
        for (field = 0; field < 6; ++field)
            if (!PyLong_CheckExact(PyTuple_GetItem(item, field))) goto done;
    }
    state->append = PyObject_GetAttrString(recent, "append");
    state->seq_key = PyUnicode_FromString("seq");
    state->category_key = PyUnicode_FromString("category");
    state->event_key = PyUnicode_FromString("event");
    state->sample_key = Py_BuildValue("(ssOkO)", "lcd", "port_write_sample", Py_None, DATA_PORT, Py_None);
    state->byte_key = Py_BuildValue("(ssOkO)", "lcd_bytes", "port_write", Py_None, DATA_PORT, Py_None);
    state->one = PyLong_FromLong(1); state->zero = PyLong_FromLong(0);
    state->hundred = PyLong_FromLong(100); state->ten_thousand = PyLong_FromLong(10000);
    if (!state->append || !state->seq_key || !state->category_key || !state->event_key
            || !state->sample_key || !state->byte_key || !state->one || !state->zero
            || !state->hundred || !state->ten_thousand) goto done;
    state->suppressed_key = PyObject_Str(state->byte_key);
    if (!state->suppressed_key) goto done;
    valid = 1;
done:
    Py_XDECREF(recent); Py_XDECREF(categories); Py_XDECREF(seq); Py_XDECREF(iterator);
    Py_XDECREF(actual_trace); Py_XDECREF(bus_recent);
    if (PyErr_Occurred()) { PyErr_Clear(); valid = 0; }
    return valid;
}

static int filtered_trace_row(filtered_trace *state, PyObject *args, PyObject *fields, int sample) {
    PyObject *seq, *row = NULL, *count = NULL, *remainder = NULL, *suppressed = NULL;
    PyObject *key = sample ? state->sample_key : state->byte_key, *old;
    int allowed, result = -1;
    old = PyDict_GetItemWithError(state->dict, state->seq_key);
    if (!old) {
        if (!PyErr_Occurred()) PyErr_SetString(PyExc_AttributeError, "Trace has no seq attribute");
        return -1;
    }
    seq = PyNumber_Add(old, state->one);
    if (!seq || PyDict_SetItem(state->dict, state->seq_key, seq)) goto done;
    row = PyDict_New();
    if (!row || PyDict_SetItem(row, state->seq_key, seq)
            || PyDict_SetItem(row, state->category_key, PyTuple_GetItem(args, 0))
            || PyDict_SetItem(row, state->event_key, PyTuple_GetItem(args, 1))
            || PyDict_Update(row, fields) || call_one(state->append, row)) goto done;
    old = PyDict_GetItemWithError(state->counts, key);
    if (!old && PyErr_Occurred()) goto done;
    count = PyNumber_Add(old ? old : state->zero, state->one);
    if (!count || PyDict_SetItem(state->counts, key, count)) goto done;
    allowed = sample ? 1 : PyObject_RichCompareBool(count, state->hundred, Py_LE);
    if (allowed < 0) goto done;
    if (!allowed) {
        remainder = PyNumber_Remainder(count, state->ten_thousand);
        if (!remainder) goto done;
        allowed = PyObject_RichCompareBool(remainder, state->zero, Py_EQ);
        if (allowed < 0) goto done;
    }
    if (!allowed) {
        old = PyDict_GetItemWithError(state->suppressed, state->suppressed_key);
        if (!old && PyErr_Occurred()) goto done;
        suppressed = PyNumber_Add(old ? old : state->zero, state->one);
        if (!suppressed || PyDict_SetItem(state->suppressed, state->suppressed_key, suppressed)) goto done;
    }
    result = 0;
done:
    Py_XDECREF(seq); Py_XDECREF(row); Py_XDECREF(count);
    Py_XDECREF(remainder); Py_XDECREF(suppressed);
    return result;
}

static Py_ssize_t replay(PyObject *bus, PyObject *rows, PyObject *time_unit, filtered_trace *filtered) {
    static const char *names[] = {"address", "width", "value", "port", "sequence",
        "port_count", "pc", "state", "mode", "emulated_time", "time_unit"};
    PyObject *keys[11] = {0};
    static const char *attribute_names[] = {"writes", "data_writes", "data_bytes",
        "gram_writes", "lcd_writes", "cursor", "dirty"};
    PyObject *attribute_keys[7] = {0};
    PyObject *bus_dict = NULL, *display_dict = NULL;
    PyObject *display = NULL, *partial = NULL, *gram = NULL, *raw = NULL;
    PyObject *pixels = NULL, *dirty_rows = NULL, *registers = NULL, *widths = NULL;
    PyObject *trace = NULL, *recent = NULL, *append = NULL, *digest = NULL, *update = NULL;
    PyObject *sample_args = NULL, *byte_args = NULL, *data = NULL, *thumb = NULL, *arm = NULL;
    PyObject *one = NULL, *row = NULL, *temporary = NULL, *address_key = NULL;
    PyObject *record, *value_object, *number, *selected, *source;
    u64 writes, data_writes, data_bytes, width_count, gram_writes, lcd_writes;
    u64 command, panel, cursor_value, mask, initial, address, pc, cpsr, byte, width, ticks, old;
    Py_ssize_t count, index;
    Py_ssize_t result = -1;
    unsigned int k;
    long cursor, partial_byte = -1, x, first_y, pixel_index, y, bit, offset, shift;
    unsigned int word, updated, old_byte, new_byte;
    unsigned char *packed;
    char encoded[9];
    int changed, visible, word_changed, dirty;
    count = PyList_Check(rows) ? PyList_Size(rows) : PyTuple_Check(rows) ? PyTuple_Size(rows) : -1;
    if (count < 0 || count > MAX_ROWS || !PyUnicode_Check(time_unit)) {
        invalid("LCD replay requires at most 256 captured rows and a time-unit string");
        goto error;
    }
#define GET(target, object, name) do { target = PyObject_GetAttrString(object, name); if (!target) goto error; } while (0)
#define ATTR(object, name, target) do { if (attr_integer(object, name, &target)) goto error; } while (0)
#define REQUIRE(condition, message) do { if (!(condition)) { invalid(message); goto error; } } while (0)
    GET(display, bus, "display"); GET(partial, bus, "_partial"); GET(gram, bus, "gram");
    GET(bus_dict, bus, "__dict__"); GET(display_dict, display, "__dict__");
    REQUIRE(PyDict_Check(bus_dict) && PyDict_Check(display_dict), "LCD replay requires ordinary object storage");
    GET(registers, bus, "registers"); GET(widths, bus, "widths");
    GET(raw, display, "lcd_raw"); GET(pixels, display, "lcd_written_pixels");
    GET(dirty_rows, display, "dirty_rows"); GET(temporary, display, "source");
    REQUIRE(PyUnicode_Check(temporary) && PyUnicode_CompareWithASCIIString(temporary, "lcd_gram") == 0,
            "LCD replay requires the established GRAM display");
    Py_CLEAR(temporary);
    GET(temporary, display, "dirty");
    REQUIRE(PyBool_Check(temporary), "LCD replay requires a canonical dirty flag");
    dirty = temporary == Py_True;
    Py_CLEAR(temporary);
    REQUIRE(PyDict_Check(partial) && PyDict_Check(gram) && PyDict_Check(registers) && PyDict_Check(widths)
            && PyByteArray_Check(raw) && PyByteArray_Size(raw) == 3750
            && PySet_Check(pixels) && PySet_Check(dirty_rows), "LCD replay state has unsupported containers");
    ATTR(bus, "command", command); ATTR(bus, "_panel", panel); ATTR(bus, "cursor", cursor_value);
    REQUIRE(command == 0x12 && panel == PANEL && cursor_value <= 0xFFFFFFFFUL
            && (cursor_value >> 5) < 100 && (cursor_value & 31) <= 18,
            "LCD replay lacks a valid selected command/cursor");
    cursor = (long)cursor_value;
    number = PyLong_FromLong(5);
    if (!number) goto error;
    source = PyDict_GetItemWithError(registers, number);
    Py_DECREF(number);
    if (integer(source, &initial)) goto error;
    REQUIRE(initial == 4, "LCD replay requires established GRAM cursor mode");
    number = PyLong_FromLong(0x10);
    if (!number) goto error;
    source = PyDict_GetItemWithError(registers, number);
    Py_DECREF(number);
    if (integer(source, &mask)) goto error;
    REQUIRE(mask <= 0xFFFF, "LCD replay requires a 16-bit mask");
    REQUIRE(!PyDict_GetItemString(partial, "command"), "LCD replay interrupts a partial command");
    source = PyDict_GetItemString(partial, "data");
    if (source) {
        if (integer(source, &initial)) goto error;
        REQUIRE(initial <= 255, "LCD replay requires an original partial byte");
        partial_byte = (long)initial;
    }
    REQUIRE((count+(partial_byte >= 0))/2 <= (cursor >> 5)+1,
            "LCD replay exceeds its established GRAM row");
    /* Check complete rows and all future old values before mutating the sink. */
    for (index = 0; index < count; ++index) {
        record = PyList_Check(rows) ? PyList_GetItem(rows, index) : PyTuple_GetItem(rows, index);
        REQUIRE(record && PyTuple_Check(record) && PyTuple_Size(record) == 6,
                "LCD replay requires six-field captured tuples");
        if (integer(PyTuple_GetItem(record, 0), &address) || integer(PyTuple_GetItem(record, 1), &pc)
                || integer(PyTuple_GetItem(record, 2), &cpsr) || integer(PyTuple_GetItem(record, 3), &byte)
                || integer(PyTuple_GetItem(record, 4), &width) || integer(PyTuple_GetItem(record, 5), &ticks)) goto error;
        REQUIRE(address == DATA_PORT && pc <= 0xFFFFFFFFUL && cpsr <= 0xFFFFFFFFUL
                && byte <= 255 && width == 1, "LCD replay received an unaccepted byte store");
    }
    for (index = 0; index < (count+(partial_byte >= 0))/2; ++index) {
        number = PyLong_FromLong(cursor-32*(long)index);
        if (!number) goto error;
        source = PyDict_GetItemWithError(gram, number);
        Py_DECREF(number);
        if (source && (integer(source, &old) || old > 0xFFFF)) {
            if (!PyErr_Occurred()) invalid("LCD replay requires 16-bit GRAM words");
            goto error;
        }
    }
    ATTR(bus, "writes", writes); ATTR(bus, "data_writes", data_writes); ATTR(bus, "data_bytes", data_bytes);
    ATTR(bus, "gram_writes", gram_writes); ATTR(display, "lcd_writes", lcd_writes);
    one = PyLong_FromLong(1);
    if (!one || integer(PyDict_GetItemWithError(widths, one), &width_count)) goto error;
    REQUIRE(writes <= MAX_COUNTER && data_writes <= MAX_COUNTER && data_bytes <= MAX_COUNTER
            && width_count <= MAX_COUNTER && gram_writes <= MAX_COUNTER && lcd_writes <= MAX_COUNTER,
            "LCD replay counters exceed their bounded interval");
    GET(trace, bus, "trace"); GET(recent, bus, "recent"); GET(append, recent, "append");
    GET(digest, bus, "_stream_digest"); GET(update, digest, "update");
    sample_args = Py_BuildValue("(ss)", "lcd", "port_write_sample");
    byte_args = Py_BuildValue("(ss)", "lcd_bytes", "port_write");
    data = PyUnicode_FromString("data"); thumb = PyUnicode_FromString("Thumb"); arm = PyUnicode_FromString("ARM");
    if (!sample_args || !byte_args || !data || !thumb || !arm) goto error;
    for (k = 0; k < 11; ++k) { keys[k] = PyUnicode_FromString(names[k]); if (!keys[k]) goto error; }
    for (k = 0; k < 7; ++k) { attribute_keys[k] = PyUnicode_FromString(attribute_names[k]); if (!attribute_keys[k]) goto error; }
    packed = (unsigned char *)PyByteArray_AsString(raw);
    if (!packed) goto error;
    for (index = 0; index < count; ++index) {
        record = PyList_Check(rows) ? PyList_GetItem(rows, index) : PyTuple_GetItem(rows, index);
        value_object = PyTuple_GetItem(record, 3);
        byte = PyLong_AsUnsignedLongLong(value_object);
        cpsr = PyLong_AsUnsignedLongLong(PyTuple_GetItem(record, 2));
        ++writes; ++data_writes; ++data_bytes; ++width_count;
        if (dict_number(bus_dict, attribute_keys[0], writes) || dict_number(bus_dict, attribute_keys[1], data_writes)
                || dict_number(bus_dict, attribute_keys[2], data_bytes) || dict_number(widths, one, width_count)) goto error;
        row = PyDict_New();
        if (!row || PyDict_SetItem(row, keys[0], PyTuple_GetItem(record, 0))
                || PyDict_SetItem(row, keys[1], one) || PyDict_SetItem(row, keys[2], value_object)
                || PyDict_SetItem(row, keys[3], data)
                || PyDict_SetItem(row, keys[4], PyDict_GetItemWithError(bus_dict, attribute_keys[0]))
                || PyDict_SetItem(row, keys[5], PyDict_GetItemWithError(bus_dict, attribute_keys[1]))
                || PyDict_SetItem(row, keys[6], PyTuple_GetItem(record, 1))
                || PyDict_SetItem(row, keys[7], cpsr & 32 ? thumb : arm) || dict_number(row, keys[8], cpsr & 31)
                || PyDict_SetItem(row, keys[9], PyTuple_GetItem(record, 5)) || PyDict_SetItem(row, keys[10], time_unit)) goto error;
        if (call_one(append, row)) goto error;
        for (k = 0; k < 4; ++k) { encoded[k] = (char)(DATA_PORT >> (8*k)); encoded[5+k] = (char)(byte >> (8*k)); }
        encoded[4] = 1;
        temporary = PyBytes_FromStringAndSize(encoded, 9);
        if (!temporary || call_one(update, temporary)) goto error;
        Py_CLEAR(temporary);
        if ((data_writes <= 8 || !(data_writes & (data_writes-1)))
                && (filtered ? filtered_trace_row(filtered, sample_args, row, 1)
                             : trace_row(trace, sample_args, row))) goto error;
        if (filtered ? filtered_trace_row(filtered, byte_args, row, 0) : trace_row(trace, byte_args, row)) goto error;
        Py_CLEAR(row);
        if (partial_byte < 0) {
            if (PyDict_SetItemString(partial, "data", value_object)) goto error;
            partial_byte = (long)byte;
            continue;
        }
        word = (unsigned int)byte | ((unsigned int)partial_byte << 8);
        if (PyDict_DelItemString(partial, "data")) goto error;
        partial_byte = -1;
        address_key = PyLong_FromLong(cursor);
        if (!address_key) goto error;
        source = PyDict_GetItemWithError(gram, address_key);
        old = source ? PyLong_AsUnsignedLongLong(source) : 0;
        updated = (unsigned int)((old & mask) | (word & ~mask & 0xFFFF));
        if (dict_number(gram, address_key, updated) || dict_number(bus_dict, attribute_keys[3], ++gram_writes)) goto error;
        Py_CLEAR(address_key);
        x = 99-(cursor >> 5); first_y = (18-(cursor & 31))*8-2;
        changed = visible = 0;
        for (pixel_index = 0; pixel_index < 8; ++pixel_index) {
            y = first_y+pixel_index; bit = 2*(7-pixel_index);
            if (!(~mask & (3UL << bit)) || y < 0 || y >= 150) continue;
            visible = 1; offset = y*25+x/4; shift = 6-(x%4)*2;
            old_byte = packed[offset]; new_byte = (old_byte & ~(3U << shift)) | (((updated >> bit) & 3U) << shift);
            if (new_byte != old_byte) {
                packed[offset] = (unsigned char)new_byte; changed = 1;
                number = PyLong_FromLong(y);
                if (!number) goto error;
                word_changed = PySet_Add(dirty_rows, number);
                Py_DECREF(number);
                if (word_changed) goto error;
            }
            number = PyLong_FromLong(y*100+x);
            if (!number) goto error;
            word_changed = PySet_Add(pixels, number);
            Py_DECREF(number);
            if (word_changed) goto error;
        }
        if (dict_number(display_dict, attribute_keys[4], ++lcd_writes)) goto error;
        if (visible && changed && !dirty) {
            if (PyDict_SetItem(display_dict, attribute_keys[6], Py_True)) goto error;
            dirty = 1;
        }
        cursor -= 32;
        temporary = PyLong_FromLong(cursor);
        if (!temporary || PyDict_SetItem(bus_dict, attribute_keys[5], temporary)) goto error;
        Py_CLEAR(temporary);
    }
    result = count;
    goto done;
error:
    Py_CLEAR(temporary);
done:
    Py_XDECREF(row); Py_XDECREF(address_key);
    for (k = 0; k < 11; ++k) Py_XDECREF(keys[k]);
    for (k = 0; k < 7; ++k) Py_XDECREF(attribute_keys[k]);
    Py_XDECREF(bus_dict); Py_XDECREF(display_dict);
    Py_XDECREF(display); Py_XDECREF(partial); Py_XDECREF(gram); Py_XDECREF(raw);
    Py_XDECREF(pixels); Py_XDECREF(dirty_rows); Py_XDECREF(registers); Py_XDECREF(widths);
    Py_XDECREF(trace); Py_XDECREF(recent); Py_XDECREF(append); Py_XDECREF(digest); Py_XDECREF(update);
    Py_XDECREF(sample_args); Py_XDECREF(byte_args); Py_XDECREF(data); Py_XDECREF(thumb); Py_XDECREF(arm); Py_XDECREF(one);
    Py_XDECREF(temporary);
    return result;
}

/* ABI2's original three-argument entry remains unchanged for older loaders and
 * for every custom/detailed trace. The additional entry only avoids Python
 * call/kwargs overhead after proving that both event categories are filtered.
 * Sequence, recent rows, counts and suppression still match Trace.__call__. */
API Py_ssize_t ot715_lcd_observer_replay(PyObject *bus, PyObject *rows, PyObject *time_unit) {
    return replay(bus, rows, time_unit, NULL);
}
API Py_ssize_t ot715_lcd_observer_replay_filtered_trace(
    PyObject *bus, PyObject *rows, PyObject *time_unit, PyObject *trace)
{
    filtered_trace state = {0};
    Py_ssize_t result;
    if (!filtered_trace_init(&state, trace, bus, rows, time_unit)) {
        filtered_trace_clear(&state);
        return replay(bus, rows, time_unit, NULL);
    }
    result = replay(bus, rows, time_unit, &state);
    filtered_trace_clear(&state);
    return result;
}
