"""Native debug tails retain unknown RAM while a real request owner is pending.

These isolated fragments use the external ROM and actual Machine hooks. The
completed earlier MCU configuration and request metadata are labelled test
doubles; they are not a reset-to-runtime run or live DSP responses.
"""
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
import os
import struct

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot208 import opaque_dsp_debug_cache as debug
from ot208.machine import OT208Machine
from ot208.profile import load_profile
from phoneemu.errors import Trap
from test_ot208_dsp_runtime_request import build_context, prepare, request


SP = 0x40005000
PROGRAM = 0x40009000
STOP_PC = 0x080ED4AC


@pytest.fixture
def fragment(monkeypatch):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware is not configured')

    def create(*, complete=False, repeated=True):
        active = Path(__file__).resolve().parents[1] / 'profiles' / 'ot208-unlocked.toml'
        profile = replace(load_profile(active), entry=0x08000000, reset_cpsr=0x13,
            remap=False, boot_power=False, boot_inputs=False, assert_bootstrap=False,
            capture_frames=False)
        events = []
        machine = OT208Machine(path, profile, trace=lambda category, event, **fields:
            events.append((category, event, fields)))
        machine.memory.unmap(0)
        machine.map_region(0, 0x100000, 'isolated native DSP observer RAM')
        if not any(region.base == 0x40000000 for region in machine.memory.descriptors):
            machine.map_region(0x40000000, 0xA000, 'isolated native DSP observer SRAM')
        for address, source, size in ((debug.CALLER, debug.CALLER_SOURCE, debug.CALLER_SIZE),
                (debug.VENEER, debug.VENEER_SOURCE, debug.VENEER_SIZE)):
            machine.write(address, machine.firmware.data[source - 0x08000000:
                source - 0x08000000 + size])
        for offset, value in ((0x1C, 0x4000182B), (0x34, 0x0819A267)):
            machine.write(SP + offset, struct.pack('<I', value))

        # Explicit test doubles for already-authored MCU configuration. No
        # retired command word or DSP result is present in this finite map.
        known = {0x8030000C: 0x40, 0x58000032: 0, 0x50000028: 0, 0x58000038: 0}
        def known_read(address, width, **kwargs):
            if address not in known:
                return None
            if type(width) is not int or width != 2:
                raise Trap('isolated known MCU configuration requires H16')
            return known[address]
        machine.board.dsp_configuration = SimpleNamespace(read_override=known_read)
        machine.board.sherif = SimpleNamespace(read_override=known_read, known_words=known,
            word_known_mask=lambda address: 0xFFFF if address in known else 0)

        # The real request capture validates a separate synthetic earlier
        # epoch; its pending state is retained throughout the native fragment.
        context = build_context(machine.firmware.data)
        for index in range(4):
            prepare(context, index)
            assert request(context)
        machine.dsp_runtime_request = context['model']
        model = machine.opaque_dsp_debug_cache
        model.configure_repeated_reads(enabled=repeated)
        arms = []
        arm = machine.arm_opaque_control_sequence
        def record_arm(owner):
            arms.append(owner)
            arm(owner)
        monkeypatch.setattr(machine, 'arm_opaque_control_sequence', record_arm)
        result = dict(machine=machine, model=model, events=events, arms=arms, known=known)
        entry(machine)
        if complete:
            run_fragment(result)
        return result
    return create


def entry(machine):
    for index, value in enumerate(0x1000 + n for n in range(15)):
        machine.cpu.set_reg(index, value)
    for index, value in {0: 0, 1: 0, 4: 0x5FAA, 5: 0, 6: 0xB9F68,
            7: 0x500000A0, 12: 0x080ED305, 13: SP, 14: 0x4000182B}.items():
        machine.cpu.set_reg(index, value)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x60000033)
    machine.cpu.branch(debug.READ_PC | 1)


def run_fragment(context, *, stop_pc=STOP_PC):
    machine = context['machine']
    paths = []
    def stop(uc, pc, width, user):
        paths.append(pc)
        if pc == stop_pc:
            machine.pending = ('stop', 'isolated_runtime_debug_observer')
            uc.emu_stop()
    hook = machine.uc.hook_add(UC_HOOK_CODE, stop)
    try:
        assert machine.run(1, quantum=200) == 'isolated_runtime_debug_observer'
    finally:
        machine.uc.hook_del(hook)
    return paths


def test_native_debug_pass_arms_real_hooks_and_leaves_both_caches_unknown(fragment):
    c = fragment()
    paths = run_fragment(c)
    machine, model = c['machine'], c['model']
    assert paths[0] == debug.READ_PC and paths[-1] == STOP_PC
    assert c['arms'] == [model, model]
    assert machine._active_opaque_control is None and machine._opaque_debug_write_hook is None
    assert not model.sequence_pending and model.unknown_byte_mask == 0x303
    assert [site['discarded_count'] for site in model.snapshot()['sites']] == [1, 1]
    assert machine.diagnostic_memory_read(debug.CACHE, 2) == bytes(2)
    assert machine.diagnostic_memory_read(debug.COMMAND_CACHE, 2) == bytes(2)
    for address in (debug.CACHE, debug.COMMAND_CACHE):
        with pytest.raises(Trap, match='functional device/model read'):
            machine.read(address, 2)
    state = machine.dsp_runtime_request.snapshot()
    assert state['pending_request_count'] == state['request_count'] == 4
    assert state['blocked_reads'] == 0 and state['dsp_execution_acknowledgements_readiness_results_irqs'] == 'unsupported'
    accesses = [row for category, event, row in c['events'] if category == 'mmio' and event == 'access']
    assert [(row['pc'], row['address'], row['width'], row['value']) for row in accesses
            if row['address'] in (debug.ADDRESS, debug.COMMAND_ADDRESS)] == [
        (debug.READ_PC, debug.ADDRESS, 2, 0),
        (debug.COMMAND_READ_PC, debug.COMMAND_ADDRESS, 2, 0)]
    assert machine.read(0x08000000, 0x400000) == machine.firmware.data


@pytest.mark.parametrize('address,pc,width', [
    (debug.ADDRESS, debug.READ_PC + 2, 2),
    (debug.COMMAND_ADDRESS, debug.COMMAND_READ_PC + 2, 2),
    (debug.ADDRESS, debug.READ_PC, 1),
    (debug.ADDRESS, debug.READ_PC, 4),
    (debug.COMMAND_ADDRESS, debug.COMMAND_READ_PC, 1),
    (0x500000A2, 0x080ED3DA, 2),
    (0x500000B0, 0x080EB408, 2),
    (0x50000000, 0x08197572, 2),
    (0x58000002, 0x08197572, 2),
    (0x500000A3, debug.READ_PC, 2)])
def test_only_exact_supported_observers_route_before_retirement(fragment, address, pc, width):
    c = fragment()
    c['machine'].cpu.branch(pc | 1)
    with pytest.raises(Trap):
        c['machine'].board.read_value(address, width)
    assert c['arms'] == [] and not c['model'].sequence_pending
    assert c['model'].unknown_byte_mask == 0


@pytest.mark.parametrize('failure', ['disabled', 'missing', 'foreign', 'debug', 'caller', 'command_order'])
def test_unavailable_or_unproved_debug_owner_never_exposes_old_words(fragment, failure):
    c = fragment()
    machine, model = c['machine'], c['model']
    if failure == 'disabled':
        model.enabled = False
    elif failure == 'missing':
        machine.opaque_dsp_debug_cache = None
    elif failure == 'foreign':
        machine.opaque_dsp_debug_cache = SimpleNamespace(read_override=lambda *a, **k: 0)
    elif failure == 'debug':
        machine.write(0x5FAA, b'\1')
    elif failure == 'caller':
        machine.write(SP + 0x34, bytes(4))
    else:
        machine.cpu.branch(debug.COMMAND_READ_PC | 1)
    address = debug.COMMAND_ADDRESS if failure == 'command_order' else debug.ADDRESS
    with pytest.raises(Trap):
        machine.board.read_value(address, 2)
    assert c['arms'] == []
    assert machine.dsp_runtime_request.snapshot()['pending_request_count'] == 4


def test_repeated_native_observers_keep_existing_per_pass_guards(fragment):
    c = fragment(complete=True)
    machine, model = c['machine'], c['model']
    entry(machine)
    run_fragment(c)
    assert c['arms'] == [model] * 4
    assert model.unknown_byte_mask == 0x303 and model.known_overwrite_bytes == 0
    for site in model.snapshot()['sites']:
        assert site['issued_count'] == site['merged_count'] == site['discarded_count'] == 2
        assert site['repeated_count'] == site['cached_read_count'] == 1
    assert machine.dsp_runtime_request.snapshot()['pending_request_count'] == 4
    machine.cpu.branch(debug.COMMAND_READ_PC | 1)
    with pytest.raises(Trap, match='new A4 discard'):
        machine.board.read_value(debug.COMMAND_ADDRESS, 2)


def test_default_repeat_disabled_still_traps_at_second_native_pass(fragment):
    c = fragment(complete=True, repeated=False)
    entry(c['machine'])
    with pytest.raises(Trap, match='first exact'):
        c['machine'].board.read_value(debug.ADDRESS, 2)
    assert c['model'].unknown_byte_mask == 0x303 and len(c['arms']) == 2


def test_native_guest_cache_load_stops_even_after_debug_pass(fragment):
    c = fragment(complete=True)
    machine = c['machine']
    machine.write(PROGRAM, struct.pack('<2I', 0xE5901000, 0xE2877001))
    machine.cpu.set_reg(0, debug.COMMAND_CACHE)
    machine.cpu.set_reg(7, 0)
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    machine.cpu.branch(PROGRAM)
    with pytest.raises(Trap, match='guest RAM read'):
        machine.run(1, quantum=2)
    assert machine.cpu.reg(7) == 0 and c['model'].unknown_byte_mask == 0x303


def test_nonzero_command_r1_runs_to_real_tdma_and_cache_clobber(fragment):
    c = fragment(complete=True)
    machine, model = c['machine'], c['model']
    # A fresh genuinely known MCU word makes the unchanged native prefix load
    # R1=11, matching the real stop; no register is patched during execution.
    c['known'][0x58000032] = 0x11
    machine.write(debug.COMMAND_FLAG_WORD, struct.pack('<H', 2))
    machine.write(debug.COMMAND_R1_CACHE, bytes(2))
    entry(machine)
    paths = run_fragment(c, stop_pc=0x080ED4F6)
    state = model.snapshot()
    assert paths[-1] == 0x080ED4F6 and 0x080ED4F0 in paths and 0x080ED4F2 in paths
    assert not model.sequence_pending and machine._active_opaque_control is None
    assert machine.cpu.reg(1) == machine.cpu.reg(7) == 0
    assert model.unknown_byte_mask == 0x303 and model.known_overwrite_bytes == 0
    command = state['sites'][1]
    assert command['extended_r1_count'] == 1 and command['last_discard_pc'] == 0x080ED4F6
    assert command['last_tdma_enable1'] == 0 and command['last_command_flag_word'] == 2
    accesses = [row for category, event, row in c['events'] if category == 'mmio' and event == 'access']
    assert any(row['pc'] == 0x080ED4F0 and row['address'] == 0x80200154
               and row['width'] == 2 and row['value'] == 0 for row in accesses)
    assert machine.dsp_runtime_request.snapshot()['pending_request_count'] == 4
    with pytest.raises(Trap, match='unknown DSP debug-cache bytes'):
        machine.read(debug.COMMAND_CACHE, 2)
