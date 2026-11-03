"""Actual prestate, explicitly constructed virtual-zero prefix; no live off claim."""
from copy import deepcopy

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from ot208.opaque_afe_shutdown_clear import (OpaqueAFEShutdownClear, ADDRESS, READ_PC,
    STORE_PC, FRAME_SP, FLAG_ADDRESS, FLAG_PC, PATH, GATE_PC)
from tests.test_ot208_commanded_shutdown import actual, f as commanded


REGS = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
    arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)


def cpu_for(f):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image),
                          (0x80000000, bytes(4096)), (0x80400000, bytes(4096)),
                          (0x80500000, bytes(4096))):
        cpu.mem_map(address, len(data))
        cpu.mem_write(address, bytes(data))
    cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x20000033)
    for reg, value in zip(REGS, f.regs):
        cpu.reg_write(reg, value)
    return cpu


@pytest.fixture
def f(commanded):
    f = commanded
    f.virtual = f.owner
    f.virtual.enabled = True
    # The whole analog0 is deliberately supplied by the candidate in this
    # isolated test. Neither the prestate nor MCU low5 imply physical zero.
    assert f.virtual.read_override(0x80500208, 2, pc=0x080D8EE8, sp=FRAME_SP) == 0
    cpu = cpu_for(f)
    writes = []
    def prefix_write(cpu, access, address, size, value, user):
        f.regs[:] = [cpu.reg_read(r) for r in REGS]
        args = dict(address=address, width=size, value=value, pc=f.regs[15], sp=f.regs[13])
        assert f.virtual.preflight_native_power_output(**args)
        assert f.power.write_override(address, size, value, pc=f.regs[15])
        f.virtual.observe_native_power_output(**args)
        writes.append((address, size, value, f.regs[15]))
    hook = cpu.hook_add(UC_HOOK_MEM_WRITE, prefix_write)
    cpu.emu_start(0x080D8EE9, READ_PC, count=16)
    cpu.hook_del(hook)
    assert writes == [(0x80000318, 2, 0x1000, 0x080D8EF2)]
    f.regs[:] = [cpu.reg_read(r) for r in REGS]
    f.prefix_flags = cpu.reg_read(arm.UC_ARM_REG_CPSR)
    assert f.prefix_flags == 0x80000033
    # Match the real shared AFE dictionary: the retained MCU analog bus word
    # is independent of the one AAFEON bit exercised by this isolated tail.
    f.backing = {ADDRESS: 1, 0x80500208: f.analog['authored_configuration_word']}
    f.kwargs = dict(memory_read=f.kwargs['memory_read'], registers=lambda n: f.regs[n],
        virtual_off_snapshot=f.virtual.snapshot, latest_operation_snapshot=lambda: f.operation,
        analog_power_snapshot=lambda: f.analog,
        afe_start_snapshot=lambda: deepcopy(f.afe) | {'shared_operation_bus_word': f.backing[ADDRESS]})
    f.owner = OpaqueAFEShutdownClear(f.image, f.backing, **f.kwargs)
    return f


def admit(f, **changes):
    return f.owner.read_override(**(dict(address=ADDRESS, width=2, pc=READ_PC, sp=FRAME_SP, r2=0) | changes))


def execute_tail(f, *, order='global-first'):
    cpu = cpu_for(f)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.prefix_flags)
    before = deepcopy((f.analog, f.operation, f.afe, f.virtual.snapshot()))
    f.owner.enabled = True
    assert admit(f) == 1
    cpu.mem_write(ADDRESS, b'\x01\0')
    def code(cpu, pc, width, user):
        f.regs[:] = [cpu.reg_read(r) for r in REGS]
        if pc == READ_PC:
            return
        f.owner.observe_instruction(pc, r0=f.regs[0], r1=f.regs[1], r2=f.regs[2],
            cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=f.regs[13])
    def write(cpu, access, address, size, value, user):
        f.regs[:] = [cpu.reg_read(r) for r in REGS]
        if address == ADDRESS:
            global_store = lambda: f.owner.observe_guest_write(address, size, value, pc=f.regs[15])
            board_store = lambda: f.owner.write_override(address, size, value, pc=f.regs[15], sp=f.regs[13])
            if order == 'global-first': global_store(); board_store()
            else: board_store(); global_store()
        else:
            f.owner.observe_guest_write(address, size, value, pc=f.regs[15])
            f.low[address:address + size] = value.to_bytes(size, 'little')
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.emu_start(READ_PC | 1, GATE_PC + 2, count=16)
    assert deepcopy((f.analog, f.operation, f.afe, f.virtual.snapshot())) == before
    return cpu


def test_disabled_and_pre_shutdown_delegate_without_inspection(f):
    f.owner._read = lambda *args: pytest.fail('disabled owner read guest')
    f.owner._regs = lambda *args: pytest.fail('disabled owner read registers')
    before = f.owner.snapshot()
    assert admit(f) is None and f.owner.snapshot() == before
    f.owner.enabled = True
    f.owner._off = lambda: {'captured_native_power_output': None}
    assert admit(f) is None and not f.owner.snapshot()['issued']


@pytest.mark.parametrize('order', ['global-first', 'board-first'])
def test_native_tail_only_echoes_partial_bit0_and_clears_known_flag(f, order):
    low, sram, rom = bytes(f.low), bytes(f.sram), f.image
    cpu = execute_tail(f, order=order)
    state = f.owner.snapshot()
    assert state['completed'] and not state['sequence_pending']
    assert state['operation_partial_word'] == dict(representative=0, known_mask=1, unknown_mask=0xFFFE)
    expected = bytearray(low); expected[FLAG_ADDRESS] = 0
    assert bytes(cpu.mem_read(0, len(low))) == expected
    assert bytes(cpu.mem_read(0x40000000, len(sram))) == sram
    assert bytes(cpu.mem_read(0x08000000, len(rom))) == rom
    assert f.backing[ADDRESS] == 0
    assert cpu.reg_read(arm.UC_ARM_REG_PC) == GATE_PC + 2
    assert cpu.reg_read(arm.UC_ARM_REG_R1) == 0
    assert cpu.reg_read(arm.UC_ARM_REG_CPSR) == 0x60000033
    f.owner.validate_state()
    assert admit(f) is None
    assert not f.owner.write_override(ADDRESS, 2, 1, pc=STORE_PC, sp=FRAME_SP)


@pytest.mark.parametrize('bad', ['width', 'bool-width', 'pc', 'sp', 'r2', 'reg', 'code', 'copy',
    'flags', 'queue', 'AM', 'frame', 'input-budget', 'input-cycle', 'input-sha', 'w1s', 'w1s-sha',
    'clock', 'zero-proof', 'operation', 'operation-mask', 'bool-mask', 'analog', 'AFE', 'backing'])
def test_unsupported_or_stale_predecessors_are_atomic(f, bad):
    f.owner.enabled = True
    args = {}
    if bad == 'width': args['width'] = 4
    elif bad == 'bool-width': args['width'] = True
    elif bad == 'pc': args['pc'] = READ_PC + 2
    elif bad == 'sp': args['sp'] = FRAME_SP + 4
    elif bad == 'r2': args['r2'] = True
    elif bad == 'reg': f.regs[0] ^= 4
    elif bad == 'code':
        f.image = f.image[:0xD8EF8] + bytes([f.image[0xD8EF8] ^ 1]) + f.image[0xD8EF9:]
    elif bad == 'copy': f.sram[0x3200] ^= 1
    elif bad in ('flags', 'queue', 'AM'):
        f.low[dict(flags=FLAG_ADDRESS, queue=0x45B7C, AM=0x45BB4)[bad]] ^= 1
    elif bad == 'frame': f.sram[FRAME_SP - 0x40000000 + 4] ^= 1
    elif bad.startswith('input-'):
        if bad == 'input-budget': f.virtual._input = None
        elif bad == 'input-cycle': f.virtual._input['cycle_serial'] = 13
        else: f.virtual._input['source_history_sha256'] = '0' * 64
    elif bad == 'w1s': f.virtual._power_output['value'] = 0
    elif bad == 'w1s-sha': f.virtual._power_output['virtual_input_sha256'] = '0' * 64
    elif bad == 'clock': f.virtual._power_output['device_tick'] = 0
    elif bad == 'zero-proof': f.analog['captured_shutdown_zero']['proof']['device_tick'] += 100
    elif bad == 'operation': f.operation['cycle_serial'] = 11
    elif bad in ('operation-mask', 'bool-mask'):
        f.operation['operation']['operation_partial_word']['known_mask'] = 0 if bad == 'operation-mask' else True
    elif bad == 'analog': f.analog['partial_control_word']['unknown_mask'] = 0
    elif bad == 'AFE': f.afe['pending_engine_request'] = False
    else: f.backing[ADDRESS] = 0
    before, backing = f.owner.snapshot(), deepcopy(f.backing)
    with pytest.raises(Trap): admit(f, **args)
    assert f.owner.snapshot() == before and f.backing == backing


@pytest.mark.parametrize('bad', ['wrong-path', 'flags', 'register', 'extra-MMIO', 'extra-RAM', 'history', 'frame'])
def test_unknown_lanes_never_escape_during_sequence(f, bad):
    f.owner.enabled = True
    assert admit(f) == 1
    f.regs[1], f.regs[15] = 1, PATH[0]
    args = dict(pc=PATH[0], r0=f.regs[0], r1=1, r2=0, cpsr=f.prefix_flags, sp=FRAME_SP)
    if bad == 'wrong-path': args['pc'] += 2
    elif bad == 'flags': args['cpsr'] ^= 1 << 29
    elif bad == 'register': f.regs[6] = 1
    elif bad == 'history': f.analog['mcu_shutdown_zero_requests'] = 0
    elif bad == 'frame': f.sram[FRAME_SP - 0x40000000] ^= 1
    before, backing = f.owner.snapshot(), deepcopy(f.backing)
    with pytest.raises(Trap):
        if bad == 'extra-MMIO': f.owner.write_override(ADDRESS + 4, 2, 0, pc=STORE_PC, sp=FRAME_SP)
        elif bad == 'extra-RAM': f.owner.observe_guest_write(0x100, 1, 0, pc=PATH[0])
        else: f.owner.observe_instruction(**args)
    assert f.owner.snapshot() == before and f.backing == backing


def test_every_odd_unknown_upper15_value_converges_without_changing_memory(f):
    cpu = cpu_for(f)
    prefix = f.regs[:]
    converged = None
    stores = []
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda u, a, address, width, value, x:
                 stores.append((address, width, value, u.reg_read(arm.UC_ARM_REG_PC))))
    for upper in range(32768):
        value = 1 | upper << 1
        cpu.mem_write(ADDRESS, value.to_bytes(2, 'little'))
        cpu.mem_write(FLAG_ADDRESS, b'\1')
        cpu.reg_write(arm.UC_ARM_REG_CPSR, f.prefix_flags)
        for reg, scalar in zip(REGS, prefix): cpu.reg_write(reg, scalar)
        stores.clear()
        cpu.emu_start(READ_PC | 1, GATE_PC, count=16)
        current = tuple(cpu.reg_read(reg) for reg in REGS) + (cpu.reg_read(arm.UC_ARM_REG_CPSR),)
        if converged is None: converged = current
        assert current == converged
        assert stores == [(ADDRESS, 2, value & 0xFFFE, STORE_PC), (FLAG_ADDRESS, 1, 0, FLAG_PC)]
    assert converged[1] == 0 and converged[-1] == 0x60000033


@pytest.mark.parametrize('bad', [None, 0, 1, 'yes'])
def test_constructor_enable_is_boolean(f, bad):
    with pytest.raises(ValueError): OpaqueAFEShutdownClear(f.image, f.backing, **f.kwargs, enabled=bad)


def test_unissued_state_cannot_contain_invented_store_history(f):
    f.owner.validate_state()
    f.owner._global_store = True
    with pytest.raises(ValueError): f.owner.validate_state()


def at_native_store(f):
    f.owner.enabled = True
    assert admit(f) == 1
    for index in range(3):
        f.regs[1], f.regs[15] = (1 if index == 0 else 0), PATH[index]
        f.owner.observe_instruction(PATH[index], r0=ADDRESS, r1=f.regs[1], r2=0,
            cpsr=(0x80000033, 0x60000033, 0x40000033)[index], sp=FRAME_SP)


@pytest.mark.parametrize('side', ['Board', 'global'])
def test_one_store_observer_cannot_publish_or_allow_the_unknown_path_to_continue(f, side):
    at_native_store(f)
    if side == 'Board':
        assert f.owner.write_override(ADDRESS, 2, 0, pc=STORE_PC, sp=FRAME_SP)
    else:
        f.owner.observe_guest_write(ADDRESS, 2, 0, pc=STORE_PC)
    assert f.backing[ADDRESS] == 1 and f.owner.snapshot()['operation_partial_word'] is None
    f.regs[15] = FLAG_PC
    before = f.owner.snapshot()
    with pytest.raises(Trap):
        f.owner.observe_instruction(FLAG_PC, r0=ADDRESS, r1=0, r2=0, cpsr=0x40000033, sp=FRAME_SP)
    assert f.owner.snapshot() == before and f.backing[ADDRESS] == 1


@pytest.mark.parametrize('side', ['Board', 'global'])
def test_duplicate_store_observation_never_supplies_the_other_side(f, side):
    at_native_store(f)
    if side == 'Board':
        action = lambda: f.owner.write_override(ADDRESS, 2, 0, pc=STORE_PC, sp=FRAME_SP)
    else:
        action = lambda: f.owner.observe_guest_write(ADDRESS, 2, 0, pc=STORE_PC)
    action()
    before = f.owner.snapshot()
    with pytest.raises(Trap): action()
    assert f.owner.snapshot() == before and f.backing[ADDRESS] == 1


@pytest.mark.parametrize('bad', ['width', 'pc', 'address', 'value', 'bool-width'])
def test_wrong_native_same_port_output_is_atomic(f, bad):
    at_native_store(f)
    args = dict(address=ADDRESS, width=2, value=0, pc=STORE_PC, sp=FRAME_SP)
    args.update({'width': 4} if bad == 'width' else {'width': True} if bad == 'bool-width'
                else {bad: args[bad] + 2})
    before = f.owner.snapshot()
    with pytest.raises(Trap): f.owner.write_override(**args)
    assert f.owner.snapshot() == before and f.backing[ADDRESS] == 1
