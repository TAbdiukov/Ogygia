"""Bounded MCU-output fixtures, separate from native headset/ADC acceptance."""
from copy import deepcopy
from types import SimpleNamespace

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_WRITE
from unicorn import arm_const as arm

from phoneemu.errors import Trap
from ot208.voice_analog_bias_request import VoiceAnalogBiasRequest, ADDRESS, STORE_PC, CODE_START, CODE_SIZE, REFRESH_PC, REFRESH_ENTRY
from tests.test_ot208_virtual_headset import image, f as transport_fixture, qualify, complete_callback
from ot208.virtual_headset import SW_RECORD, DEFERRED_ACTIVE, MASK_SET, ACK


def ack(t, *, pc=0x080DD1BA):
    # Synthetic outputs at the actual observed native LISR ACK address.
    t.tick += 1
    if t.ram[SW_RECORD + 1] == 1:
        t.ram[DEFERRED_ACTIVE] = 1
    t.eint['mask'] |= 1
    t.owner.observe_eint_write(MASK_SET, 4, 1, pc=0x080DD120)
    t.ram[SW_RECORD + 1] = 0
    t.tick += 1
    return t.owner.observe_eint_write(ACK, 4, 1, pc=pc)


@pytest.fixture
def f(transport_fixture):
    t = transport_fixture
    t.owner.set_connected(True); t.owner.service(); ack(t); qualify(t); ack(t)
    # Explicit synthetic current outputs of AUX_EINT_HISR before its helper's
    # store. No guest state is imported or patched by the request component.
    t.ram[0x10685] = t.ram[0x45B2D] = 1
    f = SimpleNamespace(t=t, image=t.image, backing={ADDRESS: 0}, tick=t.tick + 1)
    f.regs = [0x032C0000, 0x20, 0x20, ADDRESS, 1, 0x45B24, 1, 0x0823BF9E, 0, 0,
              0x400065E0, 0x400069D4, 0x40001B51, 0x40006968, 0x40001B57, STORE_PC]
    f.frame = b''.join(v.to_bytes(4, 'little') for v in (0x1068C, 0x10684, 0x0823BF9E, 0x08185641))
    f.read = lambda a, n: f.frame if (a, n) == (f.regs[13], 16) else t.read(a, n)
    f.headset = lambda: t.owner.snapshot()
    f.owner = VoiceAnalogBiasRequest(f.image, f.backing, memory_read=lambda a, n: f.read(a, n),
        registers=lambda n: f.regs[n], headset_snapshot=lambda: f.headset(), device_clock=lambda: f.tick, enabled=True)
    return f


def write(f, **changes):
    values = dict(address=ADDRESS, width=2, value=0x20, pc=STORE_PC, sp=f.regs[13])
    values.update(changes)
    return f.owner.write_override(**values)


def test_verified_native_request_retains_output_without_bias_or_adc_result(f):
    before = bytes(f.t.ram), tuple(f.regs), f.t.owner.snapshot()
    assert write(f) and f.backing[ADDRESS] == 0x20
    assert (bytes(f.t.ram), tuple(f.regs), f.t.owner.snapshot()) == before
    state = f.owner.snapshot()
    assert state['mcu_bias_requests'] == 1 and state['pending_bias_request'] is True
    assert state['captured_requests'][0]['prior_authored_word'] == 0
    assert len(state['captured_requests'][0]['headset']['events'][0]['acknowledgements']) == 2
    assert 'no physical bias readback' in state['effects']
    f.owner.validate_state()


def test_pristine_disabled_owner_and_passive_zeros_supply_no_bus_behavior(f):
    strict = VoiceAnalogBiasRequest(f.image, f.backing, memory_read=f.read, registers=lambda n: f.regs[n],
        headset_snapshot=f.headset, device_clock=lambda: f.tick)
    assert strict.write_override(ADDRESS, 2, 0x20, pc=STORE_PC) is False
    assert strict.read_override(ADDRESS, 2) is None
    strict.validate_state()
    assert write(f, value=0) is False and f.owner.read_override(ADDRESS, 2) is None
    assert write(f, address=0x80400000) is False
    assert f.owner.snapshot()['captured_requests'] == [] and f.backing[ADDRESS] == 0


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=True), dict(value=1), dict(value=True),
    dict(pc=STORE_PC + 2), dict(sp=0x4000696C)])
def test_invalid_write_arguments_are_atomic(f, changes):
    before = f.owner.snapshot(), deepcopy(f.backing)
    with pytest.raises(Trap): write(f, **changes)
    assert (f.owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('bad', ['r1', 'r2', 'r3', 'r4', 'r5', 'pc', 'stack', 'frame', 'prior',
    'code', 'aux', 'deferred', 'accessory', 'clock', 'missing-headset', 'one-ack', 'no-timer', 'pending-bool'])
def test_invalid_native_sources_cannot_create_a_request(f, bad):
    if bad.startswith('r'): f.regs[int(bad[1:])] ^= 1
    elif bad == 'pc': f.regs[15] += 2
    elif bad == 'stack': f.regs[13] = 0x70000000
    elif bad == 'frame': f.frame = bytes(16)
    elif bad == 'prior': f.backing[ADDRESS] = 0x20
    elif bad == 'code': f.read = lambda a, n: bytes(n)
    elif bad == 'aux': f.t.ram[0x10685] = 0
    elif bad == 'deferred': f.t.ram[0x1013C] = 0
    elif bad == 'accessory': f.t.ram[0x45B2D] = 0
    elif bad == 'clock': f.tick = True
    elif bad == 'missing-headset': f.headset = lambda: None
    else:
        source = f.headset()
        if bad == 'one-ack': source['events'][0]['acknowledgements'].pop()
        elif bad == 'no-timer': source['events'][0]['qualifications'].pop()
        else: source['pending_event_ordinal'] = True
        f.headset = lambda: deepcopy(source)
    before = f.owner.snapshot(), deepcopy(f.backing)
    with pytest.raises(Trap): write(f)
    assert (f.owner.snapshot(), f.backing) == before


def test_current_return_identity_is_recorded_without_an_hle_caller_whitelist(f):
    f.regs[14] = 0x08012345  # Synthetic native veneer identity, not another executed call.
    assert write(f)
    assert f.owner.snapshot()['captured_requests'][0]['registers'][14] == 0x08012345


def test_request_snapshot_is_detached_and_no_read_clear_or_reassertion_is_supplied(f):
    write(f)
    detached = f.owner.snapshot(); detached['captured_requests'][0]['headset']['events'].clear()
    assert len(f.owner.snapshot()['captured_requests'][0]['headset']['events']) == 1
    before = f.owner.snapshot(), deepcopy(f.backing)
    for changes in ({}, dict(value=0)):
        with pytest.raises(Trap): write(f, **changes)
    with pytest.raises(Trap, match='readback'): f.owner.read_override(ADDRESS, 2)
    assert f.owner.read_override(0x80500108, 2) is None
    assert (f.owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('bad', ['backing', 'clock', 'register', 'hash', 'headset-hash', 'frame', 'extra', 'missing', 'current-headset'])
def test_saved_request_requires_complete_matching_native_history(f, bad):
    write(f); row = f.owner._requests[0]
    if bad == 'backing': f.backing[ADDRESS] = 0
    elif bad == 'clock': row['device_tick'] = False
    elif bad == 'register': row['registers'] = tuple([0] * 16)
    elif bad == 'hash': row['native_code_sha256'] = '0' * 64
    elif bad == 'headset-hash': row['headset_history_sha256'] = '0' * 64
    elif bad == 'frame': row['native_aux_frame'] = ()
    elif bad == 'extra': row['physical_ready'] = True
    elif bad == 'current-headset': f.headset = lambda: None
    else: f.owner._requests.clear()
    with pytest.raises(ValueError): f.owner.validate_state()


def test_later_actual_callback_progress_keeps_the_captured_prefix_unchanged(f):
    write(f); before = f.owner.snapshot()
    complete_callback(f.t, True); ack(f.t)
    f.t.ram[0x1013C] = 0; f.t.owner.service()
    f.owner.validate_state()
    assert f.owner.snapshot() == before


def test_original_native_strh_executes_one_request_and_no_other_write(f):
    # Isolated positive CPU fixture, not a reconstructed saved phone state.
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(0x08184000, 0x1000)
    uc.mem_write(0x08184000, f.image[0x184000:0x185000])
    uc.mem_map(0x80500000, 0x1000)
    ids = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
        arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
    uc.reg_write(arm.UC_ARM_REG_CPSR, 0xF3)
    for ident, value in zip(ids, f.regs): uc.reg_write(ident, value)
    f.owner._regs = lambda n: uc.reg_read(ids[n])
    before_read = f.read
    f.read = lambda a, n: bytes(uc.mem_read(a, n)) if a == CODE_START else before_read(a, n)
    writes = []
    def observe(u, kind, address, width, value, user):
        writes.append((address, width, value))
        assert f.owner.write_override(address, width, value, pc=u.reg_read(arm.UC_ARM_REG_PC),
                                      sp=u.reg_read(arm.UC_ARM_REG_SP))
    uc.hook_add(UC_HOOK_MEM_WRITE, observe)
    uc.emu_start(STORE_PC | 1, STORE_PC + 2, count=1)
    assert getattr(uc, '_hook_exception', None) is None
    assert writes == [(ADDRESS, 2, 0x20)] and bytes(uc.mem_read(ADDRESS, 2)) == b'\x20\0'
    assert uc.reg_read(arm.UC_ARM_REG_PC) == STORE_PC + 2
    f.owner.validate_state()


@pytest.fixture
def refresh(f):
    write(f)
    complete_callback(f.t, True); ack(f.t, pc=0x080DD31A)
    f.t.ram[DEFERRED_ACTIVE] = 0; f.t.owner.service()
    f.tick = f.t.tick + 1
    f.regs = [0, 0x80500208, 0x45B24, 0x80500100, 0x45BA4, 0x20, 0, 0, 0, 0,
              0x400071E0, 0x400079D4, 100, 0x40007964, 0x081840D3, REFRESH_PC]
    f.frame = b''.join(v.to_bytes(4, 'little') for v in
        (0xFFFFFFFF, 0x2F7A4, 0xFFFF, 1, 0x40000004, 0x2FFFF, 0x80500208, 0xFF,
         0x45B74, 0, 0xFBCC, 0xFCAC, 1, 0x080E9673))
    f.t.ram[0xFBCC + 0x10:0xFBCC + 0x14] = (1).to_bytes(4, 'little')
    f.t.ram[0xFBCC + 0x1C:0xFBCC + 0x20] = REFRESH_ENTRY.to_bytes(4, 'little')
    task = bytearray(0x28); task[:12] = b'KSATL1AUDIO\0'  # Native word5441534B, little endian.
    task[0x18:0x1C] = (0x400071E0).to_bytes(4, 'little')
    task[0x24:0x28] = (0x7F8).to_bytes(4, 'little')
    f.task = task; f.tcb = 0x296E4
    def read(a, n):
        if (a, n) == (0x40006594, 4): return f.tcb.to_bytes(4, 'little')
        if (a, n) == (0x296E4 + 0x0C, 0x28): return bytes(f.task)
        if (a, n) == (f.regs[13], 0x38): return f.frame
        return f.t.read(a, n)
    f.read = read
    return f


def refresh_write(f, **changes):
    values = dict(address=ADDRESS, width=2, value=0x20, pc=REFRESH_PC, sp=f.regs[13])
    values.update(changes)
    return f.owner.write_override(**values)


def test_second_actual_event_handler_output_keeps_the_first_request_immutable(refresh):
    f = refresh; first = deepcopy(f.owner._requests[0]); before = bytes(f.t.ram), f.t.owner.snapshot()
    assert refresh_write(f)
    assert f.owner._requests[0] == first and (bytes(f.t.ram), f.t.owner.snapshot()) == before
    assert f.owner.snapshot()['mcu_bias_requests'] == 2
    assert f.owner._requests[1]['native_event_source']['callback'] == REFRESH_ENTRY
    f.owner.validate_state()
    with pytest.raises(Trap, match='third'): refresh_write(f)
    with pytest.raises(Trap, match='readback'): f.owner.read_override(ADDRESS, 2)


@pytest.mark.parametrize('bad', ['pc', 'width', 'value', 'r5', 'code', 'saved-return', 'callback',
    'work-bit', 'tcb', 'task-name', 'task-stack', 'accessory', 'aux', 'deferred', 'clock', 'parent'])
def test_second_output_requires_its_actual_native_task_and_parent(refresh, bad):
    f = refresh; changes = {}
    if bad == 'pc': changes['pc'] = REFRESH_PC + 2
    elif bad == 'width': changes['width'] = True
    elif bad == 'value': changes['value'] = 0
    elif bad == 'r5': f.regs[5] = 0
    elif bad == 'code': f.read = lambda a, n: bytes(n)
    elif bad == 'saved-return': f.frame = f.frame[:-4] + bytes(4)
    elif bad == 'callback': f.t.ram[0xFBCC + 0x1C:0xFBCC + 0x20] = bytes(4)
    elif bad == 'work-bit': f.t.ram[0xFBCC + 0x10:0xFBCC + 0x14] = bytes(4)
    elif bad == 'tcb': f.tcb = 0
    elif bad == 'task-name': f.task[4] ^= 1
    elif bad == 'task-stack': f.task[0x24:0x28] = (0x10).to_bytes(4, 'little')
    elif bad == 'accessory': f.t.ram[0x45B2D] = 0
    elif bad == 'aux': f.t.ram[0x10684] = 0
    elif bad == 'deferred': f.t.ram[DEFERRED_ACTIVE] = 1
    elif bad == 'clock': f.tick = f.owner._requests[0]['device_tick']
    else: f.owner._requests[0]['native_code_sha256'] = '0' * 64
    before = f.owner.snapshot(), deepcopy(f.backing)
    with pytest.raises(Trap): refresh_write(f, **changes)
    assert (f.owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('bad', ['parent', 'code', 'frame', 'task', 'clock', 'headset', 'extra'])
def test_saved_second_output_has_a_closed_retained_source(refresh, bad):
    f = refresh; refresh_write(f); row = f.owner._requests[1]
    if bad == 'parent': row['parent_request_sha256'] = '0' * 64
    elif bad == 'code': row['native_code_sha256'][0] = '0' * 64
    elif bad == 'frame': row['native_event_frame'] = ()
    elif bad == 'task': row['native_event_source']['task_header'] = ()
    elif bad == 'clock': row['device_tick'] = f.owner._requests[0]['device_tick']
    elif bad == 'headset': row['headset']['events'][0]['native_completion'] = None
    else: row['physical_bias_ready'] = True
    with pytest.raises(ValueError): f.owner.validate_state()


def test_original_native_refresh_strh_records_exactly_one_additional_output(refresh):
    f = refresh
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM); uc.mem_map(0x08184000, 0x1000)
    uc.mem_write(0x08184000, f.image[0x184000:0x185000]); uc.mem_map(0x80500000, 0x1000)
    ids = tuple(getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)) + (
        arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC)
    uc.reg_write(arm.UC_ARM_REG_CPSR, 0x33)
    for ident, value in zip(ids, f.regs): uc.reg_write(ident, value)
    f.owner._regs = lambda n: uc.reg_read(ids[n])
    writes = []
    def observe(u, kind, address, width, value, user):
        writes.append((address, width, value))
        assert f.owner.write_override(address, width, value, pc=u.reg_read(arm.UC_ARM_REG_PC),
                                      sp=u.reg_read(arm.UC_ARM_REG_SP))
    uc.hook_add(UC_HOOK_MEM_WRITE, observe)
    uc.emu_start(REFRESH_PC | 1, REFRESH_PC + 2, count=1)
    assert getattr(uc, '_hook_exception', None) is None
    assert writes == [(ADDRESS, 2, 0x20)] and uc.reg_read(arm.UC_ARM_REG_PC) == REFRESH_PC + 2
    assert len(f.owner._requests) == 2
    f.owner.validate_state()
