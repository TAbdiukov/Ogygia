"""Two owned resource fields in copied RAM; synthetic guards and native fragments."""
from copy import deepcopy
from dataclasses import replace
import json

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756.flash import BASE as NOR_BASE, NorFlash
from ot756.machine import OT756Machine
from ot756.profile import OT756Profile
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from test_ot756_rom_library import architectural_state, controlled_library, enter  # noqa: F401
from test_ot756_rom_library import assert_success_preserves_call_state
from test_ot756_machine import firmware  # noqa: F401


TABLE, STACK, CALLER = 0x033CB77E, 0x39EA0, 0x23BE0
DESCRIPTORS, OPEN_FLAG = 0x031635A0, 0x03163590
ROWS = ((0x311F, TABLE+2, 0x02FFDC50, 0x03C83A75),
        (0x3120, TABLE+6, 0x02FFDC52, 0x03C83A89))


def enter_data(machine, row=0, handle=11):
    """Explicit ownership metadata, not a native resource open or task entry."""
    selector, destination, source, outer_return = ROWS[row]
    site = enter(machine, 'copy8', destination=destination, source=source, count=2)
    for register, value in ((4, destination), (5, 0), (6, 2), (7, selector),
                            (13, STACK), (14, CALLER+5)):
        machine.cpu.set_reg(register, value)
    machine.write(STACK, bytes(0x30))
    for offset, value in ((0, selector), (4, 0x03C84519), (8, source),
                          (0x10, TABLE), (0x1C, outer_return), (0x20, destination),
                          (0x14, 0xDEADBEEF), (0x18, 0xAABBCCDD),
                          (0x2C, 0xA5A50000 | handle)):
        machine.w32(STACK+offset, value)
    descriptor = DESCRIPTORS+20*handle
    machine.write(OPEN_FLAG, b'\1')
    machine.write(descriptor, bytes(20))
    machine.write(descriptor, (0x31).to_bytes(2, 'little'))
    machine.w32(descriptor+4, 0x02FFDBC0)
    machine.w32(descriptor+8, 0x02FFDBC6)
    machine.write(descriptor+0x10, b'\1\0')
    machine.write(TABLE-2, bytes(range(0xA0, 0xAC)))
    return site, descriptor


def protected(machine, descriptor):
    return (architectural_state(machine), machine.read(TABLE-2, 12),
            machine.read(STACK, 0x30), machine.read(descriptor, 20),
            deepcopy(machine.rom_library.summary()), machine.flash.snapshot(),
            machine.device_transaction)


@pytest.mark.parametrize('row,handle', ((0, 0), (0, 11), (0, 49), (1, 0), (1, 11), (1, 49)))
def test_owned_two_byte_copy_changes_mutated_data_only_and_preserves_cpu_nor_and_neighbors(
        controlled_library, monkeypatch, row, handle):
    machine = controlled_library
    site, descriptor = enter_data(machine, row, handle)
    selector, destination, source, unused_return = ROWS[row]
    before = protected(machine, descriptor)
    bus_reads, span_reads = [], []
    original_read, original_span = machine.flash.read, machine.flash.read_array_bytes
    # Independent legacy byte-ARRAY oracle; sampling this idle source changes
    # neither bus time nor NOR state. The optimized import must use exactly2B.
    expected_source = bytes(original_read(source+i, 1) for i in range(2))
    def read(address, width):
        bus_reads.append((address, width))
        return original_read(address, width)
    def read_array_bytes(address, size):
        span_reads.append((address, size))
        assert (address, size) == (source, 2), 'resource read widened beyond its two owned bytes'
        data = original_span(address, size)
        assert type(data) is bytes and data == expected_source
        return data
    monkeypatch.setattr(machine.flash, 'read', read)
    monkeypatch.setattr(machine.flash, 'read_array_bytes', read_array_bytes)
    prepared = machine.rom_library.prepare(site, 2)
    assert not bus_reads and not span_reads and protected(machine, descriptor) == before
    machine.rom_library.apply(prepared)
    assert span_reads == [(source, 2)] and not bus_reads
    expected_cpu = deepcopy(before[0]); expected_cpu['shared'][0] = 0; expected_cpu['pc'] = CALLER+4
    expected_data = bytearray(before[1]); offset = destination-(TABLE-2)
    expected_data[offset:offset+2] = machine.firmware.data[source-0x02800000:source-0x02800000+2]
    assert architectural_state(machine) == expected_cpu
    assert machine.read(TABLE-2, 12) == expected_data and expected_data != before[1]
    assert machine.read(STACK, 0x30) == before[2] and machine.read(descriptor, 20) == before[3]
    assert machine.flash.snapshot() == before[5] and machine.device_transaction is None
    assert machine.rom_library.calls == 1 and machine.rom_library.bytes_written == 2
    assert machine.rom_library.history[-1] == dict(operation='copy8', destination=destination,
        source=source, count=2, size=2, caller=CALLER, return_address=CALLER+4, status=0)


@pytest.mark.parametrize('changed', ('caller', 'operation', 'count', 'selector', 'source',
    'destination', 'offset', 'destination-register', 'count-register', 'wrapper-selector',
    'wrapper-return', 'pointer-output', 'saved-offset', 'table-base', 'initializer-return',
    'destination-argument', 'handle', 'tag', 'reference', 'open-flag', 'data-base',
    'index-table', 'wide', 'low-code', 'getter-code', 'bridge-code', 'resource-veneer',
    'helper-code', 'initializer-code', 'initializer-literal', 'open-code', 'open-copy',
    'copied-veneer', 'mode', 'image', 'frame-resource-controller', 'frame-copied-data',
    'frame-bound', 'current-stack', 'foreign-mmio', 'nor-status', 'nor-phase',
    'nor-pending', 'nor-owner'))
def test_general_copied_data_abi_retires_resource_whitelists_and_retains_real_safety_guards(controlled_library, changed):
    machine = controlled_library
    site, descriptor = enter_data(machine)
    if changed == 'caller': machine.cpu.set_reg(14, 0x03B296DB)
    elif changed == 'operation':
        site = 0x10E9A; machine.cpu.branch(site | 1); machine.cpu.set_reg(3, 0x0400EC11)
    elif changed == 'count': machine.cpu.set_reg(2, 3)
    elif changed == 'selector': machine.cpu.set_reg(7, 0x3120)
    elif changed == 'source': machine.cpu.set_reg(1, 0x02FFDC51)
    elif changed == 'destination': machine.cpu.set_reg(0, TABLE)
    elif changed == 'offset': machine.cpu.set_reg(5, 1)
    elif changed == 'destination-register': machine.cpu.set_reg(4, TABLE)
    elif changed == 'count-register': machine.cpu.set_reg(6, 1)
    elif changed in ('wrapper-selector', 'wrapper-return', 'pointer-output', 'saved-offset',
                      'table-base', 'initializer-return', 'destination-argument', 'handle'):
        offset = {'wrapper-selector': 0, 'wrapper-return': 4, 'pointer-output': 8,
            'saved-offset': 0xC, 'table-base': 0x10, 'initializer-return': 0x1C,
            'destination-argument': 0x20, 'handle': 0x2C}[changed]
        machine.w32(STACK+offset, 50 if changed == 'handle' else machine.u32(STACK+offset)+1)
    elif changed in ('tag', 'reference', 'open-flag', 'data-base', 'index-table', 'wide'):
        if changed == 'tag': machine.write(descriptor, (0x32).to_bytes(2, 'little'))
        elif changed == 'reference': machine.write(descriptor+0x10, b'\0')
        elif changed == 'open-flag': machine.write(OPEN_FLAG, b'\0')
        elif changed == 'data-base': machine.w32(descriptor+4, 0x02FFDBC4)
        elif changed == 'index-table': machine.w32(descriptor+8, 0x02FFDBC8)
        else: machine.write(descriptor+0x11, b'\1')
    elif changed in ('low-code', 'getter-code', 'bridge-code', 'resource-veneer',
                    'helper-code', 'initializer-code', 'initializer-literal',
                    'open-code', 'open-copy', 'copied-veneer'):
        address = {'low-code': 0x23BD8, 'getter-code': 0x17258,
            'bridge-code': 0x03C8239C, 'resource-veneer': 0x03AEEEE0,
            'helper-code': 0x03C844E0, 'initializer-code': 0x03C837AC,
            'initializer-literal': 0x03C83B9C, 'open-code': 0x03B776CC,
            'open-copy': 0x170A4, 'copied-veneer': 0x10E8C}[changed]
        machine.memory.write_code(address, bytes([machine.read(address, 1)[0] ^ 1]))
    elif changed == 'mode': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x30)
    elif changed == 'image':
        raw = machine.firmware.data[:-1]+bytes([machine.firmware.data[-1] ^ 1])
        machine.firmware = replace(machine.firmware, data=raw, file_data=raw)
    elif changed == 'frame-resource-controller': machine.cpu.set_reg(13, OPEN_FLAG)
    elif changed == 'frame-copied-data': machine.cpu.set_reg(13, TABLE-2)
    elif changed == 'frame-bound': machine.cpu.set_reg(13, 0x5FFF0)
    elif changed == 'current-stack': machine.cpu.set_reg(13, TABLE+2)
    elif changed == 'foreign-mmio':
        machine.device_transaction = (machine.board.timers, 0x06009000, 0x06009002)
    elif changed == 'nor-status': machine.flash.write(0x02FFDC50, 2, 0x70)
    elif changed == 'nor-phase': machine.flash.write(0x02FFDC50, 2, 0x40)
    elif changed == 'nor-pending':
        machine.flash.read_only = False
        machine.flash.write(NOR_BASE, 2, 0x60); machine.flash.write(NOR_BASE, 2, 0xD0)
        machine.flash.write(NOR_BASE, 2, 0xFF)
        old = machine.flash.read(NOR_BASE+0x1000, 2)
        machine.flash.write(NOR_BASE+0x1000, 2, 0x40)
        machine.flash.write(NOR_BASE+0x1000, 2, old & 0xFFFE)
        machine.flash.write(NOR_BASE+0x1000, 2, 0xFF)
        assert machine.flash.pending is not None and machine.flash.mode == 'array'
    else: machine.rom_library.nor = NorFlash(machine.firmware.data)
    if changed=='mode':
        # User mode has a distinct SP/LR bank; supply an ordinary valid ABI.
        machine.cpu.set_reg(13,STACK);machine.cpu.set_reg(14,CALLER+5)
    before = protected(machine, descriptor)
    if changed in {'copied-veneer','image','foreign-mmio','nor-status','nor-phase','nor-pending','nor-owner'}:
        with pytest.raises(Trap):machine.rom_library.prepare(site,2)
        assert protected(machine,descriptor)==before
    else:
        destination,source,count=(machine.cpu.reg(i) for i in range(3))
        data=(bytes((source&255,))*count if changed=='operation'
              else machine.flash.read_array_bytes(source,count))
        expected=bytearray(before[1]);offset=destination-(TABLE-2)
        expected[offset:offset+count]=data
        assert_success_preserves_call_state(machine,site)
        assert machine.read(TABLE-2,len(expected))==bytes(expected)
        assert protected(machine,descriptor)[2:4]==before[2:4]
        assert protected(machine,descriptor)[5:]==before[5:]


def test_descriptor_auxiliary_bytes_and_preserved_outer_registers_are_not_resource_abi(controlled_library):
    machine = controlled_library
    site, descriptor = enter_data(machine)
    machine.write(descriptor+2, b'\xFE\xFC')
    machine.write(descriptor+0xC, b'AUX!')
    machine.write(descriptor+0x12, b'XX')
    machine.write(descriptor+0x10, b'\xFF')
    machine.w32(STACK+0x14, 0xFFFFFFFF); machine.w32(STACK+0x18, 0xDEADBEEF)
    machine.w32(STACK+0x2C, 0xBEEF000B)
    machine.rom_library.apply(machine.rom_library.prepare(site, 2))
    assert machine.read(TABLE+2, 2) == b'\x0F\0'
    assert machine.read(descriptor+0xC, 4) == b'AUX!'


@pytest.mark.parametrize('changed', ('reference', 'frame', 'nor-phase', 'foreign-mmio', 'source'))
def test_completion_rechecks_memory_and_transaction_safety_without_resource_leases(controlled_library, changed):
    machine = controlled_library
    site, descriptor = enter_data(machine)
    prepared = machine.rom_library.prepare(site, 2)
    if changed == 'reference': machine.write(descriptor+0x10, b'\0')
    elif changed == 'frame': machine.w32(STACK+0x1C, 0)
    elif changed == 'nor-phase': machine.flash.write(0x02FFDC50, 2, 0x40)
    elif changed == 'foreign-mmio': machine.device_transaction = (machine.flash, NOR_BASE, NOR_BASE+2)
    else: prepared['source'] += 2
    before = protected(machine, descriptor)
    if changed in ('nor-phase','foreign-mmio','source'):
        with pytest.raises(Trap):machine.rom_library.apply(prepared)
        assert protected(machine,descriptor)==before
    else:
        data=machine.flash.read_array_bytes(prepared['source'],prepared['size'])
        machine.rom_library.apply(prepared)
        assert machine.read(prepared['destination'],len(data))==data
        assert protected(machine,descriptor)[2:4]==before[2:4]
        assert protected(machine,descriptor)[5:]==before[5:]


def test_mutable_copied_data_and_retired_history_restore_without_expired_resource_or_frame_reads(controlled_library, tmp_path, monkeypatch):
    machine = controlled_library
    site, descriptor = enter_data(machine)
    before = protected(machine, descriptor)
    path = tmp_path/'before-copy.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored, descriptor) == before
    restored.rom_library.apply(restored.rom_library.prepare(site, 2))
    restored.write(STACK, b'R'*0x30)
    restored.write(descriptor, bytes(20))  # Explicit synthetic resource-close/reuse state.
    restored.write(TABLE+6, b'\xFE\xCA')
    retired = tmp_path/'retired-copy.ppst'; save_state(restored, retired)
    final = load_state(restored, retired)
    assert final.rom_library.summary() == restored.rom_library.summary()
    assert final.read(TABLE-2, 12) == restored.read(TABLE-2, 12)
    def forbidden(*args, **kwargs): pytest.fail('completed history reread expired resource/frame')
    with monkeypatch.context() as patch:
        patch.setattr(final, 'read', forbidden)
        final.rom_library.validate_state()
    reset = final.reset()
    assert reset.read(TABLE-2, 12) == bytes(12)  # Native reset/scatter has not run yet.
    assert not reset.flash.sectors and not reset.flash.path.exists()


def test_previous_memory_abi_rejects_before_constructing_live_replacement(controlled_library, tmp_path, monkeypatch):
    import ot756.rom_library as library_module
    import ot756.state as adapter
    machine = controlled_library
    site, descriptor = enter_data(machine)
    path = tmp_path/'v7.ppst'; save_state(machine, path)
    before = protected(machine, descriptor)
    def forbidden(*args, **kwargs): pytest.fail('foreign copied-data policy constructed replacement')
    monkeypatch.setattr(adapter, 'construct', forbidden)
    monkeypatch.setattr(library_module, 'POLICY', 'ot756-memory-imports-thumb-status-nor-array-pairtable-sha-tail-v6')
    with pytest.raises(ValueError, match='configuration'): load_state(machine, path)
    after = protected(machine, descriptor)
    assert after[:4] == before[:4] and after[5:] == before[5:]


def until(machine, address, label):
    def boundary(uc, pc, width, data):
        machine.pending = ('stop', label); uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, boundary, begin=address, end=address)
    try: assert machine.run(10000) == label
    finally: machine.uc.hook_del(hook)


def test_original_open31_pointer_getter_two_copy_calls_and_close_execute_native_fragments(firmware, tmp_path):
    """Natural reset/heap seed, then explicit original fragments; not task/Home proof."""
    machine = OT756Machine(firmware, OT756Profile(startup_latch=16, hold_startup_contact=True,
        counter_ticks_per_opportunity=32), output=tmp_path/'native-resource-data', fresh=True, read_only=True)
    until(machine, 0x03B72978, 'CONTROLLED_RESOURCE_NATIVE_SEED')
    assert machine.milestones.get('LCD_STARTUP_FRAME') and machine.u32(0x031615B0) == 0x03B83F1C
    assert machine.read(OPEN_FLAG, 1) == b'\1'
    # No extra mapped return sentinel, fabricated resource descriptor, mutex
    # result or handle: original ADD/MOV/BL opens31 into this explicit local.
    stack = 0x3A000
    machine.cpu.set_reg(13, stack)
    machine.write(stack, bytes(0x20)); machine.write(stack+0xC, b'\xFF\xFF')
    nor = machine.flash.snapshot()
    machine.cpu.branch(0x03C837AF)
    until(machine, 0x03C837B6, 'CONTROLLED_ORIGINAL_RESOURCE31_OPEN_RETURN')
    handle = int.from_bytes(machine.read(stack+0xC, 2), 'little')
    assert handle < 50
    descriptor = DESCRIPTORS+20*handle
    refs = machine.read(descriptor+0x10, 1)[0]
    assert refs > 0 and machine.read(descriptor, 2) == b'\x31\0'
    assert machine.u32(descriptor+4) == 0x02FFDBC0 and machine.u32(descriptor+8) == 0x02FFDBC6
    native_returns = []
    def returned(uc, pc, width, data):
        record = machine.rom_library.history[-1]
        assert width == 2 and machine.cpu.reg(0) == 0 and record['caller'] == CALLER
        native_returns.append((record['destination'], record['source'], record['size']))
    hook = machine.uc.hook_add(UC_HOOK_CODE, returned, begin=0x23BE4, end=0x23BE4)
    calls, copied_bytes = machine.rom_library.calls, machine.rom_library.bytes_written
    machine.cpu.set_reg(4, 0)  # Explicit fragment argument: original initializer offset0.
    machine.cpu.branch(0x03C83A5F)
    try: until(machine, 0x03C83A88, 'CONTROLLED_ORIGINAL_TWO_FIELDS_RETURN')
    finally: machine.uc.hook_del(hook)
    assert native_returns == [(TABLE+2, 0x02FFDC50, 2), (TABLE+6, 0x02FFDC52, 2)]
    assert machine.read(TABLE+2, 2) == b'\x0F\0' and machine.read(TABLE+6, 2) == b'\x10\0'
    assert machine.rom_library.calls-calls == 2 and machine.rom_library.bytes_written-copied_bytes == 4
    assert machine.cpu.reg(13) == stack and machine.read(descriptor+0x10, 1)[0] == refs
    # Original ADD/LDRH/BL uses the actual native handle from the same local.
    machine.cpu.branch(0x03C83BC9)
    until(machine, 0x03C83BD0, 'CONTROLLED_ORIGINAL_RESOURCE31_CLOSE_RETURN')
    assert machine.read(descriptor+0x10, 1)[0] == refs-1
    if refs == 1:
        assert machine.read(descriptor, 2) == b'\0\0'
        assert machine.u32(descriptor+4) == machine.u32(descriptor+8) == 0
    after_nor = machine.flash.snapshot()
    assert after_nor.pop('elapsed_ticks') > nor.pop('elapsed_ticks')
    assert after_nor == nor and not machine.flash.path.exists()
    # This seed has only real machine mappings, so retired-frame history can
    # roundtrip without an artificial sentinel mapping or expired handle lease.
    machine.write(stack, b'R'*0x20)
    saved = tmp_path/'native-fragments-retired.ppst'; save_state(machine, saved)
    restored = load_state(machine, saved)
    assert restored.rom_library.summary() == machine.rom_library.summary()
    assert restored.read(TABLE-2, 12) == machine.read(TABLE-2, 12)
    assert restored.read(stack, 0x20) == b'R'*0x20
    json.dumps(restored.summary())
