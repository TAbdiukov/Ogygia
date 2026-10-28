"""Observed libjpeg-v62 decompressor imports and native 32-bit ABI.

Only the virtual camera's immutable black JPEG catalog is decoded. These
entries are unavailable ROM imports, not recovered instructions.
"""
from types import MappingProxyType

POLICY = 'ot756-jpeg-blank-catalog-library-v1'
APIS = MappingProxyType({
    0x03C01820: (0x040076E4, 'create'),
    0x03C018A0: (0x04007D4C, 'destroy'),
    0x03C018C0: (0x04007ED0, 'finish'),
    0x03C01980: (0x04009930, 'header'),
    0x03C019A0: (0x04009B28, 'scanlines'),
    0x03C019E0: (0x04009EF0, 'start'),
})
IMPORT_CODE_SPAN = (0x03C01814, 0xC01814, 0x2C0)
NATIVE_MEMORY_INIT = 0x03B56F93
MEMORY_INIT_SPAN = (0x03B56F92, 0xB56F92, 0xCC)
STRUCT_SIZE, MEMORY_SIZE, SOURCE_SIZE = 460, 84, 40
# The firmware retains libjpeg's native allocator, source and destructor.
MEMORY_CALLBACKS = (0x03B567BD, 0x03B568CD, 0x03B5694D,
                    0x03B569D1, 0x03B57079, 0x03B570C9,
                    0x03B56A59, 0x03B56CC3, 0x03B56DC5,
                    0x03B56EC9, 0x03B57119)
SESSION_FIELDS = {'pointer', 'error', 'memory', 'source', 'phase',
                  'resolution', 'denominator', 'row'}
