"""Second MED configuration before the asynchronously scheduled analog cleanup.

The native regression starts at the real source-cold FIR checkpoint, captures
all16 source words, and continues unchanged into the four configuration accesses.
Component-only stage fixtures construct that owner's exact register boundaries;
they are not presented as a captured future native wait or hardware completion.
"""
import copy
import struct

import pytest
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
from unicorn import arm_const as arm

from ot208.afe_med_configuration_cycle import AFEMEDConfigurationCycle, CONFIGURATION, OPERATION, RETURN_PC, STEPS
from ot208.dsp_second_upsample_fir_copy import DSPSecondUpsampleFIRCopy
from ot208.dsp_upsample_fir_copy import DESTINATION, SOURCE, STORE_PC
from phoneemu.errors import Trap
from tests.test_ot208_second_fir_pending_ff import pending_ff_fir_evidence, pending_ff_fir_fixture
from tests.test_ot208_dsp_second_upsample_fir_copy import REGS, issue as fir_issue, prepare as fir_prepare
from tests.test_ot208_afe_med_configuration_cycle import prepare, access


@pytest.fixture
def pending_ff_med_fixture(pending_ff_fir_fixture):
    f = pending_ff_fir_fixture
    # Component stage construction uses the real ordered copy owner and keeps
    # all guest bytes and predecessor histories from the actual capture.
    for n in range(16):
        fir_prepare(f, n)
        assert fir_issue(f, n)
    f.second = f.owner.snapshot()
    f.backing = {int(k, 16): v for k, v in f.diagnostic['afe_configuration']['registers'].items()}
    f.regs[14] = RETURN_PC | 1
    f.kwargs = dict(memory_read=f.read, registers=lambda n: f.regs[n],
        second_fir_snapshot=lambda: f.second, afe_start_snapshot=lambda: f.afe,
        analog_power_snapshot=lambda: f.analog, wt_stop_snapshot=lambda: f.wt)
    f.owner = AFEMEDConfigurationCycle(f.image, f.backing, **f.kwargs, enabled=True)
    prepare(f, 0)
    return f


def parents(f):
    return copy.deepcopy((f.second, f.afe, f.analog, f.wt))


def test_pending_ff_cycle_preserves_all_analog_and_first_request_history(pending_ff_med_fixture):
    f = pending_ff_med_fixture
    before = parents(f), dict(f.backing), bytes(f.low), bytes(f.sram)
    assert 'pending_analog_ff_before_cleanup' not in f.owner.snapshot()
    for stage, expected in enumerate((0x900, True, 0x100, True)):
        prepare(f, stage)
        assert access(f, stage) == expected
    state = f.owner.snapshot()
    assert state['completed'] and state['mcu_configuration_reads'] == state['mcu_configuration_writes'] == 2
    assert state['pending_analog_ff_before_cleanup'] == f.second['pending_analog_ff_before_cleanup']
    assert (parents(f), f.backing, bytes(f.low), bytes(f.sram)) == before
    assert f.analog['authored_configuration_word'] == 0xFF and 'partial_control_word' not in f.analog
    assert struct.unpack_from('<6I', f.low, 0x45B7C) == (1, 1, 0x80500208, 0xFF, 0, 0)
    state['pending_analog_ff_before_cleanup']['register_queue_words'][0] = 123
    assert f.owner.snapshot()['pending_analog_ff_before_cleanup']['register_queue_words'][0] == 1
    assert access(f, 0) is None and access(f, 1) is False


@pytest.mark.parametrize('change', [
    lambda f: f.second.pop('pending_analog_ff_before_cleanup'),
    lambda f: f.second.update(pending_analog_ff_before_cleanup=None),
    lambda f: f.second['pending_analog_ff_before_cleanup'].update(flags_hex='0001000001000000'),
    lambda f: f.second['pending_analog_ff_before_cleanup'].update(authored_bus_word=0x1C),
    lambda f: f.second['pending_analog_ff_before_cleanup'].update(unknown_mask=0),
    lambda f: f.second['pending_analog_ff_before_cleanup'].update(original_analog_snapshot_sha256='0' * 64),
    lambda f: f.second['pending_analog_ff_before_cleanup'].update(unissued_low2_snapshot_sha256='bad'),
    lambda f: f.second['pending_analog_ff_before_cleanup'].update(unissued_low2_snapshot_sha256='z' * 64),
    lambda f: f.second['pending_analog_ff_before_cleanup'].update(unissued_low2_snapshot_sha256=0),
    lambda f: f.second['pending_analog_ff_before_cleanup']['register_queue_words'].__setitem__(0, True),
    lambda f: f.second['pending_analog_ff_before_cleanup'].update(invented_cleanup=True),
    lambda f: f.analog.update(authored_configuration_word=0x1C),
    lambda f: f.analog.update(captured_partial_low2_clear=None),
    lambda f: f.backing.__setitem__(0x80500208, 0x1C),
    lambda f: f.low.__setitem__(0x45B77, 0),
    lambda f: f.low.__setitem__(0x45B7C, 2),
    lambda f: f.low.__setitem__(0x45B80, 0),
    lambda f: f.low.__setitem__(slice(0x45B8C, 0x45B94), struct.pack('<2I', 0x80500208, 0)),
])
def test_pending_ff_requires_the_immutable_real_second_copy_branch(pending_ff_med_fixture, change):
    f = pending_ff_med_fixture
    change(f)
    before = f.owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap):
        access(f, 0)
    assert (f.owner.snapshot(), f.backing) == before


@pytest.mark.parametrize('kind', ['analog', 'proof', 'queue', 'replay', 'skip', 'backing'])
def test_later_access_cannot_change_the_selected_native_phase(pending_ff_med_fixture, kind):
    f = pending_ff_med_fixture
    assert access(f, 0) == 0x900
    prepare(f, 1)
    stage = 1
    if kind == 'analog':
        f.analog['physical_readback_power_stabilization'] += ' changed'
    elif kind == 'proof':
        f.second['pending_analog_ff_before_cleanup']['unissued_low2_snapshot_sha256'] = '0' * 64
    elif kind == 'queue':
        f.low[0x45B7C] = 2
    elif kind == 'replay':
        stage = 0
    elif kind == 'skip':
        stage = 3
    else:
        f.backing[CONFIGURATION] = 0x100
    before = f.owner.snapshot(), dict(f.backing)
    with pytest.raises(Trap):
        access(f, stage)
    assert (f.owner.snapshot(), f.backing) == before


def test_disabled_or_incomplete_second_copy_cannot_inspect_or_return_configuration(pending_ff_med_fixture):
    f = pending_ff_med_fixture
    f.owner.enabled = False
    f.owner._read = lambda *a: pytest.fail('disabled owner inspected memory')
    f.owner._regs = lambda *a: pytest.fail('disabled owner inspected registers')
    assert access(f, 0) is None and access(f, 1) is False
    f.owner.enabled = True
    f.second['mcu_copy_stores_complete'] = False
    assert access(f, 0) is None and access(f, 1) is False


def test_actual_fresh_native_fir_continues_to_four_config_accesses_without_analog_cleanup(pending_ff_fir_fixture):
    f = pending_ff_fir_fixture
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    for address, size, data in ((0, 0x100000, f.low), (0x08000000, 0x400000, f.image),
                               (0x40000000, 0xA000, f.sram)):
        cpu.mem_map(address, size)
        cpu.mem_write(address, bytes(data))
    cpu.mem_map(0x68107000, 0x1000)
    cpu.reg_write(arm.UC_ARM_REG_CPSR, f.diagnostic['registers']['cpsr'])
    for reg, value in zip(REGS, f.regs):
        cpu.reg_write(reg, value)
    fir = DSPSecondUpsampleFIRCopy(f.image, **(f.kwargs | dict(memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), enabled=True)))
    backing = {int(k, 16): v for k, v in f.diagnostic['afe_configuration']['registers'].items()}
    cycle = AFEMEDConfigurationCycle(f.image, backing, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(REGS[n]), second_fir_snapshot=fir.snapshot,
        afe_start_snapshot=lambda: f.afe, analog_power_snapshot=lambda: f.analog,
        wt_stop_snapshot=lambda: f.wt, enabled=True)
    before = copy.deepcopy((f.first, f.afe, f.analog, f.wt, f.low2)), dict(backing)
    stores, accesses, ordinary_writes = [], [], []
    def read(cpu, offset, width, user):
        pc = cpu.reg_read(REGS[15])
        value = cycle.read_override(0x80400000 + offset, width, pc=pc,
            sp=cpu.reg_read(REGS[13]), r2=cpu.reg_read(REGS[2]))
        assert value is not None
        accesses.append(('read', 0x80400000 + offset, width, value, pc))
        return value
    def write_config(cpu, offset, width, value, user):
        pc = cpu.reg_read(REGS[15])
        assert cycle.write_override(0x80400000 + offset, width, value, pc=pc, sp=cpu.reg_read(REGS[13]))
        accesses.append(('write', 0x80400000 + offset, width, value, pc))
    def write_fir(cpu, mode, address, width, value, user):
        assert fir.write_override(address, width, value, pc=cpu.reg_read(REGS[15]), sp=cpu.reg_read(REGS[13]))
        stores.append((address, width, value))
    def code(cpu, pc, width, user):
        if pc == RETURN_PC:
            cpu.emu_stop()
    cpu.mmio_map(0x80400000, 0x1000, read, None, write_config, None)
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write_fir, begin=0x68107000, end=0x68107FFF)
    cpu.hook_add(UC_HOOK_MEM_READ, lambda *a: pytest.fail('copy requested DSP result'),
                 begin=0x68107000, end=0x68107FFF)
    cpu.hook_add(UC_HOOK_MEM_WRITE, lambda c, t, a, w, v, u: ordinary_writes.append((a, w, v)) if a < 0x50000000 else None)
    cpu.emu_start(STORE_PC | 1, 0, count=1000)
    assert cpu.reg_read(REGS[15]) == RETURN_PC
    assert len(stores) == 16 and stores == [(r['address'], r['width'], r['value']) for r in f.first['captured_writes']]
    assert accesses == [(direction, CONFIGURATION, 2, value, pc) for direction, pc, value in STEPS]
    assert ordinary_writes == []
    assert cycle.snapshot()['completed']
    assert cycle.snapshot()['pending_analog_ff_before_cleanup'] == fir.snapshot()['pending_analog_ff_before_cleanup']
    assert (f.first, f.afe, f.analog, f.wt, f.low2) == before[0] and backing == before[1]
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low)
    assert bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    assert not f.low2['issued'] and 'partial_control_word' not in f.analog
    assert cycle.read_override(OPERATION, 2, pc=0) is None
    assert not cycle.write_override(OPERATION, 2, 0, pc=0)
