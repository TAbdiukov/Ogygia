"""Look up preloaded JBlend methods or list their bytecode bodies."""

import argparse
from dataclasses import dataclass
from pathlib import Path
from struct import Struct, unpack
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from ot756.firmware import load_ot756
from ot756.flash import BASE as NOR_BASE, FACTORY_START, VOLUME_END
from ot756.resources import ResourceImage, ResourceMapping


# The JBlend loader copies raw [0xFF0040, 0xFF731C) into RAM (descriptor 3 at
# 0x03B12D78). Read its initial bytes from the firmware using guest pointers.
MAPPINGS = (
    ResourceMapping(VOLUME_END - NOR_BASE, VOLUME_END, FACTORY_START - VOLUME_END, 'JBlend NOR'),
    ResourceMapping(0xFF0040, 0x0329BC18, 0x72DC, 'JBlend initialized RAM'),
)
INTERN_TABLE = 0x0329C0E4
CLASS_TABLE = 0x032A27AC
METHOD = Struct('<HHI8xH2xII4x')
NATIVE = 0x0100
ABSTRACT = 0x0400
PRIMITIVE_TYPES = 'BCDFIJSZV'


@dataclass(frozen=True)
class Method:
    class_name: str
    name: str
    signature: str
    target: int
    length: int
    flags: int


def word(image, address):
    return unpack('<I', image.read(address, 4))[0]


def table_entries(image, table_slot, next_offset):
    table = word(image, table_slot)
    bucket_count, entry_count = unpack('<II', image.read(table, 8))
    heads = unpack(f'<{bucket_count}I', image.read(table + 8, 4 * bucket_count))
    seen = set()
    for entry in heads:
        while entry:
            if entry in seen or len(seen) == entry_count:
                raise ValueError(f'Invalid JBlend table links at 0x{table:08X}')
            seen.add(entry)
            yield entry
            entry = word(image, entry + next_offset)
    if len(seen) != entry_count:
        raise ValueError(f'JBlend table count differs at 0x{table:08X}')


def decode_signature(encoded, class_names):
    # Mirrors the compact descriptor expander at 0x02F24EF8. The first byte
    # counts arguments. Types follow, ending with the return type.
    data = iter(encoded)
    types = []
    try:
        count = next(data)
        for _ in range(count + 1):
            first = next(data)
            if chr(first) in PRIMITIVE_TYPES:
                types.append(chr(first))
                continue
            if first == ord('L'):
                first = next(data)
            key = (first << 8) | next(data)
            dimensions, element = key >> 13, key & 0x1FFF
            descriptor = chr(element) if element < 0x100 else f'L{class_names[element]};'
            types.append('[' * dimensions + descriptor)
    except (KeyError, StopIteration) as error:
        raise ValueError('Invalid JBlend method signature') from error
    if next(data, None) is not None:
        raise ValueError('Trailing bytes in JBlend method signature')
    return f"({''.join(types[:-1])}){types[-1]}"


def find_methods(image, class_name, method_name, *, bytecode_only=False):
    interned = {}
    for address in table_entries(image, INTERN_TABLE, 0):
        _, length, key = unpack('<IHH', image.read(address, 8))
        interned[key] = image.read(address + 8, length)

    class_names = {}
    class_addresses = {}
    for address in table_entries(image, CLASS_TABLE, 0x10):
        package, simple = unpack('<II', image.read(address + 8, 8))
        parts = []
        for name_address in (package, simple):
            if name_address:
                key = unpack('<H', image.read(name_address + 6, 2))[0]
                parts.append(interned[key].decode('utf-8'))
        name = '/'.join(parts)
        type_key = unpack('<H', image.read(address + 0x16, 2))[0]
        class_names[type_key] = name
        class_addresses[name] = address

    if class_name is not None and class_name not in class_addresses:
        raise ValueError(f'Preloaded JBlend class {class_name!r} was not found')
    selected_classes = sorted(class_addresses) if class_name is None else (class_name,)
    requested_name = None if method_name is None else method_name.encode('utf-8')
    for name in selected_classes:
        class_address = class_addresses[name]
        table = word(image, class_address + 0x24)
        if not table:
            continue
        count = word(image, table)
        records = image.read(table + 4, count * METHOD.size)
        for name_key, signature_key, target, length, flags, owner in METHOD.iter_unpack(records):
            if owner != class_address:
                raise ValueError(f'Unexpected class owner in method table at 0x{table:08X}')
            if bytecode_only and flags & (NATIVE | ABSTRACT):
                continue
            method = interned[name_key]
            if requested_name is not None and method != requested_name:
                continue
            signature = decode_signature(interned[signature_key], class_names)
            if flags & NATIVE:
                if not target & 1:
                    raise ValueError(f'Expected a Thumb pointer for {method_name}{signature}')
                image.raw_offset(target & ~1, 2)
            elif not flags & ABSTRACT:
                image.raw_offset(target, length)
            yield Method(name, method.decode('utf-8'), signature, target, length, flags)


def print_lookup(class_name, method_name, methods):
    print(f'{class_name}.{method_name}')
    print('Signature\tAddress\tImplementation')
    for method in methods:
        if method.flags & NATIVE:
            address = f'0x{method.target & ~1:08X}'
            implementation = f'native Thumb (pointer 0x{method.target:08X})'
        elif method.flags & ABSTRACT:
            address, implementation = '-', 'abstract (no implementation)'
        else:
            address, implementation = f'0x{method.target:08X}', 'JBlend bytecode'
        print(f'{method.signature}\t{address}\t{implementation}')


def print_bytecodes(image, methods, show_bytes):
    header = 'Class\tMethod\tSignature\tAddress\tLength'
    print(header + '\tBytes' if show_bytes else header)
    for method in methods:
        row = (f'{method.class_name}\t{method.name}\t{method.signature}\t'
               f'0x{method.target:08X}\t{method.length}')
        if show_bytes:
            row += '\t' + image.read(method.target, method.length).hex(' ')
        print(row)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path, help='supported external 16 MiB image')
    parser.add_argument('java_class', nargs='?', help='binary class name, with dots or slashes')
    parser.add_argument('method', nargs='?', help='exact method name, for example getProperty or <init>')
    parser.add_argument('--list-bytecodes', action='store_true',
                        help='list preloaded methods with bytecode bodies, with optional class and method filters')
    parser.add_argument('--show-bytes', action='store_true', help='include raw hex bytes in --list-bytecodes output')
    args = parser.parse_intermixed_args(argv)
    if args.show_bytes and not args.list_bytecodes:
        parser.error('--show-bytes requires --list-bytecodes')
    if not args.list_bytecodes and (args.java_class is None or args.method is None):
        parser.error('java_class and method are required for a named lookup')
    class_name = None if args.java_class is None else args.java_class.replace('.', '/')
    try:
        firmware = load_ot756(args.firmware)
        image = ResourceImage(firmware.data, MAPPINGS)
        methods = list(find_methods(image, class_name, args.method, bytecode_only=args.list_bytecodes))
        if not methods:
            if args.list_bytecodes:
                raise ValueError('No preloaded bytecode bodies match the requested filters')
            raise ValueError(f'No method named {args.method!r} in {class_name}')
    except (OSError, ValueError) as error:
        print(f'OT-756 JBlend inspection failed: {error}', file=sys.stderr)
        return 1

    if args.list_bytecodes:
        print_bytecodes(image, methods, args.show_bytes)
    else:
        print_lookup(class_name, args.method, methods)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
