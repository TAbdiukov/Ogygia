/* Prototype: reject aligned reads before the Python/ctypes boundary.
 * Unicorn uc_cb_hookmem_t ABI. No guest instruction or memory is modified.
 * The opaque context is the retained, exception-guarded Unicorn callback.
 * No C runtime or Python API dependency.
 */
typedef unsigned __int64 u64;
typedef __int64 i64;
typedef void (*memory_callback)(void *, int, u64, int, i64, void *);

__declspec(dllexport) void w5200_alignment_filter(
    void *uc, int access, u64 address, int size, i64 value, void *context)
{
    if (size > 1 && address % (unsigned int)size != 0)
        ((memory_callback)context)(uc, access, address, size, value, (void *)0);
}

__declspec(dllexport) unsigned int w5200_alignment_abi(void)
{
    return 1;
}
