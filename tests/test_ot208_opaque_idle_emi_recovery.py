"""Only the exact store-free IRQ recovery read may use an opaque scalar."""
import hashlib
import os
import struct

import pytest

from ot208 import opaque_idle_emi_fence as fence
from ot208 import opaque_idle_emi_recovery as opaque
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


SP = 0x400053E4


def build_fixture(image):
    live, sram = bytearray(image), bytearray(0xA000)
    for destination, source, size in ((opaque.HELPER, opaque.HELPER_SOURCE, opaque.HELPER_SIZE),
            (opaque.CALLER, opaque.CALLER_SOURCE, opaque.CALLER_SIZE),
            (opaque.VENEER, opaque.VENEER_SOURCE, opaque.VENEER_SIZE)):
        sram[destination - 0x40000000:destination - 0x40000000 + size] = image[source - 0x08000000:source - 0x08000000 + size]
    for offset, value in ((0x1C, 0x40000DAC), (0x20, 0x40000E44), (0x24, 0x080D6B31)):
        struct.pack_into('<I', sram, SP - 0x40000000 + offset, value)
    struct.pack_into('<I', sram, 0x6130, 3)
    regs = {index: 0 for index in range(16)}
    regs.update({0: opaque.ADDRESS, 1: 0x13, 2: 0, 3: 0x40000E40, 4: 0x4000612C,
        5: 1, 6: 0, 7: 0x4000612C, 10: 0x400079E0, 11: 0x40007BD4,
        12: 0x080D6B31, 13: SP, 14: 0x40000DAC, 15: opaque.READ_PC})
    bus = dict(coherent_memory=True, pending_flash_restores=0,
        dma=dict(global_status_address=0x80030000, global_status_access_width=4, global_status=0,
                 accepted_dma_starts=0, global_status_reads=1),
        flash=dict(state='ARRAY', policy='configured-identification-and-bounded-immediate-program-and-sector-erase',
            program_requests=125598, programmed_halfwords=125598, erase_requests=3, erased_sectors=3))
    reads = []
    def read(address, size):
        reads.append((address, size))
        for base, data in ((0x08000000, live), (0x40000000, sram)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('guard inspected device/unbounded memory')
    args = dict(memory_read=read, registers=regs.__getitem__, bus_snapshot=lambda: bus)
    model = opaque.OpaqueIdleEMIRecoveryRead(image, enabled=True, **args)
    return dict(model=model, args=args, image=live, sram=sram, regs=regs, bus=bus, reads=reads)


@pytest.fixture
def fixture(monkeypatch):
    image = b'\xA5' * 0x400000
    digest = hashlib.sha256(image).hexdigest()
    monkeypatch.setattr(fence, 'UNLOCKED_SHA256', digest)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', digest)
    return build_fixture(image)


def issue(fixture, **changes):
    args = dict(address=opaque.ADDRESS, width=2, pc=opaque.READ_PC, sp=SP, r2=0)
    args.update(changes)
    return fixture['model'].read_override(**args)


def step(fixture, pc, **changes):
    regs = fixture['regs']
    regs[0], regs[15] = (0 if pc == opaque.MOV_PC else 3), pc
    args = dict(r0=regs[0], r1=regs[1], r2=regs[2], cpsr=0xB2, sp=SP)
    args.update(changes)
    fixture['model'].observe_instruction(pc, **args)


def test_disabled_and_wrong_site_delegate_to_the_original_fence_without_reads(fixture):
    fixture['model'] = opaque.OpaqueIdleEMIRecoveryRead(fixture['image'], **fixture['args'])
    assert issue(fixture) is None and not fixture['reads']
    fixture['model'].enabled = True
    assert issue(fixture, pc=fence.READ_PC) is None
    assert issue(fixture, address=opaque.ADDRESS + 2) is None
    assert not fixture['reads']


def test_exact_irq_read_is_discarded_by_one_native_mov_without_fresh_dma_or_memory_taint(fixture):
    model = fixture['model']
    for count in (1, 2):
        fixture['regs'].update({0: opaque.ADDRESS, 15: opaque.READ_PC})
        assert issue(fixture) == 0
        for pc in opaque.FOLLOWING_PCS:
            step(fixture, pc)
        assert model.snapshot()['admitted_reads'] == model.snapshot()['completed_discards'] == count
    state = model.snapshot()
    assert not model.sequence_pending and state['discarded_register_and_flags_verified']
    assert state['native_instructions_to_clobber'] == 1 and state['persistent_unknown_ram'] == 'none; no stores'
    assert fixture['bus']['dma']['global_status_reads'] == 1
    assert state['physical_read_data_cache_alias_and_bus_latency'] == 'UNKNOWN'


@pytest.mark.parametrize('failure', ['width', 'bool_width', 'sp', 'device_sp', 'lr', 'irq_return', 'saved_ip',
    'helper', 'source', 'caller', 'veneer', 'state', 'coherent', 'pending_flash', 'nor_mode', 'nor_policy',
    'nor_uncommitted', 'dma_start', 'dma_status', 'dma_never_read', 'r0', 'r1', 'r2', 'r3', 'r4', 'r5', 'r6',
    'r7', 'r12', 'r13', 'r14', 'r15', 'bool_reg'])
def test_first_read_requires_exact_context_code_caller_and_quiescent_bus(fixture, failure):
    changes = {}
    if failure in ('width', 'bool_width'):
        changes['width'] = 4 if failure == 'width' else True
    elif failure in ('sp', 'device_sp'):
        changes['sp'] = SP + 1 if failure == 'sp' else opaque.ADDRESS
    elif failure in ('lr', 'irq_return', 'saved_ip', 'helper', 'caller', 'veneer', 'state'):
        offset = dict(lr=SP + 0x1C, irq_return=SP + 0x20, saved_ip=SP + 0x24,
            helper=opaque.HELPER, caller=opaque.CALLER, veneer=opaque.VENEER, state=0x40006130)[failure] - 0x40000000
        fixture['sram'][offset] ^= 1
    elif failure == 'source':
        fixture['image'][opaque.HELPER_SOURCE - 0x08000000] ^= 1
    elif failure == 'coherent':
        fixture['bus']['coherent_memory'] = False
    elif failure == 'pending_flash':
        fixture['bus']['pending_flash_restores'] = 1
    elif failure.startswith('nor_'):
        key, value = dict(nor_mode=('state', 'PROGRAM'), nor_policy=('policy', 'unknown'),
                          nor_uncommitted=('programmed_halfwords', 0))[failure]
        fixture['bus']['flash'][key] = value
    elif failure.startswith('dma_'):
        key, value = dict(dma_start=('accepted_dma_starts', 1), dma_status=('global_status', 1),
                          dma_never_read=('global_status_reads', 0))[failure]
        fixture['bus']['dma'][key] = value
    elif failure == 'bool_reg':
        fixture['regs'][9] = False
    else:
        fixture['regs'][int(failure[1:])] ^= 1
    with pytest.raises(Trap):
        issue(fixture, **changes)
    assert not fixture['model'].sequence_pending


@pytest.mark.parametrize('failure', ['irq', 'r0', 'r1', 'r2', 'sp', 'flags', 'mode', 'frame', 'state',
                                    'code', 'preserved_reg', 'bus', 'board_write', 'guest_write'])
def test_tail_cannot_escape_before_known_movs3_register_and_flags_clobber(fixture, failure):
    model = fixture['model']
    assert issue(fixture) == 0
    if failure in ('board_write', 'guest_write'):
        with pytest.raises(Trap, match='unexpected'):
            if failure == 'board_write':
                model.write_override(0x80000118, 2, 3, pc=opaque.MOV_PC, sp=SP)
            else:
                model.observe_guest_write(0x40006130, 4, 0, pc=opaque.MOV_PC)
        return
    if failure == 'irq':
        with pytest.raises(Trap, match='diverged'):
            step(fixture, 0x18)
        return
    step(fixture, opaque.MOV_PC)
    changes = {}
    if failure in ('r0', 'r1', 'r2', 'sp', 'flags', 'mode'):
        key = 'cpsr' if failure in ('flags', 'mode') else failure
        changes[key] = 0xF3 if failure == 'mode' else 0xFFFFFFFF
    elif failure in ('frame', 'state', 'code'):
        fixture['sram'][dict(frame=SP, state=0x40006130, code=opaque.CLOBBER_PC)[failure] - 0x40000000] ^= 1
    elif failure == 'preserved_reg':
        fixture['regs'][10] ^= 1
    else:
        fixture['bus']['dma']['global_status_reads'] += 1
    with pytest.raises(Trap):
        step(fixture, opaque.CLOBBER_PC, **changes)
    assert model.sequence_pending


def external_image():
    value = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not value:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    return load_unlocked(value)[0].data


def native_cpu(image):
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
    import unicorn.arm_const as arm
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (opaque.ADDRESS, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    state = build_fixture(image)
    cpu.mem_write(0x40000000, bytes(state['sram']))
    ids = [getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0xB2)
    for index, value in state['regs'].items():
        cpu.reg_write(ids[index], value)
    return cpu, ids, arm, state


def test_all65536_native_halfwords_converge_without_any_store():
    from unicorn import UC_HOOK_MEM_WRITE
    cpu, ids, arm, state = native_cpu(external_image())
    outputs, writes = set(), []
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda c, a, address, width, value, user: writes.append(address))
    for value in range(65536):
        cpu.mem_write(opaque.ADDRESS, struct.pack('<H', value))
        cpu.reg_write(ids[0], opaque.ADDRESS)
        cpu.reg_write(arm.UC_ARM_REG_CPSR, 0xB2)
        cpu.emu_start(opaque.READ_PC | 1, opaque.CLOBBER_PC, count=2)
        outputs.add(tuple(cpu.reg_read(reg) for reg in ids) + (cpu.reg_read(arm.UC_ARM_REG_CPSR),))
    assert len(outputs) == 1 and not writes
    result = outputs.pop()
    assert result[0] == 3 and result[15] == opaque.CLOBBER_PC and result[-1] == 0xB2


def test_external_native_representative_passes_actual_irq_tail_and_live_code_guards():
    from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    cpu, ids, arm, state = native_cpu(external_image())
    model = opaque.OpaqueIdleEMIRecoveryRead(state['image'], enabled=True, memory_read=cpu.mem_read,
        registers=lambda index: cpu.reg_read(ids[index]), bus_snapshot=lambda: state['bus'])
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
            result = model.read_override(address, width, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]), r2=cpu.reg_read(ids[2]))
            cpu.mem_write(address, struct.pack('<H', result))
    def write(cpu, access, address, width, value, user):
        writes.append(address)
        model.observe_guest_write(address, width, value, pc=cpu.reg_read(ids[15]))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.emu_start(opaque.READ_PC | 1, opaque.CLOBBER_PC + 2, count=5)
    assert path == [opaque.READ_PC, *opaque.FOLLOWING_PCS] and not writes
    assert model.snapshot()['completed_discards'] == 1 and not model.sequence_pending
