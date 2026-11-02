"""Stack CALRCOUT echoes cannot authorize calibration commands or samples."""
import hashlib
import os
import struct

import pytest

from ot208 import opaque_bfe_setup as opaque
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


SP = 0x40005000


def initialize_memory(image, low, sram):
    sram[0x1868:0x191C] = image[0x27DDF8:0x27DEAC]
    for offset, value in ((0, 0x10000), (4, 0x2E000000), (0x18, 5), (0x38, 0x080EB3FF),
                          (0x80, 0x400018D1), (0xA8, 0x400017B3)):
        struct.pack_into('<I', sram, SP - 0x40000000 + offset, value)
    struct.pack_into('<I', low, 0x45A04, 0x2E000000)


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    low, sram = bytearray(0x100000), bytearray(0xA000)
    initialize_memory(image, low, sram)
    regs = {0: 0, 1: 0, 3: SP, 4: 0x80410060, 5: 0x80500400, 12: 5, 13: SP, 15: opaque.READ_PC}
    values = {0x80410060: 0, 0x80410064: 1, 0x80410068: 0, 0x80500400: 0x2E00, 0x80500408: 0}
    def read(a, n):
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= a < a + n <= start + len(data):
                return bytes(data[a - start:a - start + n])
        raise AssertionError('guard attempted an unknown/device read')
    args = dict(memory_read=read, registers=lambda n: regs[n], known_calrc_control=lambda: 6,
                known_bfe_value=lambda a: values[a])
    model = opaque.OpaqueBFECalibrationSetup(image, enabled=True, **args)
    return dict(model=model, image=image, low=low, sram=sram, regs=regs, values=values, args=args)


def issue(model, **changes):
    args = dict(address=opaque.ADDRESS, width=2, pc=opaque.READ_PC, sp=SP)
    args.update(changes)
    return model.read_override(**args)


def step(model, pc, **changes):
    phase = model._phase
    args = dict(r0=0, r1=0x2E000000 if phase == 'rmw' else 0, r2=1 if phase == 'rmw' else 0,
                cpsr=0x33 if phase == 'rmw' else 0x80000033, sp=SP)
    args.update(changes)
    model.observe_instruction(pc, **args)


def saved(fixture, pc, address, size, value, *, reverse=False, board=True):
    model = fixture['model']
    if pc == opaque.ECHO_STORE and board:
        assert not model.write_override(address, size, value, pc=pc, sp=SP)
    callbacks = (model.observe_persistent_write, model.observe_guest_write)
    if reverse:
        callbacks = callbacks[::-1]
    for callback in callbacks:
        callback(address, size, value, pc=pc)
    if 0x40000000 <= address < 0x4000A000:
        offset = address - 0x40000000
        fixture['sram'][offset:offset + size] = value.to_bytes(size, 'little')


def initial(fixture, *, reverse=False):
    model = fixture['model']
    assert issue(model) == 6
    for pc in opaque.WINDOWS['initial']:
        step(model, pc)
        if pc == 0x080EBB30:
            saved(fixture, pc, SP + 8, 2, 6, reverse=reverse)
        elif pc == 0x080EBB34:
            saved(fixture, pc, SP + 10, 2, 0, reverse=reverse)
    return model


def rmw(fixture, *, reverse=False):
    model = fixture['model']
    fixture['regs'][15] = opaque.RMW_READ
    model.check_guest_read(SP + 8, 4)
    for pc in opaque.WINDOWS['rmw']:
        step(model, pc)
        if pc == opaque.RMW_STORE:
            saved(fixture, pc, SP + 8, 4, 0, reverse=reverse)


def echo(fixture, *, reverse=False):
    model = fixture['model']
    fixture['regs'][15] = opaque.ECHO_READ
    model.check_guest_read(SP + 8, 2)
    for pc in opaque.WINDOWS['echo']:
        step(model, pc)
        if pc == opaque.ECHO_STORE:
            saved(fixture, pc, opaque.ADDRESS, 2, 0, reverse=reverse)


def test_disabled_policy_delegates_and_has_no_dynamic_unknown_range(fixture):
    model = opaque.OpaqueBFECalibrationSetup(fixture['image'], **fixture['args'])
    assert issue(model) is None and model.unknown_range is None and not model.sequence_pending
    model.check_guest_read(SP + 8, 4)


@pytest.mark.parametrize('reverse', [False, True])
def test_three_short_windows_preserve_persistent_unknown_lanes_in_both_hook_orders(fixture, reverse):
    model = initial(fixture, reverse=reverse)
    assert not model.sequence_pending and model.snapshot()['phase'] == 'saved'
    assert model.unknown_range == (SP + 8, SP + 10) and model.unknown_byte_mask == 2
    rmw(fixture, reverse=reverse)
    assert not model.sequence_pending and model.snapshot()['phase'] == 'masked'
    echo(fixture, reverse=reverse)
    state = model.snapshot()
    assert not model.sequence_pending and state['phase'] == 'complete' and state['completed_register_windows'] == 3
    assert state['unknown_bit_mask'] == 0xE000 and state['read_only_echo_board_validated']
    assert state['calibration_command_and_measurements'] == 'unsupported'
    assert not model.write_override(0x5000008A, 2, 7, pc=0x080EBC20)
    with pytest.raises(Trap):
        model.check_guest_read(SP + 9, 1)


@pytest.mark.parametrize('failure', ['width', 'frame', 'helper', 'caller', 'saved_lr', 'outer_lr', 'state',
    'source', 'argument', 'adc_metadata'])
def test_initial_admission_requires_native_and_known_configuration_provenance(fixture, failure):
    changes = {}
    if failure == 'width':
        changes['width'] = 4
    elif failure == 'frame':
        changes['sp'] = 0x50000000
    elif failure == 'helper':
        fixture['image'][0xEBA8C] ^= 1
    elif failure == 'caller':
        fixture['sram'][0x1868] ^= 1
    elif failure in ('saved_lr', 'outer_lr'):
        fixture['sram'][0x5038 if failure == 'saved_lr' else 0x5080] ^= 2
    elif failure == 'state':
        fixture['low'][0x459EC] = 1
    elif failure == 'source':
        fixture['regs'][5] = 0
    elif failure == 'argument':
        fixture['regs'][12] = 4
    else:
        fixture['values'][0x80410064] = 0
    with pytest.raises(Trap):
        issue(fixture['model'], **changes)
    assert fixture['model'].unknown_byte_mask == 0


def test_other_404_readers_delegate_and_exact_repeat_remains_diagnostic(fixture):
    assert issue(fixture['model'], pc=0x080EC25A) is None
    initial(fixture)
    with pytest.raises(Trap, match='single exact'):
        issue(fixture['model'])


@pytest.mark.parametrize('phase', ['initial', 'rmw', 'echo'])
def test_irq_or_unexpected_store_in_an_opaque_register_window_stops(fixture, phase):
    model = fixture['model']
    if phase == 'initial':
        issue(model)
    else:
        initial(fixture)
        if phase == 'echo':
            rmw(fixture)
        fixture['regs'][15] = opaque.RMW_READ if phase == 'rmw' else opaque.ECHO_READ
        model.check_guest_read(SP + 8, 4 if phase == 'rmw' else 2)
    with pytest.raises(Trap, match='interrupted'):
        step(model, 0x18)
    with pytest.raises(Trap, match='unexpected write'):
        model.observe_guest_write(0x5000008A, 2, 7, pc=0x080EBC20)


def test_echo_needs_board_validation_and_global_observation_before_known_clobber(fixture):
    model = initial(fixture)
    rmw(fixture)
    fixture['regs'][15] = opaque.ECHO_READ
    model.check_guest_read(SP + 8, 2)
    step(model, opaque.ECHO_STORE)
    saved(fixture, opaque.ECHO_STORE, opaque.ADDRESS, 2, 0, board=False)
    with pytest.raises(Trap, match='both Board'):
        step(model, 0x080EBBE8)


@pytest.mark.parametrize('check', ['check_functional_read', 'check_code_fetch'])
def test_functional_and_fetch_routes_never_receive_the_native_cpu_read_exceptions(fixture, check):
    model = initial(fixture)
    fixture['regs'][15] = opaque.RMW_READ
    with pytest.raises(Trap, match='unknown stack'):
        getattr(model, check)(SP + 8, 4)
    assert not model.sequence_pending


def test_known_high_byte_overwrite_releases_uncertainty_but_low_byte_and_frame_return_do_not(fixture):
    model = initial(fixture)
    model.observe_persistent_write(SP + 8, 1, 0, pc=0)
    assert model.unknown_byte_mask == 2
    fixture['regs'][13] = SP + 60
    with pytest.raises(Trap):
        model.check_guest_read(SP + 8, 4)
    model.observe_persistent_write(SP + 9, 1, 0xFF, pc=0)
    assert not model.unknown_byte_mask and model.known_overwrite_bytes == 1
    model.check_guest_read(SP + 8, 4)


@pytest.mark.parametrize('address,size', [(SP + 9, 1), (SP + 6, 4), (SP - 54, 64)])
def test_bulk_unaligned_and_other_pc_stack_reads_cannot_use_the_scoped_exception(fixture, address, size):
    model = initial(fixture)
    fixture['regs'][15] = opaque.RMW_READ
    with pytest.raises(Trap):
        model.check_guest_read(address, size)
    assert not model.sequence_pending


@pytest.mark.parametrize('failure', ['frame', 'stack_data', 'width', 'pc'])
def test_rmw_admission_requires_unchanged_frame_and_exact_saved_dword(fixture, failure):
    model = initial(fixture)
    fixture['regs'][15] = opaque.RMW_READ
    size = 4
    if failure == 'frame':
        fixture['regs'][13] += 4
    elif failure == 'stack_data':
        fixture['sram'][0x5008] ^= 1
    elif failure == 'width':
        size = 2
    else:
        fixture['regs'][15] += 2
    with pytest.raises(Trap):
        model.check_guest_read(SP + 8, size)
    assert not model.sequence_pending and model.unknown_byte_mask == 2


@pytest.mark.parametrize('failure', ['r1', 'r2', 'flags'])
def test_rmw_window_does_not_retire_taint_before_known_register_and_flag_clobbers(fixture, failure):
    model = initial(fixture)
    fixture['regs'][15] = opaque.RMW_READ
    model.check_guest_read(SP + 8, 4)
    for pc in opaque.WINDOWS['rmw'][:-1]:
        step(model, pc)
        if pc == opaque.RMW_STORE:
            saved(fixture, pc, SP + 8, 4, 0)
    changes = {dict(r1='r1', r2='r2', flags='cpsr')[failure]: 0xFFFFFFFF}
    with pytest.raises(Trap, match='discard'):
        step(model, opaque.WINDOWS['rmw'][-1], **changes)
    assert model.sequence_pending and model.unknown_byte_mask == 2


def test_duplicate_admitted_read_callback_is_idempotent_but_pending_stack_overwrite_is_not_known(fixture):
    model = initial(fixture)
    fixture['regs'][15] = opaque.RMW_READ
    model.check_guest_read(SP + 8, 4)
    model.check_guest_read(SP + 8, 4)
    with pytest.raises(Trap, match='pending stack'):
        model.observe_persistent_write(SP + 9, 1, 0, pc=0)
    assert model.unknown_byte_mask == 2


def test_real_external_helper_executes_three_windows_and_stops_before_calibration_command():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    from ot208.bfe_config import BFEConfiguration
    image, _ = load_unlocked(path)
    low, sram = bytearray(0x100000), bytearray(0xA000)
    initialize_memory(image.data, low, sram)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for a, n in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000),
                 (0x80410000, 0x1000), (0x80500000, 0x1000)):
        cpu.mem_map(a, n)
    cpu.mem_write(0, bytes(low)); cpu.mem_write(0x40000000, bytes(sram)); cpu.mem_write(0x08000000, image.data)
    ids = [getattr(arm, 'UC_ARM_REG_R' + str(i)) for i in range(13)] + [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    for n, value in {0: 5, 1: 0, 2: 0, 3: 0, 4: 0x459EC, 5: 0x080EB305, 6: 0xBB544, 7: 0,
                     13: SP + 60, 14: 0x080EB3FF}.items():
        cpu.reg_write(ids[n], value)
    bfe = BFEConfiguration({0x80410064: 1, 0x80500400: 0x2E00, 0x80500404: 6, 0x80500300: 0x1F20})
    model = opaque.OpaqueBFECalibrationSetup(image.data, enabled=True, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), known_calrc_control=bfe.calrcout_control_value,
        known_bfe_value=lambda a: bfe.read_override(a, 2))
    def code(cpu, pc, width, user):
        if pc == 0x080EBC20:
            cpu.emu_stop()  # A new command needs its own owner/provenance invalidation.
        if model.sequence_pending:
            model.observe_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
                r2=cpu.reg_read(ids[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(ids[13]))
    def read(cpu, access, a, n, value, user):
        model.check_guest_read(a, n)
        if a >= 0x80000000:
            value = model.read_override(a, n, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
            if value is None:
                value = bfe.read_override(a, n)
            assert value is not None
            cpu.mem_write(a, value.to_bytes(n, 'little'))
    def write(cpu, access, a, n, value, user):
        model.observe_persistent_write(a, n, value, pc=cpu.reg_read(ids[15]))
        model.observe_guest_write(a, n, value, pc=cpu.reg_read(ids[15]))
        if a >= 0x80000000:
            assert not model.write_override(a, n, value, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
            assert bfe.write_override(a, n, value)
    cpu.hook_add(UC_HOOK_CODE, code); cpu.hook_add(UC_HOOK_MEM_READ, read); cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.emu_start(0x080EBA8D, 0, count=1000)
    assert cpu.reg_read(ids[15]) == 0x080EBC20
    assert model.snapshot()['completed_register_windows'] == 3
    assert model.unknown_byte_mask == 2 and not model.sequence_pending
    assert bfe.calrcout_control_value() == 0
