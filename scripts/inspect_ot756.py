"""Inspect the supported external image without executing it or importing C."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from ot756.firmware import VECTOR_OFFSET, VECTOR_TARGETS, load_ot756


def inspect(path):
    image = load_ot756(path)
    entries = []
    for index, name in enumerate(('reset', 'undefined', 'swi', 'prefetch_abort',
                                  'data_abort', 'reserved', 'irq', 'fiq')):
        slot = VECTOR_OFFSET + index * 4
        word = image.word(slot)
        literal_offset = slot + 8 + (word & 0xFFF)
        target = image.word(literal_offset)
        entries.append(dict(name=name, raw_offset=slot, container_relative_offset=None,
            decompiler_address=0x30000000+slot, reset_visible_address=index*4,
            runtime_copied_address=index*4, instruction_state='ARM',
            opcode=hex(word), literal_raw_offset=literal_offset, target=hex(target),
            validated=target == VECTOR_TARGETS[index]))
    return dict(firmware_sha256=image.sha256, size=len(image.data), format=image.format,
        evidence_kind='BINARY', native_execution=False, vectors=entries,
        address_records=address_records(),
        reset_mapping='virtual policy: raw C00000 page at low zero until guarded scatter store',
        physical_remap='UNKNOWN',
        key_table=dict(raw_offset=0xB86F88, drives=list(image.data[0xB86F88:0xB86F8D]),
            masks=list(image.data[0xB86F8D:0xB86F92]), logical=list(image.data[0xB86F92:0xB86FAB]),
            physical_labels='UNKNOWN'))


def address_records():
    from ot756.machine import COPY_RANGES, ROM_BASE, ROM_OFFSET, ROM_SIZE
    records = [dict(raw_file_range=[ROM_OFFSET, ROM_OFFSET+ROM_SIZE],
        container_relative_range=None, decompiler_range=[0x30800000, 0x31000000],
        runtime_range=[ROM_BASE, ROM_BASE+ROM_SIZE], instruction_state='ARM/Thumb by instruction',
        backing='hash-checked original image', permissions='rx', lifetime='session')]
    for destination, source, size in COPY_RANGES:
        records.append(dict(raw_file_range=[source, source+size], container_relative_range=None,
            decompiler_range=[0x30000000+source, 0x30000000+source+size],
            runtime_source_range=[0x03000000+source, 0x03000000+source+size],
            runtime_range=[destination, destination+size], instruction_state='ARM/Thumb/data by decoded consumer',
            backing='separate native-copied RAM', permissions='rwx', lifetime='after native scatter until reset'))
    records += [dict(raw_file_range=[0x7FC000, 0x800000], container_relative_range=None,
        decompiler_range=[0x307FC000, 0x30800000], runtime_range=[0x02FFC000, 0x03000000],
        instruction_state='data; executable helpers require separate native allocation/copy',
        backing='hash-checked calibration/algorithm records', permissions='r', lifetime='session')]
    return records


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware')
    args = parser.parse_args(argv)
    try:
        print(json.dumps(inspect(args.firmware), indent=2))
    except (ValueError, OSError) as error:
        parser.exit(1, str(error) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
