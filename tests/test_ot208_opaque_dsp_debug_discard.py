"""Only the exact disabled-trace scalar discard admits an opaque DSP word."""
import hashlib
import os
import struct

import pytest

from ot208 import opaque_dsp_debug_discard as opaque
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


SP = 0x40005000


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    return build_fixture(image)


def build_fixture(image):
    low, sram, live_image = bytearray(0x100000), bytearray(0xA000), bytearray(image)
    for destination, source, size in ((opaque.CALLER, opaque.CALLER_SOURCE, opaque.CALLER_SIZE),
                                      (opaque.VENEER, opaque.VENEER_SOURCE, opaque.VENEER_SIZE)):
        offset = destination - 0x40000000
        sram[offset:offset + size] = image[source - 0x08000000:source - 0x08000000 + size]
    struct.pack_into('<I', sram, SP - 0x40000000 + 0x1C, 0x4000182B)
    struct.pack_into('<I', sram, SP - 0x40000000 + 0x34, 0x0819A267)
    regs = {n: 0x1000 + n for n in range(15)}
    regs.update({0: 0x58000160, 4: 0x5FAA, 5: 0xBB544, 6: 0xB9F68,
                 12: 0x080ED305, 13: SP, 14: 0x4000182B})
    mask = [0]
    state = dict(enabled=True, active=True, firmware_sha256=opaque.UNLOCKED_SHA256)
    reads = []
    def read(address, size):
        reads.append((address, size))
        for base, data in ((0, low), (0x08000000, live_image), (0x40000000, sram)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('guard inspected device/unbounded memory')
    args = dict(memory_read=read, registers=regs.__getitem__, word_known_mask=lambda a: mask[0],
                sherif_snapshot=lambda: state)
    model = opaque.OpaqueDSPDebugDiscard(image, enabled=True, **args)
    return dict(model=model, image=live_image, low=low, sram=sram, regs=regs,
                mask=mask, state=state, reads=reads, args=args)


def issue(model, **changes):
    args = dict(address=opaque.ADDRESS, width=2, pc=opaque.READ_PC, sp=SP)
    args.update(changes)
    return model.read_override(**args)


def step(fixture, pc, **changes):
    regs = fixture['regs']
    regs[6] = 0xB9F68 if pc == opaque.FOLLOWING_PCS[0] else 0x5FA0
    args = dict(r0=0x80240000 if pc == opaque.CLOBBER_PC else 0,
                r1=0 if pc >= 0x080ED5D0 else regs[1], r2=regs[2],
                cpsr=0x80000033, sp=regs[13])
    args.update(changes)
    fixture['model'].observe_instruction(pc, **args)


def complete(fixture):
    for pc in opaque.FOLLOWING_PCS:
        step(fixture, pc)


def prepare_next_call(fixture, *, sp=SP):
    fixture['regs'].update({0: 0x58000160, 6: 0xB9F68, 13: sp})
    struct.pack_into('<I', fixture['sram'], sp - 0x40000000 + 0x1C, 0x4000182B)
    struct.pack_into('<I', fixture['sram'], sp - 0x40000000 + 0x34, 0x0819A267)


def test_disabled_default_wrong_site_and_fully_known_words_delegate_without_a_representative(fixture):
    model = opaque.OpaqueDSPDebugDiscard(fixture['image'], **fixture['args'])
    assert issue(model) is None and not fixture['reads']
    model = fixture['model']
    assert issue(model, pc=opaque.READ_PC + 2) is None and not fixture['reads']
    fixture['mask'][0] = 0xFFFF
    assert issue(model) is None and not fixture['reads']
    assert not model.sequence_pending and model.snapshot()['representative'] is None


def test_exact_store_free_tail_discards_scalar_and_flags_without_persistent_taint(fixture):
    model = fixture['model']
    assert issue(model) == 0 and model.sequence_pending
    for pc in opaque.FOLLOWING_PCS:
        step(fixture, pc)
    state = model.snapshot()
    assert not model.sequence_pending and state['discarded_register_and_flags_verified']
    assert state['persistent_unknown_ram'] == 'none; no stores'
    assert state['physical_word_and_dsp_producer'] == 'UNKNOWN'
    assert not model.write_override(opaque.ADDRESS, 2, 123, pc=0)
    with pytest.raises(Trap, match='first exact'):
        issue(model)
    fixture['mask'][0] = 0xFFFF
    assert issue(model) is None  # Later real MCU data remains authoritative.


@pytest.mark.parametrize('bad', [0, 1, None, 'true'])
def test_repeat_configuration_requires_a_boolean_and_preserves_evidence(fixture, bad):
    model = fixture['model']
    before = model.snapshot()
    with pytest.raises(ValueError, match='boolean'):
        model.configure_repeated_reads(enabled=bad)
    assert model.snapshot() == before


@pytest.mark.parametrize('enabled', [False, True])
def test_repeat_configuration_cannot_change_during_the_live_scalar_window(fixture, enabled):
    model = fixture['model']
    assert issue(model) == 0
    before = model.snapshot()
    with pytest.raises(Trap, match='pending scalar'):
        model.configure_repeated_reads(enabled=enabled)
    assert model.snapshot() == before and model.sequence_pending


def test_repeat_opt_in_does_not_enable_a_disabled_model(fixture):
    model = opaque.OpaqueDSPDebugDiscard(fixture['image'], **fixture['args'])
    model.configure_repeated_reads(enabled=True)
    assert issue(model) is None and not fixture['reads']
    assert model.snapshot()['admitted_reads'] == 0


def test_repeat_opt_in_recaptures_each_frame_and_context_and_preserves_counts(fixture):
    model = fixture['model']
    assert issue(model) == 0
    complete(fixture)
    assert model.snapshot()['admitted_reads'] == model.snapshot()['completed_discards'] == 1
    model.configure_repeated_reads(enabled=True)
    for index in range(2):
        next_sp = SP + 0x80 * (index + 1)
        prepare_next_call(fixture, sp=next_sp)
        fixture['regs'].update({1: 0xDEAD0000 + index, 2: 0x2000 + index, 7: 0x9000 + index})
        assert issue(model, sp=next_sp) == 0
        assert not model.snapshot()['discarded_register_and_flags_verified']
        with pytest.raises(Trap, match='first exact'):
            issue(model, sp=next_sp)
        complete(fixture)
    state = model.snapshot()
    assert state['repeated_reads_enabled'] and state['admitted_reads'] == state['completed_discards'] == 3
    assert state['discarded_register_and_flags_verified'] and not model.sequence_pending
    assert fixture['mask'] == [0]  # Repeating the proof learns no DSP bits.
    model.configure_repeated_reads()  # Default remains the single-use policy.
    prepare_next_call(fixture)
    before = model.snapshot()
    with pytest.raises(Trap, match='first exact'):
        issue(model)
    assert model.snapshot() == before
    model.configure_repeated_reads(enabled=True)
    assert issue(model) == 0
    complete(fixture)
    assert model.snapshot()['completed_discards'] == 4


@pytest.mark.parametrize('failure', ['width', 'bool_width', 'frame', 'outer_frame', 'trace', 'queue',
                                    'helper', 'literal', 'caller', 'veneer', 'source', 'sherif',
                                    'partial_mask', 'bool_mask', 'r0', 'r4', 'r12', 'r13', 'bool_reg'])
def test_every_repeat_requires_fresh_unchanged_code_frame_and_metadata(fixture, failure):
    model = fixture['model']
    model.configure_repeated_reads(enabled=True)
    assert issue(model) == 0
    complete(fixture)
    prepare_next_call(fixture)
    changes = {}
    if failure in ('width', 'bool_width'):
        changes['width'] = 4 if failure == 'width' else True
    elif failure in ('frame', 'outer_frame', 'caller', 'veneer'):
        offset = dict(frame=SP + 0x1C, outer_frame=SP + 0x34,
                      caller=opaque.CALLER, veneer=opaque.VENEER)[failure] - 0x40000000
        fixture['sram'][offset] ^= 1
    elif failure in ('helper', 'literal', 'source'):
        offset = dict(helper=opaque.HELPER, literal=opaque.HELPER + opaque.HELPER_SIZE - 1,
                      source=opaque.CALLER_SOURCE)[failure] - 0x08000000
        fixture['image'][offset] ^= 1
    elif failure in ('trace', 'queue'):
        fixture['low'][0x5FA0 if failure == 'trace' else 0xB9F7D] = 1
    elif failure == 'sherif':
        fixture['state']['active'] = False
    elif failure in ('partial_mask', 'bool_mask'):
        fixture['mask'][0] = 4 if failure == 'partial_mask' else False
    elif failure == 'bool_reg':
        fixture['regs'][2] = True
    else:
        fixture['regs'][int(failure[1:])] ^= 1
    with pytest.raises(Trap):
        issue(model, **changes)
    assert not model.sequence_pending
    assert model.snapshot()['admitted_reads'] == model.snapshot()['completed_discards'] == 1


def test_repeat_does_not_bypass_known_word_ownership_or_a_second_tail_divergence(fixture):
    model = fixture['model']
    model.configure_repeated_reads(enabled=True)
    assert issue(model) == 0
    complete(fixture)
    prepare_next_call(fixture)
    fixture['mask'][0] = 0xFFFF
    assert issue(model) is None
    assert model.snapshot()['admitted_reads'] == 1
    fixture['mask'][0] = 0
    assert issue(model) == 0
    with pytest.raises(Trap, match='diverged'):
        step(fixture, 0x18)  # An IRQ cannot escape a later live scalar either.
    assert model.sequence_pending and model.snapshot()['completed_discards'] == 1


@pytest.mark.parametrize('failure', ['width', 'bool_width', 'unaligned_sp', 'device_sp', 'saved_lr', 'outer_lr',
    'helper', 'literal', 'caller', 'veneer', 'caller_source', 'trace', 'queue', 'sherif', 'mask', 'bool_mask',
    'r0', 'r4', 'r5', 'r6', 'r12', 'r13', 'r14', 'bool_reg'])
def test_first_read_requires_the_exact_native_nonessential_context(fixture, failure):
    changes = {}
    if failure in ('width', 'bool_width'):
        changes['width'] = 4 if failure == 'width' else True
    elif failure in ('unaligned_sp', 'device_sp'):
        changes['sp'] = SP + 1 if failure == 'unaligned_sp' else opaque.ADDRESS
    elif failure in ('saved_lr', 'outer_lr', 'caller', 'veneer'):
        index = dict(saved_lr=0x501C, outer_lr=0x5034,
                     caller=opaque.CALLER - 0x40000000, veneer=opaque.VENEER - 0x40000000)[failure]
        fixture['sram'][index] ^= 1
    elif failure in ('helper', 'literal', 'caller_source'):
        index = dict(helper=opaque.READ_PC - 0x08000000, literal=0xED664,
                     caller_source=opaque.CALLER_SOURCE - 0x08000000)[failure]
        fixture['image'][index] ^= 1
    elif failure in ('trace', 'queue'):
        fixture['low'][0x5FA0 if failure == 'trace' else 0xB9F7D] = 1
    elif failure == 'sherif':
        fixture['state']['active'] = False
    elif failure in ('mask', 'bool_mask'):
        fixture['mask'][0] = 4 if failure == 'mask' else False
    elif failure == 'bool_reg':
        fixture['regs'][2] = True
    else:
        fixture['regs'][int(failure[1:])] ^= 1
    with pytest.raises(Trap):
        issue(fixture['model'], **changes)
    assert not fixture['model'].sequence_pending


@pytest.mark.parametrize('failure', ['pc', 'sp', 'r0', 'r1', 'r2', 'context', 'r6', 'flags',
                                    'trace', 'mask', 'code', 'board_write', 'guest_write'])
def test_divergence_or_any_store_before_discard_stays_diagnostic(fixture, failure):
    model = fixture['model']
    assert issue(model) == 0
    if failure in ('board_write', 'guest_write'):
        with pytest.raises(Trap, match='unexpected'):
            if failure == 'board_write':
                model.write_override(0x80000000, 2, 0, pc=opaque.FOLLOWING_PCS[0], sp=SP)
            else:
                model.observe_guest_write(0x1234, 2, 0, pc=opaque.FOLLOWING_PCS[0])
        return
    if failure == 'pc':
        with pytest.raises(Trap, match='diverged'):
            step(fixture, 0x18)
        return
    for pc in opaque.FOLLOWING_PCS[:-1]:
        step(fixture, pc)
    changes = {}
    if failure in ('sp', 'r0', 'r1', 'r2', 'flags'):
        changes[{'flags': 'cpsr'}.get(failure, failure)] = 0xFFFFFFFF
    elif failure == 'context':
        fixture['regs'][7] ^= 1
    elif failure == 'r6':
        fixture['regs'][6] = 0
        with pytest.raises(Trap, match='trace-base'):
            model.observe_instruction(opaque.CLOBBER_PC, r0=0x80240000, r1=0,
                r2=fixture['regs'][2], cpsr=0x80000033, sp=SP)
        return
    elif failure == 'trace':
        fixture['low'][0x5FA0] = 1
    elif failure == 'mask':
        fixture['mask'][0] = 0xFFFF
    elif failure == 'code':
        fixture['image'][opaque.CLOBBER_PC - 0x08000000] ^= 1
    with pytest.raises(Trap):
        step(fixture, opaque.CLOBBER_PC, **changes)
    assert model.sequence_pending


def external_image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    return load_unlocked(path)[0].data


def test_all65536_real_external_words_follow_the_same_store_free_discard_path():
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = external_image()
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x58000000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    ids = [getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR]
    for index, reg in enumerate(ids):
        cpu.reg_write(reg, 0x2000 + index)
    cpu.reg_write(ids[0], 0x58000160)
    cpu.reg_write(ids[1], 0xBADC0DE1)
    writes, outputs = [], set()
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda cpu, access, address, width, value, user: writes.append(address))
    for word in range(65536):
        cpu.mem_write(opaque.ADDRESS, struct.pack('<H', word))
        cpu.reg_write(ids[0], 0x58000160)
        cpu.reg_write(ids[1], 0xBADC0DE1)
        cpu.reg_write(ids[6], 0xB9F68)
        cpu.reg_write(arm.UC_ARM_REG_CPSR, 0xF0000033)
        cpu.emu_start(opaque.READ_PC | 1, opaque.CLOBBER_PC, count=8)
        outputs.add(tuple(cpu.reg_read(reg) for reg in ids)
                    + (cpu.reg_read(arm.UC_ARM_REG_PC), cpu.reg_read(arm.UC_ARM_REG_CPSR)))
    assert not writes and len(outputs) == 1
    output = outputs.pop()
    assert output[0:2] == (0x80240000, 0) and output[6] == 0x5FA0
    assert output[-2] == opaque.CLOBBER_PC
    assert output[-1] & 0xF0000000 == 0x80000000


@pytest.mark.parametrize('calls', [1, 3])
def test_real_external_representative_executes_native_tail_through_guard_without_stores(calls):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = external_image()
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000),
                          (0x40000000, 0xA000), (0x58000000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    for destination, source, size in ((opaque.CALLER, opaque.CALLER_SOURCE, opaque.CALLER_SIZE),
                                      (opaque.VENEER, opaque.VENEER_SOURCE, opaque.VENEER_SIZE)):
        cpu.mem_write(destination, image[source - 0x08000000:source - 0x08000000 + size])
    cpu.mem_write(SP + 0x1C, struct.pack('<I', 0x4000182B))
    cpu.mem_write(SP + 0x34, struct.pack('<I', 0x0819A267))
    ids = [getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for n in range(15):
        cpu.reg_write(ids[n], 0x1000 + n)
    for n, value in {0: 0x58000160, 4: 0x5FAA, 5: 0xBB544, 6: 0xB9F68,
                     12: 0x080ED305, 13: SP, 14: 0x4000182B}.items():
        cpu.reg_write(ids[n], value)
    model = opaque.OpaqueDSPDebugDiscard(image, enabled=True, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), word_known_mask=lambda a: 0,
        sherif_snapshot=lambda: dict(enabled=True, active=True, firmware_sha256=opaque.UNLOCKED_SHA256))
    if calls > 1:
        model.configure_repeated_reads(enabled=True)
    path, writes = [], []
    def code(cpu, pc, width, user):
        path.append(pc)
        if model.sequence_pending:
            model.observe_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
                r2=cpu.reg_read(ids[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(ids[13]))
            if not model.sequence_pending:
                cpu.emu_stop()
    def read(cpu, access, address, width, value, user):
        if address == opaque.ADDRESS:
            value = model.read_override(address, width, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
            cpu.mem_write(address, struct.pack('<H', value))
    def write(cpu, access, address, width, value, user):
        writes.append(address)
        model.observe_guest_write(address, width, value, pc=cpu.reg_read(ids[15]))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    for call in range(calls):
        current_sp = SP + call * 0x100
        cpu.mem_write(current_sp + 0x1C, struct.pack('<I', 0x4000182B))
        cpu.mem_write(current_sp + 0x34, struct.pack('<I', 0x0819A267))
        for n, value in {0: 0x58000160, 1: 0xDEAD0000 + call, 2: 0x2000 + call,
                         6: 0xB9F68, 13: current_sp}.items():
            cpu.reg_write(ids[n], value)
        path.clear()
        cpu.emu_start(opaque.READ_PC | 1, opaque.CLOBBER_PC + 2, count=20)
        assert path == [opaque.READ_PC, *opaque.FOLLOWING_PCS]
        assert not model.sequence_pending
    assert not writes and model.snapshot()['discarded_register_and_flags_verified']
    assert model.snapshot()['admitted_reads'] == model.snapshot()['completed_discards'] == calls
