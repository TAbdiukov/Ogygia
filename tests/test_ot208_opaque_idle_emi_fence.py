"""A reserved-address EMI fence supplies no RAM alias or physical bus data."""
import hashlib
import os
import struct

import pytest

from phoneemu.errors import Trap
from ot208 import opaque_idle_emi_fence as fence


@pytest.fixture
def context(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    monkeypatch.setattr(fence, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    sram = bytearray(0xA000)
    for destination, source, size in ((fence.HELPER, fence.HELPER_SOURCE, fence.HELPER_SIZE),
                                      (fence.VENEER, fence.VENEER_SOURCE, fence.VENEER_SIZE)):
        sram[destination - 0x40000000:destination - 0x40000000 + size] = image[
            source - 0x08000000:source - 0x08000000 + size]
    sp = 0x40007B9C
    struct.pack_into('<I', sram, sp - 0x40000000 + 0x24, fence.SAVED_RETURN)
    regs = dict(enumerate([fence.ADDRESS, 0x303, 0x80000300, 0x34, 23, 0x13, 1,
                          0x4000612C, 0, 0, 0x400079E0, 0x40007BD4, 0x40007BD4,
                          sp, 0x40000E93, fence.READ_PC]))
    state = dict(coherent_memory=True, pending_flash_restores=0,
        dma=dict(global_status_address=0x80030000, global_status_access_width=4,
                 global_status=0, accepted_dma_starts=0, global_status_reads=1),
        flash=dict(state='ARRAY', policy='configured-identification-and-bounded-immediate-program-and-sector-erase',
                   program_requests=125598, programmed_halfwords=125598, erase_requests=1, erased_sectors=1))
    reads = []
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('fence proof must never inspect the reserved bus page')
    args = dict(memory_read=read, registers=regs.__getitem__, bus_snapshot=lambda: state)
    model = fence.OpaqueIdleEMIFenceRead(image, enabled=True, **args)
    return dict(image=image, sram=sram, sp=sp, regs=regs, state=state, reads=reads,
                args=args, model=model)


def issue(context, **changes):
    arguments = dict(address=fence.ADDRESS, width=2, pc=fence.READ_PC, sp=context['sp'])
    arguments.update(changes)
    return context['model'].read_override(**arguments)


def step(context, pc, **changes):
    regs = context['regs']
    regs[0], regs[15] = 0, pc
    arguments = dict(r0=regs[0], r1=regs[1], r2=regs[2], sp=regs[13],
                     cpsr=0x400000F3 if pc == fence.CLOBBER_PC else 0xF3)
    arguments.update(changes)
    context['model'].observe_instruction(pc, **arguments)


def guest_store(context):
    context['model'].observe_guest_write(fence.KNOWN_STORE, 4, 1, pc=fence.STORE_PC)
    struct.pack_into('<I', context['sram'], fence.KNOWN_STORE - 0x40000000, 1)


def complete(context):
    assert issue(context) == 0
    for pc in fence.FOLLOWING_PCS:
        step(context, pc)
        if pc == fence.STORE_PC:
            guest_store(context)
    return context['model']


def test_default_off_does_not_inspect_or_supply_reserved_data(context):
    def unexpected(*args): pytest.fail('disabled fence consulted state')
    model = fence.OpaqueIdleEMIFenceRead(context['image'], memory_read=unexpected,
        registers=unexpected, bus_snapshot=unexpected)
    assert model.read_override(fence.ADDRESS, 2, pc=fence.READ_PC, sp=context['sp']) is None
    assert model.snapshot()['admitted_reads'] == 0


def test_exact_native_fence_only_records_the_cpu_store_and_discard(context):
    model = context['model']
    before = bytes(context['sram'])
    assert issue(context) == 0 and bytes(context['sram']) == before
    step(context, fence.STORE_PC)
    model.observe_guest_write(fence.KNOWN_STORE, 4, 1, pc=fence.STORE_PC)
    assert bytes(context['sram']) == before  # Observer is never a writer.
    struct.pack_into('<I', context['sram'], fence.KNOWN_STORE - 0x40000000, 1)
    step(context, fence.MOV_PC)
    step(context, fence.CLOBBER_PC)
    state = model.snapshot()
    assert not model.sequence_pending
    assert state['admitted_reads'] == state['completed_discards'] == state['native_known_stores'] == 1
    assert state['persistent_unknown_ram'] == 'none; unknown read is never stored'
    assert state['physical_read_data_cache_alias_and_bus_latency'] == 'UNKNOWN'
    assert not any(fence.ADDRESS <= address < fence.PAGE_END for address, size in context['reads'])


@pytest.mark.parametrize('changes', [dict(address=fence.ADDRESS + 2), dict(address=fence.PAGE_END - 2),
    dict(address=float(fence.ADDRESS)), dict(pc=fence.READ_PC + 2), dict(pc=float(fence.READ_PC)),
    dict(width=1), dict(width=4), dict(width=True), dict(sp=None), dict(sp=0),
    dict(sp=0x40007B9E), dict(sp=0x40009FDC), dict(r2=0)])
def test_fence_page_has_no_generic_read_contract(context, changes):
    with pytest.raises(Trap): issue(context, **changes)
    assert context['model'].snapshot()['admitted_reads'] == 0


def test_other_addresses_delegate_but_every_page_write_is_strict(context):
    model = context['model']
    assert model.read_override(0x20000000, 2, pc=fence.READ_PC, sp=context['sp']) is None
    assert model.write_override(0x20000000, 2, 0, pc=0) is False
    for address in (fence.ADDRESS, fence.ADDRESS + 2, fence.PAGE_END - 2):
        with pytest.raises(Trap): model.write_override(address, 2, 0, pc=fence.READ_PC)


@pytest.mark.parametrize('failure', ['r0', 'r1', 'r2', 'r4', 'r6', 'r7', 'sp', 'lr', 'pc',
    'helper', 'literal', 'source', 'veneer', 'saved_return', 'dcm_disable'])
def test_live_native_identity_source_and_frame_are_required(context, failure):
    if failure.startswith('r') or failure in ('sp', 'lr', 'pc'):
        index = {'sp': 13, 'lr': 14, 'pc': 15}.get(failure)
        if index is None: index = int(failure[1:])
        context['regs'][index] = 5000 if failure == 'r4' else context['regs'][index] ^ 1
    elif failure == 'source': context['image'][fence.HELPER_SOURCE - 0x08000000] ^= 1
    else:
        address = dict(helper=fence.HELPER, literal=0x40000F40, veneer=fence.VENEER,
            saved_return=context['sp'] + 0x24, dcm_disable=0x40006138)[failure]
        context['sram'][address - 0x40000000] ^= 1
    with pytest.raises(Trap): issue(context)
    assert context['model'].snapshot()['admitted_reads'] == 0


@pytest.mark.parametrize('elapsed', [0, 3, 0x34, 0xFFFFFFFF])
def test_loop_carried_r3_is_captured_and_preserved_not_assumed_to_be_the_entry_constant(context, elapsed):
    context['regs'][3] = elapsed
    model = complete(context)
    assert model.completed_discards == 1 and context['regs'][3] == elapsed
    context['state']['dma']['global_status_reads'] += 1
    context['regs'][0], context['regs'][15] = fence.ADDRESS, fence.READ_PC
    assert issue(context) == 0
    context['regs'][3] ^= 1
    with pytest.raises(Trap, match='context registers changed'):
        step(context, fence.STORE_PC)


@pytest.mark.parametrize('failure', ['coherence', 'coherence_int', 'pending', 'dma_active', 'dma_started',
    'dma_count', 'dma_width', 'flash_state', 'flash_policy', 'program_pending', 'erase_pending', 'bad_count'])
def test_only_already_quiescent_current_models_can_supply_the_fence(context, failure):
    state = context['state']
    if failure == 'coherence': state['coherent_memory'] = False
    elif failure == 'coherence_int': state['coherent_memory'] = 1
    elif failure == 'pending': state['pending_flash_restores'] = 1
    elif failure == 'dma_active': state['dma']['global_status'] = 1
    elif failure == 'dma_started': state['dma']['accepted_dma_starts'] = 1
    elif failure == 'dma_count': state['dma']['global_status_reads'] = 0
    elif failure == 'dma_width': state['dma']['global_status_access_width'] = 2
    elif failure == 'flash_state': state['flash']['state'] = 'AMD_PROGRAM'
    elif failure == 'flash_policy': state['flash']['policy'] = []
    elif failure == 'program_pending': state['flash']['program_requests'] += 1
    elif failure == 'erase_pending': state['flash']['erase_requests'] += 1
    else: state['flash']['programmed_halfwords'] = True
    with pytest.raises(Trap): issue(context)
    assert context['model'].snapshot()['admitted_reads'] == 0


@pytest.mark.parametrize('failure', ['irq', 'order', 'sp', 'register', 'r0', 'flags', 'code', 'missing_store',
                                   'uncommitted_store', 'bus_changed'])
def test_pending_tail_is_exact_and_store_must_be_observed_and_committed(context, failure):
    issue(context)
    if failure in ('irq', 'order', 'sp', 'register', 'r0', 'flags', 'code'):
        if failure == 'register': context['regs'][8] = 1
        if failure == 'code': context['sram'][fence.STORE_PC - 0x40000000] ^= 1
        args = dict(sp=context['sp'] + 4) if failure == 'sp' else (
            dict(r0=1) if failure == 'r0' else dict(cpsr=0x600000F3) if failure == 'flags' else {})
        with pytest.raises(Trap):
            step(context, 0x18 if failure == 'irq' else fence.MOV_PC if failure == 'order' else fence.STORE_PC, **args)
    else:
        step(context, fence.STORE_PC)
        if failure != 'missing_store':
            context['model'].observe_guest_write(fence.KNOWN_STORE, 4, 1, pc=fence.STORE_PC)
        if failure == 'bus_changed':
            struct.pack_into('<I', context['sram'], fence.KNOWN_STORE - 0x40000000, 1)
            step(context, fence.MOV_PC)
            context['state']['flash']['program_requests'] += 1
            with pytest.raises(Trap): step(context, fence.CLOBBER_PC)
        else:
            with pytest.raises(Trap): step(context, fence.MOV_PC)
    assert context['model'].sequence_pending


@pytest.mark.parametrize('failure', ['early', 'duplicate', 'address', 'width', 'value', 'pc', 'board'])
def test_only_one_exact_unrelated_native_ram_store_is_admitted(context, failure):
    issue(context)
    if failure != 'early': step(context, fence.STORE_PC)
    if failure == 'duplicate': context['model'].observe_guest_write(fence.KNOWN_STORE, 4, 1, pc=fence.STORE_PC)
    args = dict(address=fence.KNOWN_STORE, size=4, value=1, pc=fence.STORE_PC)
    if failure == 'address': args['address'] += 4
    if failure == 'width': args['size'] = 2
    if failure == 'value': args['value'] = 0
    if failure == 'pc': args['pc'] += 2
    with pytest.raises(Trap):
        if failure == 'board': context['model'].write_override(fence.ADDRESS, 2, 0, pc=fence.STORE_PC)
        else: context['model'].observe_guest_write(**args)


def test_repeat_requires_a_completed_discard_and_new_native_dma_read(context):
    model = complete(context)
    context['regs'][0], context['regs'][15] = fence.ADDRESS, fence.READ_PC
    with pytest.raises(Trap, match='new native global DMA'):
        issue(context)
    context['state']['dma']['global_status_reads'] += 1
    assert issue(context) == 0
    with pytest.raises(Trap): issue(context)
    for pc in fence.FOLLOWING_PCS:
        step(context, pc)
        if pc == fence.STORE_PC: guest_store(context)
    assert model.snapshot()['admitted_reads'] == model.snapshot()['completed_discards'] == 2


def test_constructor_rejects_bad_identity_callbacks_and_enable(context):
    with pytest.raises(ValueError): fence.OpaqueIdleEMIFenceRead(b'bad', **context['args'])
    with pytest.raises(ValueError): fence.OpaqueIdleEMIFenceRead(context['image'], enabled=1, **context['args'])
    with pytest.raises(ValueError): fence.OpaqueIdleEMIFenceRead(context['image'], **(context['args'] | dict(bus_snapshot=None)))


def external_image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    return load_unlocked(path)[0].data


def test_external_real_native_tail_and_metadata_owners_complete_without_host_store():
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_HOOK_CODE
    import unicorn.arm_const as arm
    from ot208.dma_idle import DMAIdleStatus
    from ot208.flash import NorFlash
    image = external_image()
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (fence.ADDRESS, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    for destination, source, size in ((fence.HELPER, fence.HELPER_SOURCE, fence.HELPER_SIZE),
                                      (fence.VENEER, fence.VENEER_SOURCE, fence.VENEER_SIZE)):
        cpu.mem_write(destination, image[source - 0x08000000:source - 0x08000000 + size])
    sp = 0x40007B9C
    cpu.mem_write(sp + 0x24, struct.pack('<I', fence.SAVED_RETURN))
    registers = [getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)]
    registers += [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    initial = [fence.ADDRESS, 0x303, 0x80000300, 0x34, 23, 0x13, 1, 0x4000612C,
               0, 0, 0x400079E0, 0x40007BD4, 0x40007BD4, sp, 0x40000E93]
    for register, value in zip(registers, initial): cpu.reg_write(register, value)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0xF3)
    dma, flash = DMAIdleStatus(), NorFlash()
    assert dma.read_override(0x80030000, 4) == 0
    model = fence.OpaqueIdleEMIFenceRead(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(registers[n]), bus_snapshot=lambda: dict(
            coherent_memory=True, pending_flash_restores=0, dma=dma.snapshot(), flash=flash.snapshot()), enabled=True)
    stores, read_values = [], []
    def read(cpu, access, address, size, value, user):
        if address == fence.ADDRESS:
            response = model.read_override(address, size, pc=cpu.reg_read(registers[15]), sp=sp)
            read_values.append(response)
            cpu.mem_write(address, struct.pack('<H', response))
    def write(cpu, access, address, size, value, user):
        model.observe_guest_write(address, size, value, pc=cpu.reg_read(registers[15]))
        stores.append((address, size, value))
    def code(cpu, pc, size, user):
        model.observe_instruction(pc, r0=cpu.reg_read(registers[0]), r1=cpu.reg_read(registers[1]),
            r2=cpu.reg_read(registers[2]), sp=cpu.reg_read(registers[13]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR))
        if pc == fence.CLOBBER_PC: cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(fence.READ_PC | 1, 0, count=4)
    assert read_values == [0] and stores == [(fence.KNOWN_STORE, 4, 1)]
    assert not model.sequence_pending and model.completed_discards == 1
    assert cpu.reg_read(registers[0]) == 0 and cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x400000F3
    assert cpu.mem_read(fence.KNOWN_STORE, 4) == b'\1\0\0\0'
    assert dma.reads == 1 and flash.state == 'ARRAY' and flash.program_requests == 0


def test_external_all_65536_bus_values_have_identical_native_tail_outputs():
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = external_image()
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0x40000000, 0xA000), (fence.ADDRESS, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(fence.HELPER, image[fence.HELPER_SOURCE - 0x08000000:
                                    fence.HELPER_SOURCE - 0x08000000 + fence.HELPER_SIZE])
    registers = [getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)]
    registers += [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    initial = [fence.ADDRESS, 0x303, 0x80000300, 0x34, 23, 0x13, 1, 0x4000612C,
               0, 0, 0x400079E0, 0x40007BD4, 0x40007BD4, 0x40007B9C, 0x40000E93]
    writes = []
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda c, access, address, size, value, user:
                 writes.append((address, size, value)))
    reference = None
    for value in range(0x10000):
        cpu.mem_write(fence.ADDRESS, struct.pack('<H', value))
        cpu.mem_write(fence.KNOWN_STORE, b'\0' * 4)
        for register, data in zip(registers, initial): cpu.reg_write(register, data)
        cpu.reg_write(arm.UC_ARM_REG_CPSR, 0xF3)
        writes.clear()
        cpu.emu_start(fence.READ_PC | 1, fence.CLOBBER_PC, count=3)
        result = tuple(cpu.reg_read(register) for register in registers) + (cpu.reg_read(arm.UC_ARM_REG_CPSR),)
        assert result[0] == 0 and result[-2] == fence.CLOBBER_PC and result[-1] == 0x400000F3
        assert writes == [(fence.KNOWN_STORE, 4, 1)]
        assert cpu.mem_read(fence.KNOWN_STORE, 4) == b'\1\0\0\0'
        if reference is None: reference = result
        assert result == reference
