"""Actual-image protocol fragments and labelled independent native contexts.

These fixtures are not a SIM-present phone boot. They construct the previously
proved driver frame in isolated RAM, then run original external instructions.
No card data or acceptance is inferred for a saved no-SIM runtime.
"""
from copy import deepcopy
import os
import struct

import pytest

from ot208 import virtual_sim_card as sim
from ot208 import virtual_sim_no_atr as cold
from ot208.variant import load_unlocked
from phoneemu.errors import Trap
from test_ot208_virtual_sim_no_atr import build_context, arm, failure_context, SP


@pytest.fixture(scope='module')
def image():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware is required')
    return load_unlocked(path)[0].data


@pytest.fixture
def context(image):
    c = build_context(image)
    c['model'] = sim.VirtualSIMCard(image, enabled=True, **c['args'])
    return c


def read(c, address, *, pc=0x0822C0A4, width=2):
    c['regs'][15] = pc
    return c['model'].read_override(address, width, pc=pc, sp=c['regs'][13])


def write(c, address, value, *, pc=0x0822C0AA, width=2):
    c['regs'][15] = pc
    return c['model'].write_override(address, width, value, pc=pc, sp=c['regs'][13])


def ready(c):
    arm(c)
    c['ticks'][0] = c['model'].next_deadline()
    c['model'].advance()


def drain_atr(c):
    assert read(c, sim.COUNT) == 2
    assert (read(c, sim.DATA), read(c, sim.DATA)) == (0x3B, 0)
    assert read(c, sim.COUNT) == 0


def command(c, header, data=b''):
    assert write(c, sim.COUNT, 1)
    assert write(c, sim.CONFIG, 0x203)
    assert write(c, sim.IRQEN, 0x19C)
    assert write(c, sim.TIDE, 0)
    assert write(c, sim.P3, header[4])
    for byte in header + data:
        assert write(c, sim.DATA, byte)
    assert write(c, sim.INS, header[1] | (0x100 if data else 0))


def test_default_is_off_and_never_consults_runtime_or_publishes_a_reset(image, context):
    def forbidden(*args, **kwargs):
        pytest.fail('disabled local card consulted a runtime callback')
    kwargs = dict.fromkeys(context['args'], forbidden)
    kwargs['on_activation'] = None
    owner = sim.VirtualSIMCard(image, **kwargs)
    before = owner.snapshot()
    assert owner.read_override(cold.BASE, 2, pc=cold.READ_PC, sp=SP) is None
    assert not owner.write_override(sim.DATA, 2, 0, pc=cold.WRITE_PC, sp=SP)
    owner.advance()
    assert owner.snapshot() == before
    assert owner.card.resets == owner.card.transactions == 0 and owner.next_deadline() is None


def test_actual_cold_token_then_fixed_virtual_deadline_produces_two_atr_bytes_once(context):
    c, owner = context, context['model']
    arm(c)
    deadline = owner.next_deadline()
    assert owner.card.resets == 0 and owner.snapshot()['rx'] == [] and c['irq'] == []
    c['ticks'][0] = deadline - 1
    owner.advance()
    assert owner.card.resets == 0 and c['irq'] == []
    c['ticks'][0] = deadline
    owner.advance()
    assert owner.snapshot()['rx'] == [0x3B, 0] and c['irq'] == [True]
    assert owner.card.resets == owner.snapshot()['atr_events'] == 1
    owner.advance()
    assert owner.card.resets == 1 and owner.next_deadline() is None
    assert read(c, sim.STATUS) == 2
    assert c['irq'] == [True]  # RXTIDE is a level, not cleared by STATUS.
    drain_atr(c)
    assert c['irq'] == [True, False]
    assert owner.snapshot()['t0_commands'] == 0 and c['activation'] == [dict(pc=cold.WRITE_PC, value=1)]


def test_repeated_advance_still_checks_exact_current_startup_fields(context):
    ready(context)
    owner = context['model']
    owner.advance()
    before = owner.snapshot()
    # Python equality alone admits True in place of the saved integer 1.
    context['state']['disable_writes'] = True
    with pytest.raises(Trap, match='authoritative owner'):
        owner.advance()
    context['state']['disable_writes'] = 1
    owner.advance()
    assert owner.snapshot() == before


@pytest.mark.parametrize('address,width', [(sim.DATA, 1), (sim.DATA, 4), (sim.DATA, True),
    (sim.STATUS, 2.0), (sim.BASE + 0x70, 2), (sim.BASE + 1, 2)])
def test_unknown_addresses_and_widths_remain_diagnostic(context, address, width):
    ready(context)
    before = context['model'].snapshot()
    with pytest.raises(Trap): read(context, address, width=width)
    assert context['model'].snapshot() == before


@pytest.mark.parametrize('address,value', [(sim.DATA, True), (sim.DATA, 256), (sim.CONFIG, 0x100),
    (sim.CONFIG, 0x800), (sim.IRQEN, 1), (sim.CONTROL, 5), (sim.STATUS, 0), (sim.COUNT, 0), (sim.BAUD, 0)])
def test_unimplemented_modes_and_unsafe_writes_do_not_create_card_work(context, address, value):
    ready(context)
    before = context['model'].snapshot()
    with pytest.raises(Trap): write(context, address, value)
    assert context['model'].snapshot() == before


def test_empty_data_read_does_not_invent_a_zero_byte(context):
    ready(context)
    drain_atr(context)
    before = context['model'].snapshot()
    with pytest.raises(Trap, match='received-byte window'): read(context, sim.DATA)
    assert context['model'].snapshot() == before


def test_late_activation_without_real_cold_prefix_cannot_adopt_a_saved_nosim_phone(context):
    c = context
    c['regs'][15] = cold.WRITE_PC
    assert not write(c, sim.CONTROL, 1, pc=cold.WRITE_PC)
    assert not c['model'].snapshot()['activation_epoch_started'] and c['irq'] == []


def test_local_t0_select_and_get_response_use_real_fifo_sw_words_and_bounded_refill(context):
    c, owner = context, context['model']
    ready(c)
    drain_atr(c)
    command(c, bytes.fromhex('a0a4000002'), bytes.fromhex('3f00'))
    assert owner.card.transactions == 0  # Prepared backend state is not committed early.
    c['ticks'][0] = owner.next_deadline()
    owner.advance()
    assert read(c, sim.STATUS) & sim.T0END
    assert (read(c, sim.SW1), read(c, sim.SW2)) == (0x9F, 22)
    assert owner.card.transactions == 1 and owner.card.selected == 0x3F00
    command(c, bytes.fromhex('a0c0000016'))
    c['ticks'][0] = owner.next_deadline()
    owner.advance()
    assert read(c, sim.COUNT) == 16 and not read(c, sim.STATUS) & sim.T0END
    result = bytes(read(c, sim.DATA) for _ in range(16))
    assert owner.next_deadline() > c['ticks'][0]
    assert read(c, sim.COUNT) == 0
    c['ticks'][0] = owner.next_deadline()
    owner.advance()
    assert read(c, sim.STATUS) & sim.T0END and read(c, sim.COUNT) == 6
    result += bytes(read(c, sim.DATA) for _ in range(6))
    assert result == owner.card.file_status(0x3F00)
    assert (read(c, sim.SW1), read(c, sim.SW2)) == (0x90, 0)
    assert owner.card.transactions == owner.snapshot()['t0_commands'] == 2
    assert read(c, sim.P3) == 0


@pytest.mark.parametrize('mutation', ['ins', 'p3', 'partial', 'extra', 'no-t0', 'unconsumed-atr'])
def test_malformed_t0_staging_cannot_commit_backend_or_produce_completion(context, mutation):
    c = context
    ready(c)
    if mutation != 'unconsumed-atr': drain_atr(c)
    assert write(c, sim.CONFIG, 0x203)
    assert write(c, sim.P3, 2 if mutation != 'p3' else 3)
    if mutation != 'unconsumed-atr':
        for value in bytes.fromhex('a0a40000023f00')[:6 if mutation == 'partial' else 7]:
            assert write(c, sim.DATA, value)
        if mutation == 'extra': assert write(c, sim.DATA, 0)
    if mutation == 'no-t0': assert write(c, sim.CONFIG, 3)
    before = c['model'].snapshot()
    with pytest.raises(Trap): write(c, sim.INS, 0x1A5 if mutation == 'ins' else 0x1A4)
    assert c['model'].snapshot() == before and c['model'].card.transactions == 0


def test_unsupported_authentication_returns_an_explicit_card_error_not_network_success(context):
    c, owner = context, context['model']
    ready(c)
    drain_atr(c)
    command(c, bytes.fromhex('a088000000'))
    c['ticks'][0] = owner.next_deadline()
    owner.advance()
    assert (read(c, sim.SW1), read(c, sim.SW2)) == (0x6D, 0)


def test_changed_passive_owner_or_clock_regression_cannot_publish_atr(context):
    c, owner = context, context['model']
    arm(c)
    c['state']['control_knowledge']['accepted_writes'] = 2
    c['ticks'][0] = owner.next_deadline()
    with pytest.raises(Trap): owner.advance()
    assert owner.card.resets == 0 and c['irq'] == []


def test_clock_regression_has_no_atr_or_irq_side_effect(context):
    c = context
    arm(c)
    c['ticks'][0] -= 1
    with pytest.raises(Trap, match='regressed'): c['model'].advance()
    assert c['model'].card.resets == 0 and c['irq'] == []


def test_interrupt_mask_preserves_latent_rx_and_status_reads_do_not_clear_fifo_levels(context):
    c = context
    ready(c)
    assert write(c, sim.IRQEN, 0)
    assert c['irq'] == [True, False] and read(c, sim.STATUS) == sim.RX
    assert read(c, sim.STATUS) == sim.RX and read(c, sim.COUNT) == 2
    assert write(c, sim.IRQEN, sim.RX)
    assert c['irq'] == [True, False, True]
    drain_atr(c)
    assert c['irq'] == [True, False, True, False]


def test_one_t0_end_is_read_clear_while_card_status_words_remain_retained(context):
    c = context
    ready(c)
    drain_atr(c)
    command(c, bytes.fromhex('a0a4000002'), bytes.fromhex('3f00'))
    c['ticks'][0] = c['model'].next_deadline()
    c['model'].advance()
    assert c['irq'][-1] is True
    assert read(c, sim.STATUS) == sim.T0END
    assert read(c, sim.STATUS) == 0 and c['irq'][-1] is False
    assert (read(c, sim.SW1), read(c, sim.SW2)) == (0x9F, 22)


def test_bounded_tx_and_command_count_do_not_turn_overflow_into_success(context):
    c = context
    ready(c)
    drain_atr(c)
    assert write(c, sim.CONFIG, 0x203)
    for byte in range(sim.FIFO_CAPACITY): assert write(c, sim.DATA, byte)
    before = c['model'].snapshot()
    with pytest.raises(Trap): write(c, sim.DATA, 0)
    assert c['model'].snapshot() == before
    assert write(c, sim.COUNT, 1)
    for byte in bytes.fromhex('a0a40000023f00'): assert write(c, sim.DATA, byte)
    assert write(c, sim.P3, 2)
    c['model']._commands = sim.MAX_COMMANDS  # Labelled finite-bound metadata negative.
    before = c['model'].snapshot()
    with pytest.raises(Trap): write(c, sim.INS, 0x1A4)
    assert c['model'].snapshot() == before and c['model'].card.transactions == 0


def test_deactivation_requires_a_real_zero_and_retains_card_files_without_reactivation_credit(context):
    c, owner = context, context['model']
    ready(c)
    drain_atr(c)
    files = deepcopy(owner.card.files)
    assert write(c, sim.IRQEN, sim.SIMOFF)
    assert write(c, sim.CONTROL, 0)
    assert owner.snapshot()['deactivations'] == 0
    c['ticks'][0] = owner.next_deadline()
    owner.advance()
    assert read(c, sim.STATUS) == sim.SIMOFF and not owner.snapshot()['powered']
    assert owner.card.files == files
    with pytest.raises(Trap): write(c, sim.CONTROL, 1)
    assert owner.card.resets == 1  # No new token from retained SIMON state.


def test_snapshot_detaches_visible_bytes_registers_and_history(context):
    ready(context)
    owner = context['model']
    state, before = owner.snapshot(), owner.snapshot()
    state['rx'].clear()
    state['registers'].clear()
    state['recent'].append({'fixture': 'changed outside owner'})
    assert owner.snapshot() == before


@pytest.mark.parametrize('phase', ['unissued', 'atr', 'pending-t0', 'completed-t0'])
def test_pure_archive_validation_preserves_all_controller_and_backend_state(context, phase):
    c, owner = context, context['model']
    if phase != 'unissued': ready(c)
    if 't0' in phase:
        drain_atr(c)
        command(c, bytes.fromhex('a0a4000002'), bytes.fromhex('3f00'))
    if phase == 'completed-t0':
        c['ticks'][0] = owner.next_deadline()
        owner.advance()
    before = owner.snapshot(), list(c['irq']), deepcopy(owner.card.files)
    owner.validate_state()
    assert (owner.snapshot(), c['irq'], owner.card.files) == before


@pytest.mark.parametrize('mutation', ['rx-byte', 'count-bool', 'backend-reset', 'file-size',
    'register-bool', 'missing-proof', 'missing-store', 'deadline-bool'])
def test_archive_validation_rejects_incomplete_or_untyped_live_card_state(context, mutation):
    c, owner = context, context['model']
    ready(c)
    if mutation == 'rx-byte': owner._rx[0] = 256
    elif mutation == 'count-bool': owner._commands = True
    elif mutation == 'backend-reset': owner.card.resets = 0
    elif mutation == 'file-size': owner.card.files[0x2FE2] = b''
    elif mutation == 'register-bool': owner._registers[sim.IRQEN] = True
    elif mutation == 'missing-proof': owner._active_proof = None
    elif mutation == 'missing-store': owner._board_store = False
    else:
        drain_atr(c)
        command(c, bytes.fromhex('a0a4000002'), bytes.fromhex('3f00'))
        owner._scheduled['deadline'] = True
    irq = list(c['irq'])
    with pytest.raises(ValueError): owner.validate_state()
    assert c['irq'] == irq


def test_original_native_irq_handler_consumes_atr_and_reaches_its_own_success_event(image):
    """Explicit isolated native frame; stops before the actual RTOS call.

    No caller is bypassed in production and no guest event is injected here.
    """
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn import arm_const as a
    c = build_context(image)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, data in ((0, c['low']), (0x40000000, c['sram']), (0x08000000, image), (sim.BASE, bytes(0x1000))):
        cpu.mem_map(base, len(data))
        cpu.mem_write(base, bytes(data))
    ids = [getattr(a, 'UC_ARM_REG_R' + str(n)) for n in range(13)] + [a.UC_ARM_REG_SP, a.UC_ARM_REG_LR, a.UC_ARM_REG_PC]
    owner = sim.VirtualSIMCard(image, enabled=True, **dict(c['args'],
        memory_read=cpu.mem_read, registers=lambda n: cpu.reg_read(ids[n])))
    stop, io = [cold.POST_PC], []
    def reading(uc, access, address, width, value, user):
        result = owner.read_override(address, width, pc=uc.reg_read(ids[15]), sp=uc.reg_read(ids[13]))
        assert result is not None
        io.append(('read', address, width, result, uc.reg_read(ids[15])))
        uc.mem_write(address, result.to_bytes(width, 'little'))
    def writing(uc, access, address, width, value, user):
        if sim.BASE <= address < sim.BASE + 0x1000:
            assert owner.write_override(address, width, value, pc=uc.reg_read(ids[15]), sp=uc.reg_read(ids[13]))
            owner.observe_guest_write(address, width, value, pc=uc.reg_read(ids[15]))
            io.append(('write', address, width, value, uc.reg_read(ids[15])))
    def instruction(uc, pc, width, user):
        if owner.sequence_pending:
            owner.observe_instruction(pc, r0=uc.reg_read(ids[0]), r1=uc.reg_read(ids[1]), r2=uc.reg_read(ids[2]),
                cpsr=uc.reg_read(a.UC_ARM_REG_CPSR), sp=uc.reg_read(ids[13]))
        if pc == stop[0]: uc.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, reading, begin=sim.BASE, end=sim.BASE + 0xFFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, writing)
    cpu.hook_add(UC_HOOK_CODE, instruction)
    cpu.reg_write(a.UC_ARM_REG_CPSR, 0x80000033)
    for reg, value in zip(ids, c['regs']): cpu.reg_write(reg, value)
    cpu.emu_start(cold.READ_PC | 1, 0, count=10)
    assert owner.snapshot()['activation_epoch_started'] and owner.next_deadline() is not None
    failure_context(c)
    c['low'][0x67CC7] = 1  # Declared native WAIT_ATR context, not a runtime patch.
    struct.pack_into('<I', c['low'], 0x67D18, 0x1FD00)
    cpu.mem_write(0, bytes(c['low']))
    cpu.mem_write(0x40000000, bytes(c['sram']))
    for reg, value in zip(ids, c['regs']): cpu.reg_write(reg, value)
    cpu.reg_write(ids[13], 0x40006980)
    cpu.reg_write(a.UC_ARM_REG_CPSR, 0x33)
    c['ticks'][0] = owner.next_deadline()
    owner.advance()
    stop[0] = 0x0822BEC6
    cpu.emu_start(cold.FAILURE_ENTRY | 1, 0, count=200)
    assert cpu.reg_read(ids[15]) == stop[0]
    assert [row[3:] for row in io if row[0] == 'read' and row[1] == sim.DATA] == [(0x3B, 0x0822BE2A), (0, 0x0822BE68)]
    assert bytes(cpu.mem_read(0x67CC8, 1)) == b'\x04'  # Original zero-extra-ATR native result.
    assert tuple(cpu.reg_read(ids[n]) for n in (0, 1, 2)) == (0x1FD00, 1, 0)
    assert owner.snapshot()['atr_events'] == 1 and owner.snapshot()['data_reads'] == 2
    assert owner.card.transactions == 0 and c['irq'] == [True, False]
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
