"""Actual fifth-stop analog source; later constructed frames are labelled."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

import pytest

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.analog_shutdown_cycle import AnalogShutdownCycle
from ot208.opaque_analog_audio_power_read import ADDRESS, READ_PC
from phoneemu.errors import Trap
from phoneemu.savestates import load_state
from tests import test_ot208_analog_shutdown_epoch as legacy


@pytest.fixture(scope='module')
def actual():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_ANALOG_SHUTDOWN_OWNED_FOLLOWUP_STATE')
    if not fw or not value:
        pytest.skip('external image and genuine fifth-stop pre-analog archive required')
    p = Path(value)
    assert sha256(p.read_bytes()).hexdigest() == 'b298abad41b1cb55ec2e8be609545b3bc6241d62191550552c36d2a2bc617723'
    profile = OT208Profile(**json.loads((p.parent/'diagnostic.json').read_text())['settings'])
    m = load_state(OT208Machine(fw, profile), p)
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (212441728, 397549261, READ_PC)
    assert not m.keypad.pressed and m.keypad.snapshot()['edge_count'] == 12
    return m


@pytest.fixture
def fixture(actual):
    f = legacy.f.__wrapped__(actual)
    f.priors = [f.prior, deepcopy(actual.audio_runtime_epochs.epochs[-2].shutdown.snapshot())]
    f.kwargs.update(cycle_serial=5, prior_shutdown_snapshots=tuple(lambda n=n: f.priors[n] for n in range(2)))
    f.owner = AnalogShutdownCycle(f.image, **f.kwargs)
    return f


def test_actual_eight_pc_nonzero_path_preserves_all_ram_and_both_prior_shutdowns(fixture):
    f = fixture;before = deepcopy(f.priors)
    legacy.test_actual_nonzero_branch_preserves_all_ram_and_histories(f)
    assert f.priors == before


def test_all2048_unknown_upper_patterns_converge_without_a_native_store(fixture):
    """Counterfactual isolated CPU values, never live device inputs."""
    f = fixture; cpu = legacy.Uc(legacy.UC_ARCH_ARM, legacy.UC_MODE_ARM)
    for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image), (0x80500000, bytes(0x1000))):
        cpu.mem_map(base, len(data)); cpu.mem_write(base, bytes(data))
    value = [0]; path, writes = [], []
    def code(uc, pc, n, user):
        path.append(pc)
        if pc == legacy.PATH[-1]: uc.emu_stop()
    def read(uc, access, a, n, unused, user):
        assert (a, n, uc.reg_read(legacy.REGS[15])) == (ADDRESS, 2, READ_PC)
        uc.mem_write(a, value[0].to_bytes(n, 'little'))
    cpu.hook_add(legacy.UC_HOOK_CODE, code)
    cpu.hook_add(legacy.UC_HOOK_MEM_WRITE, lambda uc, access, a, n, v, user: writes.append((a, n, v)))
    from unicorn import UC_HOOK_MEM_READ
    cpu.hook_add(UC_HOOK_MEM_READ, read, begin=ADDRESS, end=ADDRESS+1)
    reference = None
    for upper in range(2048):
        cpu.reg_write(legacy.arm.UC_ARM_REG_CPSR, f.cpsr)
        for reg, v in zip(legacy.REGS, f.regs): cpu.reg_write(reg, v)
        value[0] = (upper << 5) | 0x1F; path.clear(); writes.clear()
        cpu.emu_start(READ_PC | 1, 0, count=32)
        result = (tuple(path), tuple(writes), tuple(cpu.reg_read(r) for r in legacy.REGS),
            cpu.reg_read(legacy.arm.UC_ARM_REG_CPSR))
        if reference is None: reference = result
        else: assert result == reference
    assert reference[0] == (READ_PC, *legacy.PATH) and reference[1] == ()


def test_labelled_synthetic_next_frame_executes_native13_and_appends_only_serial5(fixture):
    f = fixture
    cpu, owner, writes = legacy.native(f)
    source, parents = deepcopy(f.analog.snapshot()), deepcopy((f.stop, f.off, f.priors))
    for offset, value in ((0x20, 0x45B74), (0x34, 0x080E9673), (0x54, 0x081D79E1), (0x5C, 0x08101AE3)):
        cpu.mem_write(legacy.LOW2_SP+offset, struct.pack('<I', value))
    values = [4, 0x80500200, 0, 0, 0x45BA4, 0x45B24, 0, 0, 19, 1, 0x400054B0,
        0x40007BD4, 0, legacy.LOW2_SP, 0x081AD6EB, legacy.LOW2_PC]
    cpu.reg_write(legacy.arm.UC_ARM_REG_CPSR, 0x60000033)
    for reg, value in zip(legacy.REGS, values): cpu.reg_write(reg, value)
    cpu.emu_start(legacy.LOW2_PC | 1, 0, count=32)
    assert owner._low2_done and owner._board_store and owner._global_store and writes == [(ADDRESS, 2, 0x1C)]
    expected = deepcopy(source)
    expected.update(authored_configuration_word=0x1C, mcu_shutdown_cycle_low2_clears=3,
        captured_shutdown_cycle_low2=[*source['captured_shutdown_cycle_low2'], owner._publication()],
        partial_control_word=dict(representative=0x1C, known_mask=0x1F, unknown_mask=0xFFE0))
    assert f.analog.snapshot() == expected and (f.stop, f.off, f.priors) == parents
    owner._read = owner._regs = lambda *args: pytest.fail('retained analog5 proof reread expired guest data')
    owner.validate_state()


@pytest.mark.parametrize('kind', ['address', 'address-type', 'unaligned', 'clear', 'clear-type', 'state',
    'source', 'prior3', 'prior4', 'ledger', 'outputs', 'word', 'queue', 'event', 'off', 'width', 'pc'])
def test_wrong_current_request_or_source_never_grants_nonzero_proof(fixture, kind):
    f = fixture; f.owner.enabled = True; changes = {}
    if kind == 'address': f.stop['request']['address'] = 0x12749
    elif kind == 'address-type': f.stop['request']['address'] = True
    elif kind == 'unaligned': f.stop['request']['address'] += 2
    elif kind == 'clear': f.stop['captured_native_stop_clear']['address'] = 0x12749
    elif kind == 'clear-type': f.stop['captured_native_stop_clear']['value'] = False
    elif kind == 'state': f.low[0x127D8] = 3
    elif kind == 'source': f.stop['request']['parents']['analog'] = '0' * 64
    elif kind == 'prior3': f.priors[0]['low2_clear']['completed'] = False
    elif kind == 'prior4': f.priors[1]['low2_clear']['completed'] = False
    elif kind == 'ledger': f.analog._shutdown_cycle_low2 = ()
    elif kind == 'outputs': f.analog._keytone_cycle_outputs = None
    elif kind == 'word': f.backing[ADDRESS] = 0
    elif kind == 'queue': f.low[0x45B80] ^= 1
    elif kind == 'event': f.stop['virtual_inputs'][-1]['control'] = 2
    elif kind == 'off': f.off['stop_request_sha256'] = '0' * 64
    elif kind == 'width': changes['width'] = 4
    else: changes['pc'] = READ_PC+2
    before = deepcopy((f.owner.snapshot(), f.analog.snapshot()))
    with pytest.raises(Trap): legacy.issue(f, **changes)
    assert (f.owner.snapshot(), f.analog.snapshot()) == before


@pytest.mark.parametrize('kind', ['mixed-restart', 'missing-clear', 'clear-type', 'missing-zero', 'missing-ff',
    'old-ledger', 'old-output', 'old-request', 'replay', 'skip', 'future'])
def test_publisher_requires_full_untouched_initial_lineage_and_ordered_two_pairs(fixture, kind):
    f = fixture
    if kind == 'mixed-restart': f.analog._pending_ff_restart = deepcopy(f.analog._request)
    elif kind == 'missing-clear': f.analog._partial_low2_clear = None
    elif kind == 'clear-type': f.analog._partial_low2_clear['value'] = True
    elif kind == 'missing-zero': f.analog._second_queued_zero = None
    elif kind == 'missing-ff': f.analog._third_queued_ff = None
    elif kind == 'old-ledger': f.analog._shutdown_cycle_low2[0]['value'] = 0
    elif kind == 'old-output': f.analog._keytone_cycle_outputs[-1]['proof']['zero_request_sha256'] = '0' * 64
    elif kind == 'old-request': f.analog._keytone_cycle_outputs[-1]['proof']['keytone_request_write_ordinal'] += 1
    elif kind == 'replay': f.backing[ADDRESS] = 0x1C
    before = deepcopy(f.analog.snapshot())
    with pytest.raises(Trap):
        f.analog.record_shutdown_cycle_low2(cycle_serial=4 if kind == 'skip' else 6 if kind == 'future' else 5)
    assert f.analog.snapshot() == before


def test_nonzero_proof_does_not_read_reused_med_request_or_current_registry(fixture):
    f = fixture;read = f.owner._read
    def bounded(a, n):
        assert not any(a < b+w and b < a+n for b, w in ((0x6B624, 4), (0x12820, 36), (0x28078, 16)))
        return read(a, n)
    f.owner._read = bounded; f.owner.enabled = True
    assert legacy.issue(f) == 0x1F
