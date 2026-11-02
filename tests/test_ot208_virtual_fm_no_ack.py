"""Bounded explicit serial NACK; no physical input or successful-device claim."""
from copy import deepcopy
import hashlib
import os
import struct

import pytest

from phoneemu.errors import Trap
from ot208 import virtual_fm_no_ack as virtual


SP = 0x2938C


def context(image, *, enabled=True):
    low, sram, live = bytearray(0x100000), bytearray(0xA000), bytearray(image)
    struct.pack_into('<I', sram, 0x6594, 0x29490)
    for offset, value in ((0xC, 0x5441534B), (0x24, virtual.STACK),
                          (0x30, virtual.STACK_SIZE), (0x5C, virtual.TASK_ENTRY)):
        struct.pack_into('<I', low, 0x29490 + offset, value)
    low[0x294A0:0x294A4] = b'MMI\0'
    for offset, value in {0x14: 0x20, 0x18: 0, 0x1C: 0x81, 0x20: 0xB7AA8,
        0x24: 0x080DB9E9, 0x2C: 0x0819089F, 0x30: 7, 0x34: 0, 0x38: 0x81,
        0x3C: 0x081A6533, 0x54: 0x081A6637, 0x5C: 0x080FBDAB,
        0x64: 0x080FB727, 0x6C: 0x081CDC73, 0x74: 0x08122FB7, 0x84: 0x081A5505}.items():
        struct.pack_into('<I', low, SP + offset, value)
    low[0xB7AA8] = 1
    regs = [virtual.ADDRESS, 13, 0x801200C0, 0x2000, 46, 0, 0x082305DC,
        0x40644, 0, 0, virtual.STACK, virtual.STACK + virtual.STACK_SIZE - 4,
        0x40001B75, SP, 0x080DB9E9, virtual.READ_PC]
    gpio = dict(registers={0x80120020: 0x2000, 0x801200E0: 0x2000,
        0x801200A0: 0, 0x801201A0: 5}, inputs={0x80120100: 0, 0x80120110: 0},
        accepted_writes=100, write_counter_origin='from-construction')
    history = [dict(address=a, width=w, value=v, pc=pc, direction='write')
        for a, w, v, pc in virtual.ADDRESS_WRITE_TAIL]
    def read(address, size):
        for base, data in ((0, low), (0x40000000, sram), (0x08000000, live)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('device/unbounded read is not proof')
    args = dict(memory_read=read, registers=lambda n: regs[n], gpio_snapshot=lambda: deepcopy(gpio),
        mmio_history=lambda: deepcopy(history))
    return dict(model=virtual.VirtualFMNoAck(image, enabled=enabled, **args), args=args,
        low=low, sram=sram, image=live, regs=regs, gpio=gpio, history=history)


@pytest.fixture
def c(monkeypatch):
    image = b'\xA5' * 0x400000
    monkeypatch.setattr(virtual, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    return context(image)


def issue(c, **changes):
    fields = dict(address=virtual.ADDRESS, width=2, pc=virtual.READ_PC, sp=c['regs'][13])
    fields.update(changes)
    return c['model'].read_override(**fields)


def step(c, index, **changes):
    c['regs'][0] = (0x4000, 0x4000, 0x4000, 1, 0x80000000, 1)[index]
    c['regs'][4], c['regs'][15] = 46 if index == 0 else 14, virtual.PATH[index]
    fields = dict(r0=c['regs'][0], r1=c['regs'][1], r2=c['regs'][2], sp=c['regs'][13],
        cpsr=(0x80000033, 0x20000033, 0x20000033, 0x33, 0x80000033, 0x33)[index])
    fields.update(changes)
    c['model'].observe_instruction(virtual.PATH[index], **fields)


def complete(c):
    assert issue(c) == 0x4000
    for index in range(len(virtual.PATH)):
        step(c, index)


def prepare(c, attempt):
    c['regs'][0], c['regs'][4], c['regs'][15] = virtual.ADDRESS, 46, virtual.READ_PC
    struct.pack_into('<I', c['low'], SP + 0x30, 8 - attempt)
    c['low'][0xB7AA9] = 1  # Fixture's intervening native known-byte store.
    c['gpio']['accepted_writes'] += len(virtual.ADDRESS_WRITE_TAIL)


def test_default_off_and_pure_capture_preflight_supply_no_input(c):
    disabled = context(bytes(c['image']), enabled=False)
    before = disabled['model'].snapshot(), bytes(disabled['low']), deepcopy(disabled['gpio'])
    disabled['model']._request(SP)
    assert issue(disabled) is None
    assert (disabled['model'].snapshot(), bytes(disabled['low']), disabled['gpio']) == before
    assert disabled['model'].snapshot()['physical_known_mask'] == 0


def test_one_virtual_known_bit_is_extracted_without_learning_other_lanes_or_writing_state(c):
    before = bytes(c['low']), bytes(c['sram']), bytes(c['image']), deepcopy(c['gpio'])
    complete(c)
    state = c['model'].snapshot()
    assert state['admitted_reads'] == state['completed_masks'] == 1
    assert state['modeled_known_mask'] == 0x4000 and state['modeled_unknown_mask'] == 0xBFFF
    assert state['physical_known_mask'] == 0 and not state['sequence_pending']
    assert state['records'][0]['native_extracted_value'] == 1
    assert before == (bytes(c['low']), bytes(c['sram']), bytes(c['image']), c['gpio'])


def test_seven_fresh_actual_native_prefixes_are_bounded_and_records_are_immutable(c):
    for attempt in range(1, 8):
        if attempt > 1: prepare(c, attempt)
        complete(c)
        assert c['model'].snapshot()['completed_masks'] == attempt
    state = c['model'].snapshot()
    state['records'][0]['virtual_pin46'] = 0
    assert c['model'].snapshot()['records'][0]['virtual_pin46'] == 1
    prepare(c, 8)
    with pytest.raises(Trap): issue(c)
    assert c['model'].snapshot()['admitted_reads'] == 7


def test_finite_startup_command_table_requires_every_exact_pair_caller_and_fresh_request(c):
    for command, (register, value, caller) in enumerate(virtual.STARTUP_WRITES, 1):
        for attempt in range(1, 8):
            if command > 1 or attempt > 1:
                prepare(c, attempt)
                for offset, word in ((0x34, register), (0x38, value), (0x5C, caller)):
                    struct.pack_into('<I', c['low'], SP + offset, word)
            complete(c)
            record = c['model'].snapshot()['records'][-1]
            assert (record['command_id'], record['command_attempt']) == (command, attempt)
            assert (record['requested_register'], record['requested_data'], record['native_caller_return']) == (register, value, caller)
    final = c['model'].snapshot()
    assert final['admitted_reads'] == final['completed_masks'] == 84
    assert final['fully_sampled_commands'] == final['native_command_limit'] == 12
    prepare(c, 1)
    with pytest.raises(Trap): issue(c)
    assert c['model'].snapshot() == final


@pytest.mark.parametrize('failure', ['old_command', 'skipped_command', 'wrong_data', 'wrong_return'])
def test_next_command_cannot_reuse_or_skip_a_native_startup_request(c, failure):
    for attempt in range(1, 8):
        if attempt > 1: prepare(c, attempt)
        complete(c)
    prepare(c, 1)
    register, value, caller = virtual.STARTUP_WRITES[1]
    if failure == 'old_command': register, value, caller = virtual.STARTUP_WRITES[0]
    elif failure == 'skipped_command': register, value, caller = virtual.STARTUP_WRITES[2]
    elif failure == 'wrong_data': value ^= 1
    else: caller += 2
    for offset, word in ((0x34, register), (0x38, value), (0x5C, caller)):
        struct.pack_into('<I', c['low'], SP + offset, word)
    with pytest.raises(Trap): issue(c)
    assert c['model'].snapshot()['admitted_reads'] == 7


@pytest.mark.parametrize('failure', ['width', 'pin', 'task', 'saved_helper', 'saved_serial', 'address',
    'register', 'data', 'retry_counter', 'busy', 'gpio_direction', 'clock', 'inversion', 'mux',
    'full_input', 'counter_type', 'code', 'missing_waveform', 'wrong_waveform', 'extra_gpio_store'])
def test_only_exact_first_native_write_request_can_supply_the_virtual_nack(c, failure):
    options = {}
    if failure == 'width': options['width'] = 4
    elif failure == 'pin': c['regs'][4] = 45
    elif failure == 'task': c['low'][0x294A0] = ord('L')
    elif failure in ('saved_helper', 'saved_serial', 'retry_counter', 'register', 'data'):
        off = dict(saved_helper=0x24, saved_serial=0x2C, retry_counter=0x30, register=0x34, data=0x38)[failure]
        c['low'][SP + off] ^= 1
    elif failure == 'address': c['history'][0]['value'] = 0x2000
    elif failure == 'busy': c['low'][0xB7AA8] = 0
    elif failure == 'gpio_direction': c['gpio']['registers'][0x80120020] |= 0x4000
    elif failure == 'clock': c['gpio']['registers'][0x801200E0] = 0
    elif failure == 'inversion': c['gpio']['registers'][0x801200A0] = 0x4000
    elif failure == 'mux': c['gpio']['registers'][0x801201A0] |= 0x1000
    elif failure == 'full_input': c['gpio']['inputs'][virtual.ADDRESS] = 0
    elif failure == 'counter_type': c['gpio']['accepted_writes'] = True
    elif failure == 'code': c['image'][0xE35FC] ^= 2
    elif failure == 'missing_waveform': c['history'].pop()
    elif failure == 'wrong_waveform': c['history'][0]['width'] = 4
    else: c['history'].append(dict(address=0x801200E4, width=2, value=0x2000,
        pc=0x0818F8F2, direction='write'))
    before = c['model'].snapshot(), bytes(c['low']), deepcopy(c['gpio'])
    with pytest.raises(Trap): issue(c, **options)
    assert before == (c['model'].snapshot(), bytes(c['low']), c['gpio'])


@pytest.mark.parametrize('failure', ['counter', 'native_store', 'skipped_attempt'])
def test_subsequent_input_cannot_reuse_a_stale_request_or_skip_native_failure(c, failure):
    complete(c); prepare(c, 2)
    if failure == 'counter': c['gpio']['accepted_writes'] = 100
    elif failure == 'native_store': c['low'][0xB7AA9] = 0
    else: struct.pack_into('<I', c['low'], SP + 0x30, 5)
    with pytest.raises(Trap): issue(c)
    assert c['model'].snapshot()['admitted_reads'] == 1


@pytest.mark.parametrize('failure', ['r0', 'flags', 'sp', 'unrelated_register', 'ram', 'gpio', 'write'])
def test_unknown_other_din_lanes_cannot_escape_before_the_complete_native_mask(c, failure):
    assert issue(c) == 0x4000
    options = {}
    if failure == 'r0': options['r0'] = 0x4001
    elif failure == 'flags': options['cpsr'] = 0x33
    elif failure == 'sp': options['sp'] = SP - 4
    elif failure == 'unrelated_register': c['regs'][8] = 1
    elif failure == 'ram': c['low'][SP] ^= 1
    elif failure == 'gpio': c['gpio']['accepted_writes'] += 1
    else:
        with pytest.raises(Trap): c['model'].observe_guest_write(0xB7AA9, 1, 1, pc=0x080DB9EA)
        with pytest.raises(Trap): c['model'].write_override(0x80120020, 2, 1, pc=0x080E3542)
        return
    with pytest.raises(Trap): step(c, 0, **options)
    assert c['model'].sequence_pending


def test_held_observer_baseline_is_labelled_and_requires_fresh_later_native_stores(c):
    c['gpio'].update(accepted_writes=0, write_counter_origin='observer-installation-baseline')
    complete(c)
    assert c['model'].snapshot()['records'][0]['actual_gpio_write_epoch'] == 0
    assert c['model'].snapshot()['records'][0]['gpio_write_counter_origin'] == 'observer-installation-baseline'
    prepare(c, 2); complete(c)
    assert c['model'].snapshot()['records'][1]['actual_gpio_write_epoch'] == 33


def test_compact_trace_preserves_full_diagnostics_without_copying_lifetime_record_history(c):
    assert c['model'].trace_snapshot()['latest_record'] is None
    complete(c)
    full = c['model'].snapshot()
    class NoLifetimeCopy(list):
        def __deepcopy__(self, memo):
            raise AssertionError('compact trace must not copy complete lifetime history')
    original = c['model']._records
    c['model']._records = NoLifetimeCopy(original)
    compact = c['model'].trace_snapshot()
    assert 'records' not in compact and compact['record_count'] == 1
    assert compact['latest_record'] == full['records'][-1]
    compact['latest_record']['virtual_pin46'] = 0
    assert c['model']._records[-1]['virtual_pin46'] == 1
    c['model']._records = original
    assert c['model'].snapshot() == full
    assert c['model'].snapshot(include_records=False) == c['model'].trace_snapshot()


def test_trace_record_selection_is_explicit_and_does_not_change_runtime_evidence(c):
    before = c['model'].snapshot()
    with pytest.raises(ValueError): c['model'].snapshot(include_records=1)
    assert c['model'].snapshot() == before


def test_prepared_rmw_probes_remain_strict_until_explicit_selection_at_a_complete_boundary(c):
    assert c['model'].snapshot()['startup_rmw_probes_enabled'] is False
    assert c['model'].snapshot()['native_command_limit'] == 12
    before = bytes(c['low']), deepcopy(c['gpio'])
    c['model'].configure_startup_rmw_probes(enabled=True)
    assert c['model'].snapshot()['native_command_limit'] == 36
    assert c['model'].snapshot()['admitted_reads'] == 0
    assert before == (bytes(c['low']), c['gpio'])
    assert issue(c) == 0x4000
    with pytest.raises(Trap): c['model'].configure_startup_rmw_probes(enabled=False)
    with pytest.raises(ValueError): c['model'].configure_startup_rmw_probes(enabled=1)
    assert c['model'].snapshot()['startup_rmw_probes_enabled']


def test_remaining_plan_is_finite_default_diagnostic_and_requires_completed_earlier_phase(c):
    m = c['model']
    assert not m.snapshot()['remaining_startup_probes_enabled']
    with pytest.raises(Trap): m.configure_remaining_startup_probes(enabled=True)
    with pytest.raises(ValueError): m.configure_remaining_startup_probes(enabled=1)
    m.configure_startup_rmw_probes(enabled=True)
    m.configure_remaining_startup_probes(enabled=True)
    with pytest.raises(Trap): m.configure_startup_rmw_probes(enabled=False)
    assert m.snapshot()['native_command_limit'] == 375 and m.snapshot()['admitted_reads'] == 0
    assert len(virtual.REMAINING_STARTUP_REQUESTS) == 339
    for index, register, value, caller in ((0, 0x14, 0x87, 0x080FB72F),
                                         (1, 0x3A, 0xFF, 0x080FB737),
                                         (2, 0x3E, 0x12, 0x080FB73F)):
        plan = virtual.REMAINING_STARTUP_REQUESTS[index]
        assert (plan['register'], plan['value'], plan['chain'][0][0]) == (register, value, caller)


def prepared_remaining_frame(c, *, measurement=False):
    """Independent captured/prologue-derived request fixture, with old history."""
    m = c['model']
    m.configure_startup_rmw_probes(enabled=True)
    m.configure_remaining_startup_probes(enabled=True)
    if not measurement:
        sp, samples = 0x29394, 252
        words = {0x24: 0x080DB9E9, 0x2C: 0x0819089F, 0x30: 7, 0x34: 0x14,
            0x38: 0x87, 0x3C: 0x081A6533, 0x54: 0x081A6637, 0x5C: 0x080FB72F,
            0x64: 0x081CDC73, 0x6C: 0x08122FB7, 0x7C: 0x081A5505}
    else:
        sp, samples = 0x29344, 273
        words = {0x24: 0x080DB9E9, 0x2C: 0x080E45DD, 0x34: 7, 0x38: 0x48,
            0x3C: 0xB7AA8, 0x44: 0x080FB709, 0x48: 0x48, 0x4C: 0x80, 0x50: 0x80,
            0x54: 0x080FBA73, 0x5C: 0x081A6695, 0x6C: 0x081A6619,
            0x7C: 0x080FB6C9, 0x84: 0x080FBCE1, 0x94: 7600,
            0xAC: 0x080FB743, 0xB4: 0x081CDC73, 0xBC: 0x08122FB7, 0xCC: 0x081A5505}
    m._reads = m._completed = samples
    m._records = [dict(prior_sample=n) for n in range(samples)]
    m._last_write_epoch = 67
    c['regs'][13] = sp
    c['low'][0xB7AA9] = 1
    for offset, value in words.items(): struct.pack_into('<I', c['low'], sp + offset, value)
    return sp, samples


@pytest.mark.parametrize('measurement', [False, True])
def test_actual_post_initialization_and_measurement_frames_preserve_existing_epochs(c, measurement):
    sp, samples = prepared_remaining_frame(c, measurement=measurement)
    prior, before = deepcopy(c['model'].snapshot()['records']), c['model'].snapshot()
    c['model']._request(sp)  # Pure proof must not issue a pin sample.
    assert c['model'].snapshot() == before
    complete(c)
    state = c['model'].snapshot()
    assert state['completed_masks'] == samples + 1 and state['records'][:-1] == prior
    assert state['records'][-1]['requested_register'] == (0x48 if measurement else 0x14)
    assert not c['model'].sequence_pending
    assert sp + len(c['model']._frame) <= virtual.STACK + virtual.STACK_SIZE


@pytest.mark.parametrize('failure', ['caller', 'register', 'data', 'frequency', 'oscillator'])
def test_remaining_startup_rejects_changed_semantic_request_and_measurement_context(c, failure):
    measurement = failure in ('frequency', 'oscillator')
    sp, samples = prepared_remaining_frame(c, measurement=measurement)
    if failure == 'caller': c['low'][sp + 0x5C] ^= 2
    elif failure == 'register': c['low'][sp + 0x34] ^= 1
    elif failure == 'data': c['low'][sp + 0x38] ^= 1
    elif failure == 'frequency': c['low'][sp + 0x94] ^= 1
    else: c['low'][0xACDA0] = 1
    before = c['model'].snapshot()
    with pytest.raises(Trap): issue(c)
    assert c['model'].snapshot() == before and before['admitted_reads'] == samples


def test_remaining_startup_does_not_admit_generic_id_or_another_command_after_375_requests(c):
    prepared_remaining_frame(c)
    c['model']._reads = c['model']._completed = 2625
    with pytest.raises(Trap): issue(c)
    assert c['model'].snapshot()['admitted_reads'] == 2625


def test_real_unlocked_native_mask_returns_and_stores_known_nack_without_rom_patch():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as ar
    image = load_unlocked(path)[0].data
    c, cpu = context(image), Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for base, size, data in ((0, 0x100000, c['low']), (0x40000000, 0xA000, c['sram']),
                            (0x08000000, 0x400000, image), (0x80120000, 0x1000, bytes(0x1000))):
        cpu.mem_map(base, size); cpu.mem_write(base, bytes(data))
    ids = [getattr(ar, f'UC_ARM_REG_R{n}') for n in range(13)] + [ar.UC_ARM_REG_SP, ar.UC_ARM_REG_LR, ar.UC_ARM_REG_PC]
    for r, value in zip(ids, c['regs']): cpu.reg_write(r, value)
    m, stores, stopped = c['model'], [], []
    m._read, m._regs = cpu.mem_read, lambda n: cpu.reg_read(ids[n])
    def read(uc, access, address, size, value, user):
        result = m.read_override(address, size, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
        assert result == 0x4000
        cpu.mem_write(address, result.to_bytes(size, 'little'))
    def write(uc, access, address, size, value, user):
        if m.sequence_pending: m.observe_guest_write(address, size, value, pc=cpu.reg_read(ids[15]))
        stores.append((address, size, value, cpu.reg_read(ids[15])))
    def code(uc, pc, size, user):
        if m.sequence_pending:
            m.observe_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
                r2=cpu.reg_read(ids[2]), cpsr=cpu.reg_read(ar.UC_ARM_REG_CPSR), sp=cpu.reg_read(ids[13]))
        if pc == 0x080DB9EC: stopped.append(pc); cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=virtual.ADDRESS, end=virtual.ADDRESS + 1)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.reg_write(ar.UC_ARM_REG_CPSR, 0x80000033)
    cpu.emu_start(virtual.READ_PC | 1, 0, count=30)
    assert stopped == [0x080DB9EC] and stores == [(0xB7AA9, 1, 1, 0x080DB9EA)]
    assert m.snapshot()['completed_masks'] == 1 and cpu.reg_read(ids[0]) == 1
    assert bytes(cpu.mem_read(0x08000000, 0x400000)) == image


@pytest.mark.parametrize('scope', ['first-command', 'startup-direct-writes', 'startup-prepared-rmw', 'remaining-startup'])
def test_real_native_serial_write_runs_all_seven_nacks_stop_sequences_and_failure_return(scope):
    """Actual ROM bus/calculation paths; the remaining phase has unit timing boundaries."""
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    from collections import deque
    from ot208.variant import load_unlocked
    from ot208.gpio import GPIO
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as ar
    image = load_unlocked(path)[0].data
    c, cpu, gpio = context(image), Uc(UC_ARCH_ARM, UC_MODE_ARM), GPIO()
    for address, value in c['gpio']['registers'].items(): gpio.registers[address] = value
    if scope == 'remaining-startup': c['low'][0x8411] = 0xFF
    for base, size, data in ((0, 0x100000, c['low']), (0x40000000, 0xA000, c['sram']),
                            (0x08000000, 0x400000, image), (0x80120000, 0x1000, bytes(0x1000))):
        cpu.mem_map(base, size); cpu.mem_write(base, bytes(data))
    ids = [getattr(ar, f'UC_ARM_REG_R{n}') for n in range(13)] + [ar.UC_ARM_REG_SP, ar.UC_ARM_REG_LR, ar.UC_ARM_REG_PC]
    for r, value in zip(ids, c['regs']): cpu.reg_write(r, value)
    for n, value in {0: 0, 1: 0x81, 3: 0x081CDC6B, 4: 1, 5: 0x29414,
                    6: 1, 7: 0x770B, 13: SP + 0x58, 14: 0x081A6637}.items():
        cpu.reg_write(ids[n], value)
    count, begin, end, budget = 7, 0x081A6519, 0x081A6636, 30000
    if scope in ('startup-direct-writes', 'startup-prepared-rmw'):
        cpu.reg_write(ids[13], SP + 0x68)
        cpu.reg_write(ids[14], 0x080FB727)
        count, begin, end, budget = 84, 0x080FBDA1, 0x080FBE08, 2000000
        if scope == 'startup-prepared-rmw':
            count, end, budget = 252, 0x080FB726, 6000000
    if scope == 'remaining-startup':
        cpu.reg_write(ids[13], SP + 0x70)
        cpu.reg_write(ids[14], 0x081CDC73)
        count, begin, end, budget = 2625, 0x080FB721, 0x081CDC86, 13000000
    history, stores, branches, stops, completed = deque(maxlen=64), [], [], [], []
    m = virtual.VirtualFMNoAck(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), gpio_snapshot=gpio.snapshot,
        mmio_history=lambda: list(history), enabled=True)
    if scope in ('startup-prepared-rmw', 'remaining-startup'):
        m.configure_startup_rmw_probes(enabled=True)
    if scope == 'remaining-startup': m.configure_remaining_startup_probes(enabled=True)
    sleep_requests = []
    busy_wait_requests = []
    def read(uc, access, address, size, value, user):
        pc, sp = cpu.reg_read(ids[15]), cpu.reg_read(ids[13])
        result = m.read_override(address, size, pc=pc, sp=sp)
        if result is None: result = gpio.read(address, size)
        cpu.mem_write(address, result.to_bytes(size, 'little'))
        history.append(dict(address=address, width=size, value=result, pc=pc, direction='read'))
    def write(uc, access, address, size, value, user):
        pc = cpu.reg_read(ids[15])
        if m.sequence_pending: m.observe_guest_write(address, size, value, pc=pc)
        if 0x80120000 <= address < 0x80121000:
            gpio.write(address, size, value)
            history.append(dict(address=address, width=size, value=value, pc=pc, direction='write'))
        if address == 0xB7AA9: stores.append((pc, size, value))
    def code(uc, pc, size, user):
        if m.sequence_pending:
            m.observe_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
                r2=cpu.reg_read(ids[2]), cpsr=cpu.reg_read(ar.UC_ARM_REG_CPSR), sp=cpu.reg_read(ids[13]))
        if pc in (0x081908A4, 0x080E45E2): branches.append(cpu.reg_read(ids[0]))
        if pc == 0x081AB458: stops.append(pc)
        assert pc != 0x081A87DC, 'a virtual NACK must not admit the native receive-byte path'
        if scope == 'remaining-startup' and pc == 0x081D4458:
            # Unit-only scheduling boundary: the FM caller ignores the sleep's
            # result and next sets R0=3. The emulator still executes its RTOS.
            assert cpu.reg_read(ids[0]) == 2
            sleep_requests.append(2)
            cpu.reg_write(ids[15], cpu.reg_read(ids[14]))
        if scope == 'remaining-startup' and pc == 0x080FB698:
            # The smaller initialization test above executes these real busy
            # waits. This scheduling-only fixture records and elides their time.
            busy_wait_requests.append(cpu.reg_read(ids[0]))
            cpu.reg_write(ids[15], cpu.reg_read(ids[14]))
        if pc == end: completed.append(pc); cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=0x80120000, end=0x80120FFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.reg_write(ar.UC_ARM_REG_CPSR, 0x33)
    try:
        cpu.emu_start(begin, 0, count=budget)
    except Exception as error:
        raise AssertionError(f'native FM fragment stopped at {cpu.reg_read(ids[15]):08X}, '
            f'CPSR={cpu.reg_read(ar.UC_ARM_REG_CPSR):08X}, samples={m.snapshot()["completed_masks"]}') from error
    assert completed == [end], (hex(cpu.reg_read(ids[15])), m.trace_snapshot(), sleep_requests)
    assert cpu.reg_read(ids[0]) == (1 if scope == 'remaining-startup' else 0)
    assert branches == [1] * count and stops == [0x081AB458] * count
    assert stores == [(0x080DB9EA, 1, 1)] * count
    assert m.snapshot()['admitted_reads'] == m.snapshot()['completed_masks'] == count
    if scope == 'startup-prepared-rmw':
        records = m.snapshot()['records']
        assert [row['request_kind'] for row in records[84:91]] == ['read-before-write'] * 7
        assert [row['request_kind'] for row in records[91:98]] == ['write-after-read'] * 7
        assert records[97]['requested_register'] == 0x2B and records[97]['requested_data'] == 0
        assert len(records) == 252 and records[0]['command_id'] == 1 and records[-1]['command_id'] == 36
    if scope == 'remaining-startup':
        assert sleep_requests == [2] * 32
        assert busy_wait_requests == [0x50, 0xC8]
        assert m.snapshot()['fully_sampled_commands'] == 375
        assert bytes(cpu.mem_read(0x8411, 1)) == b'\0'  # Native min over failure returns, not RF data.
    assert bytes(cpu.mem_read(0x08000000, 0x400000)) == image
    assert gpio.snapshot()['inputs'] == {0x80120100: 0, 0x80120110: 0}


def test_all_32768_other_lane_combinations_converge_under_the_real_native_bit_extraction():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path: pytest.skip('external unlocked firmware is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    import unicorn.arm_const as ar
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.mem_map(0x08000000, len(image)); cpu.mem_write(0x08000000, image)
    for scalar in range(0x10000):
        if not scalar & 0x4000: continue
        cpu.reg_write(ar.UC_ARM_REG_R0, scalar)
        cpu.reg_write(ar.UC_ARM_REG_R1, 0x76543210)
        cpu.reg_write(ar.UC_ARM_REG_R4, 46)
        cpu.reg_write(ar.UC_ARM_REG_CPSR, 0x80000033)
        cpu.emu_start(0x080E35FF, virtual.GATE_PC, count=10)
        assert cpu.reg_read(ar.UC_ARM_REG_R0) == 1
        assert cpu.reg_read(ar.UC_ARM_REG_R1) == 0x76543210
        assert cpu.reg_read(ar.UC_ARM_REG_R4) == 14
        assert cpu.reg_read(ar.UC_ARM_REG_CPSR) == 0x33
    assert bytes(cpu.mem_read(0x08000000, len(image))) == image
