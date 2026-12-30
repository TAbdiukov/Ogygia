"""Original allocator registration with optional host memory."""
import json
from zipfile import ZipFile

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import java_heap, openwave_heap
from ot756.machine import COPY_RANGES, OT756Machine, ROM_BASE, ROM_SIZE
from ot756.profile import load_runtime_profile
from ot756.state import dispose
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa: F401


def execute_to(machine, entry, target, *args):
    def reached(uc, _pc, _width, _data):
        machine.pending = ('stop', 'allocator returned')
        uc.emu_stop()

    hook = machine.uc.hook_add(UC_HOOK_CODE, reached, begin=target, end=target)
    try:
        machine.uc.reg_write(UC_ARM_REG_CPSR, 0xD3)
        for register, value in enumerate(args):
            machine.cpu.set_reg(register, value)
        machine.cpu.set_reg(13, 0x53000)
        machine.cpu.set_reg(14, target | 1)
        machine.cpu.branch(entry | 1)
        assert machine.run(100, quantum=5000) == 'allocator returned'
    finally:
        machine.uc.hook_del(hook)


def register_and_use_arena(machine):
    heap = openwave_heap
    execute_to(machine, heap.MAIN_INIT, 0x03EBBA30, 0x032FC508, 614400)
    heap.validate(machine)
    assert not heap.owns_span(machine, heap.BASE, 12)
    assert machine.openwave_heap_used and machine.heap_requires_restart('large_openwave_heap')
    assert not machine.heap_requires_restart('large_java_heap')
    execute_to(machine, 0x03ECBA90, 0x03F03C46, 0x030AEEA4, 262144)
    heap.validate(machine)
    # This allocation exceeds both individual stock pools.
    execute_to(machine, 0x03ECB8D8, 0x03ECBF2C, 700000)
    assert machine.cpu.reg(0) == heap.BASE
    assert heap.owns_span(machine, heap.BASE + heap.BLOCK_HEADER, 700000)
    heap.validate(machine)


@pytest.mark.parametrize('fast_nor', (False, True))
@pytest.mark.parametrize('larger_java', (False, True))
def test_native_openwave_registration_with_other_hacks(firmware, tmp_path, fast_nor, larger_java):
    profile = load_runtime_profile(large_openwave_heap=True, fast_nor=fast_nor,
                                   large_java_heap=larger_java)
    machine = OT756Machine(firmware, profile, output=tmp_path, fresh=True)
    try:
        archive = tmp_path / 'before-browser.ppst'
        save_state(machine, archive)
        restored = load_state(machine, archive)
        try:
            assert not openwave_heap.owns_span(restored, openwave_heap.BASE, 12)
            assert not restored.heap_requires_restart('large_openwave_heap')
            restored.set_large_openwave_heap(False)
            assert openwave_heap.REGION not in restored.memory.descriptors
            restored.set_large_openwave_heap(True)
            assert openwave_heap.REGION in restored.memory.descriptors
            assert (java_heap.REGION in restored.memory.descriptors) is larger_java
            assert restored.profile.fast_nor is fast_nor
            assert java_heap.END == ROM_BASE and ROM_BASE + ROM_SIZE == openwave_heap.BASE
            # Controlled native-call entry with the verified scatter bytes.
            restored.remap()
            for destination, source, size in COPY_RANGES:
                restored.memory.write_code(destination, restored.firmware.data[source:source + size])
            register_and_use_arena(restored)
            register_and_use_arena(restored)  # A new native heap retires the old one.
            used = tmp_path / 'browser-active.ppst'
            save_state(restored, used)
            loaded = load_state(restored, used)
            try:
                openwave_heap.validate(loaded)
                assert openwave_heap.owns_span(loaded, openwave_heap.BASE, 12)
                assert loaded.heap_requires_restart('large_openwave_heap')
                with pytest.raises(ValueError, match='Reboot'):
                    loaded.set_large_openwave_heap(False)
            finally:
                dispose(loaded)
        finally:
            dispose(restored)
    finally:
        dispose(machine)


def test_older_archives_require_a_reboot_before_heap_changes(firmware, tmp_path):
    machine = OT756Machine(firmware, output=tmp_path, fresh=True)
    try:
        archive = tmp_path / 'tracked.ppst'
        legacy = tmp_path / 'legacy.ppst'
        save_state(machine, archive)
        with ZipFile(archive) as original, ZipFile(legacy, 'w') as older:
            manifest = json.loads(original.read('manifest.json'))
            graph = manifest['graph']
            fields = graph['nodes'][graph['root']['ref']]['attrs']
            fields.pop('java_heap_used')
            fields.pop('openwave_heap_used')
            older.writestr('manifest.json', json.dumps(manifest))
            for name in manifest['blobs']:
                older.writestr(name, original.read(name))
        restored = load_state(machine, legacy)
        try:
            assert restored.heap_requires_restart('large_java_heap')
            assert restored.heap_requires_restart('large_openwave_heap')
        finally:
            dispose(restored)
    finally:
        dispose(machine)
