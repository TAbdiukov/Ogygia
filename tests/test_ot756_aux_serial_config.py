"""Bounded auxiliary configuration; manual native fragments are not phone boot."""
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
from types import SimpleNamespace

import pytest
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_CPSR

from ot756 import aux_serial_config as aux_module
from ot756 import state as state_module
from phoneemu.errors import Trap
from phoneemu.firmware import FirmwareImage
from phoneemu.savestates import export_context, load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import controlled_library  # noqa: F401
from test_ot756_flash_execute import until


BASE, C300, C30C, C310, C31C = 0x06000800, 0x0600C300, 0x0600C30C, 0x0600C310, 0x0600C31C
CLOCK8, PIN81C, DISCARD = 0x06000008, 0x0600081C, 0x0600C314
STACK_BASE, STACK_SIZE = 0x0314BC28, 0x640
P, W, S = 0x0314C208, 0x0314C1F8, 0x0314C1E0
TCB = 0x1F7C
CALLBACKS = (0x03B45059, 0x03B451B9, 0x03B44D6B, 0x03B44DA5)
CALLBACK_BASE = 0x03164558


def seed(machine, *, tcb=TCB, flag=1):
    """Synthetic valid native task/frame metadata; no guest task creation claim."""
    machine.profile = replace(machine.profile, counter_ticks_per_opportunity=32)
    for address, value in ((0x660, 0x1A3C), (0x664, 50), (0x668, 0x40),
                           (0x32DC, 0x2C), (0x2D30, tcb), (0x2D34, 0x80000000)):
        machine.w32(address, value)
    machine.write(tcb, bytes(0x40))
    for offset, value in ((0x14, STACK_BASE + STACK_SIZE - 0x28), (0x18, STACK_BASE),
                          (0x1C, STACK_SIZE), (0x34, 0x14), (0x3C, 1)):
        machine.w32(tcb + offset, value)
    machine.w32(STACK_BASE, 0x03B3D6A1)
    machine.write(P, b'\xA5' * 0x58)
    machine.w32(P + 0x54, 0x03B80EF3)
    machine.write(0x03169D90, bytes([flag]))
    machine.write(0x0315F59F, b'\x5A')
    machine.write(CALLBACK_BASE, b'\xA5' * 0x10)
    machine.write(0x56F0, b'\xCD\xAB')
    machine.board.configuration[BASE] = 0x14  # Explicit prior-startup fixture state.
    machine.uc.reg_write(UC_ARM_REG_CPSR, 0x33)
    for register, value in ((4, 0x03162BD0), (5, 1), (6, 0), (7, 0),
                            (10, STACK_BASE), (13, P), (14, 0x03B80EF3)):
        machine.cpu.set_reg(register, value)
    # Original task BL creates B45FDA's saved caller; its PUSH and BB938C's
    # PUSH create the inner ownership frame using original instructions.
    machine.cpu.branch(0x03B3D765)
    return machine


def stop(machine, address):
    until(machine, address, budget=500, quantum=20)


@pytest.fixture
def setup(controlled_library):
    machine = seed(controlled_library)
    stop(machine, 0x03BB93A0)
    assert machine.cpu.reg(13) == S and machine.board.interrupts.depth == 1
    assert machine.board.aux_serial_config.step == 0
    return machine


def protected(machine):
    component = machine.board.aux_serial_config
    return (export_context(machine.cpu.save(), machine.cpu),
            deepcopy({key: value for key, value in vars(component).items()
                      if key not in ('machine', 'firmware')}),
            machine.read(S, 0x80), machine.read(CALLBACK_BASE, 0x10),
            machine.read(0x56D8, 0x1A), machine.board.interrupts.snapshot(),
            machine.board.power.summary(), dict(machine.board.configuration),
            machine.board.requested_clock_mask, machine.flash.snapshot(),
            machine.device_transaction)


def test_virtual_reset_configuration_needs_no_firmware_and_has_no_ready_or_power_effect():
    owner = SimpleNamespace()
    component = aux_module.AuxSerialConfig(owner)
    owner.board = SimpleNamespace(machine=owner, aux_serial_config=component)
    assert component.configuration == {a: 0 for a in (C300, C30C, C310, C31C, CLOCK8, PIN81C)}
    assert component.step == 0 and component.owner is None
    component.validate_state()
    json.dumps(component.summary())


def test_native_zero_conditional_skips_first_helper_without_authorizing_its_registers(controlled_library):
    machine = seed(controlled_library, flag=0)
    before = deepcopy(machine.board.aux_serial_config.summary()), machine.board.power.phase, machine.board.power.pending
    stop(machine, 0x03B45FE8)
    assert machine.cpu.reg(13) == W and machine.board.interrupts.depth == 0
    assert machine.read(0x0315F59F, 1) == b'\0'
    assert (machine.board.aux_serial_config.summary(), machine.board.power.phase, machine.board.power.pending) == before
    assert machine.read(0x56F0, 2) == b'\xCD\xAB'


@pytest.mark.parametrize('tcb', (TCB, 0x1EBC))
def test_original_task_call_executes_both_configuration_pairs_and_native_publications(controlled_library, tcb):
    """Original bounded BL/driver/callback/delay/POP; synthetic task preconditions."""
    machine = seed(controlled_library, tcb=tcb)
    component = machine.board.aux_serial_config
    old_power = deepcopy(machine.board.power.summary())
    old_board = dict(machine.board.configuration)
    old_flash = machine.flash.snapshot()
    native_stores = []
    def record(uc, pc, width, data):
        if pc in (0x03BB948A, 0x03B46010, 0x03B3D768):
            native_stores.append((pc, machine.read(0x56F0, 2),
                                  machine.read(CALLBACK_BASE, 0x10)))
    hook = machine.uc.hook_add(UC_HOOK_CODE, record)
    try:
        stop(machine, 0x03B3D768)
    finally:
        machine.uc.hook_del(hook)
    assert component.step == 29 and component.owner is None
    assert component.retired_primary_sp == S and component.retired_outer_sp == W
    assert component.configuration == {C300: 0xA150, C30C: 0xA000, C310: 0x100,
                                        C31C: 0x300, CLOCK8: 0x8000, PIN81C: 8}
    assert native_stores[0][0] == 0x03BB948A and native_stores[0][1] == b'\0\0'
    assert native_stores[0][2] == b'\xA5' * 0x10
    assert native_stores[1][0] == 0x03B46010
    assert native_stores[1][2] == b''.join(v.to_bytes(4, 'little') for v in CALLBACKS)
    assert native_stores[2][0] == 0x03B3D768
    assert machine.cpu.reg(13) == P
    assert [machine.cpu.reg(r) for r in (4, 5, 6, 7, 10)] == [0x03162BD0, 1, 0, 0, STACK_BASE]
    assert machine.board.interrupts.depth == 0 and machine.board.interrupts.causes == 0
    assert machine.board.aux_serial_config.summary()['step'] == 29
    assert machine.board.configuration == old_board
    assert machine.board.power.phase == 'idle' and machine.board.power.pending is None
    after_power = machine.board.power.summary()
    for name in ('elapsed_ticks', 'epochs'):
        assert after_power.pop(name) > old_power.pop(name)
    assert after_power == old_power
    after_flash = machine.flash.snapshot()
    assert after_flash.pop('elapsed_ticks') > old_flash.pop('elapsed_ticks')
    assert after_flash == old_flash and machine.device_transaction is None
    component.validate_state()
    json.dumps(machine.summary())


def test_base_snapshot_is_zero_input_not_last_command_or_host_shadow_write(setup):
    machine = setup
    stop(machine, 0x03BB9484)
    assert machine.board.aux_serial_config.step == 25
    assert machine.cpu.reg(0) == BASE
    assert machine.read(0x56F0, 2) == b'\xCD\xAB'
    stop(machine, 0x03BB9486)
    assert machine.board.aux_serial_config.step == 26 and machine.cpu.reg(0) == 0
    assert machine.read(0x56F0, 2) == b'\xCD\xAB'  # Original STRH has not executed.
    assert machine.board.configuration[BASE] == 0x14
    stop(machine, 0x03BB948A)
    assert machine.read(0x56F0, 2) == b'\0\0'
    assert machine.board.aux_serial_config.owner['primary_frame'] is None


@pytest.mark.parametrize('address', (0x0600C304, 0x0600C308, 0x0600C318, 0x0600C320))
@pytest.mark.parametrize('operation', ('read', 'write'))
def test_fifo_status_and_holes_remain_strict_without_mutating_configuration(setup, address, operation):
    machine = setup
    before = protected(machine)
    with pytest.raises(Trap):
        if operation == 'read': machine.board.read(address, 2)
        else: machine.board.write(address, 2, 0)
    assert protected(machine) == before


@pytest.mark.parametrize('width,value', ((1, 0x200), (4, 0x200), (True, 0x200), (2, 0x201), (2, True)))
def test_first_command_requires_original_halfword_and_exact_source_value(setup, width, value):
    machine = setup
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(BASE, width, value)
    assert protected(machine) == before


@pytest.mark.parametrize('changed', (
    'pc', 'lr', 'mode', 'arm', 'sp', 'gate', 'base-register', 'source-register',
    'current-tcb', 'pool', 'stack-geometry', 'entry', 'saved-return', 'flag',
    'image', 'code', 'foreign-transaction', 'remap',
))
def test_first_command_requires_image_original_context_and_dynamic_native_ownership(setup, changed):
    machine = setup
    if changed == 'pc': machine.cpu.branch(0x03BB93A3)
    elif changed == 'lr': machine.cpu.set_reg(14, 0x03B45FE7)
    elif changed == 'mode': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x32)
    elif changed == 'arm': machine.uc.reg_write(UC_ARM_REG_CPSR, 0x13)
    elif changed == 'sp': machine.cpu.set_reg(13, S + 4)
    elif changed == 'gate': machine.board.interrupts.depth = 0
    elif changed == 'base-register': machine.cpu.set_reg(1, BASE + 4)
    elif changed == 'source-register': machine.cpu.set_reg(0, 0x201)
    elif changed == 'current-tcb': machine.w32(0x2D30, TCB + 1)
    elif changed == 'pool': machine.w32(0x664, 49)
    elif changed == 'stack-geometry': machine.w32(TCB + 0x18, STACK_BASE + 4)
    elif changed == 'entry': machine.w32(STACK_BASE, 0x03B3D6A3)
    elif changed == 'saved-return': machine.w32(S + 0x14, 0x03B45FE7)
    elif changed == 'flag': machine.write(0x0315F59F, b'\0')
    elif changed == 'image': machine.firmware = SimpleNamespace(data=b'bad', file_data=b'bad', sha256='bad')
    elif changed == 'code': machine.memory.write_code(0x03BB938C, b'\0\0')
    elif changed == 'foreign-transaction': machine.device_transaction = (machine.flash, BASE, BASE + 2)
    elif changed == 'remap': machine.remapped = False
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(BASE, 2, 0x200)
    assert protected(machine) == before


def replace_canonical_raw_with_changed_tail(machine, monkeypatch):
    """Preserve every guarded code span while invalidating the actual image."""
    image = machine.firmware
    assert type(image) is FirmwareImage
    claimed = image.sha256
    assert all(offset + size < len(image.file_data) - 1
               for _, offset, size in aux_module.CODE_SPANS)
    replacement = image.file_data[:-1] + bytes([image.file_data[-1] ^ 1])
    object.__setattr__(image, 'data', replacement)
    object.__setattr__(image, 'file_data', replacement)
    # A claimed identity cannot replace hashing/pinning the actual raw bytes.
    monkeypatch.setattr(FirmwareImage, 'sha256', property(lambda self: claimed))
    assert image.sha256 == claimed and hashlib.sha256(replacement).hexdigest() != claimed
    return image


def test_first_command_hashes_canonical_actual_raw_despite_unchanged_code_and_claimed_identity(setup, monkeypatch):
    machine = setup
    component = machine.board.aux_serial_config
    assert component.firmware is None
    image = replace_canonical_raw_with_changed_tail(machine, monkeypatch)
    assert machine.firmware is image and image.data is image.file_data
    before = protected(machine)
    with pytest.raises(Trap, match='actual image/raw identity'):
        machine.board.write(BASE, 2, 0x200)
    assert protected(machine) == before
    assert component.step == 0 and component.firmware is None


def test_cached_proof_rejects_same_canonical_image_with_replaced_raw_before_next_read(setup, monkeypatch):
    machine = setup
    stop(machine, 0x03BB93B0)
    component = machine.board.aux_serial_config
    assert component.step == 1
    cached = component.firmware
    image = replace_canonical_raw_with_changed_tail(machine, monkeypatch)
    assert image is cached[0] and image.data is not cached[1]
    before = protected(machine)
    with pytest.raises(Trap, match='image object/raw backing identity changed'):
        machine.board.read(C300, 2)
    assert protected(machine) == before
    assert component.step == 1 and component.firmware is cached


@pytest.mark.parametrize('shape', ('wrong-address', 'wide-end', 'float-bounds', 'list', 'long-tuple'))
def test_native_write_accepts_no_approximate_or_malformed_board_transaction(setup, shape):
    machine = setup
    transaction = {
        'wrong-address': (machine.board, BASE + 2, BASE + 4),
        'wide-end': (machine.board, BASE, BASE + 4),
        'float-bounds': (machine.board, float(BASE), float(BASE + 2)),
        'list': [machine.board, BASE, BASE + 2],
        'long-tuple': (machine.board, BASE, BASE + 2, 0),
    }[shape]
    machine.device_transaction = transaction
    contents = list(transaction)
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(BASE, 2, 0x200)
    assert protected(machine) == before
    assert machine.device_transaction is transaction and list(transaction) == contents


def test_read_does_not_borrow_a_matching_board_write_transaction(setup):
    machine = setup
    stop(machine, 0x03BB93B0)
    assert machine.board.aux_serial_config.step == 1
    transaction = (machine.board, C300, C300 + 2)
    machine.device_transaction = transaction
    before = protected(machine)
    with pytest.raises(Trap): machine.board.read(C300, 2)
    assert protected(machine) == before and machine.device_transaction is transaction


def test_saved_active_lease_cannot_validate_inside_a_board_write_transaction(setup):
    machine = setup
    stop(machine, 0x03BB93A2)
    transaction = (machine.board, BASE, BASE + 2)
    machine.device_transaction = transaction
    before = protected(machine)
    with pytest.raises(ValueError): machine.board.aux_serial_config.validate_state()
    assert protected(machine) == before and machine.device_transaction is transaction


@pytest.mark.parametrize('changed', ('source', 'frame', 'stored-read', 'code'))
def test_native_read_to_write_lease_revalidates_before_committing_configuration(setup, changed):
    machine = setup
    stop(machine, 0x03BB93D8)
    component = machine.board.aux_serial_config
    assert component.step == 6 and component.configuration[C310] == 0
    if changed == 'source': machine.cpu.set_reg(6, 0x101)
    elif changed == 'frame': machine.w32(S + 4, machine.u32(S + 4) ^ 1)
    elif changed == 'stored-read': component.configuration[C300] = 1
    elif changed == 'code': machine.memory.write_code(0x03BB93B0, b'\0\0')
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(C310, 2, 0x100)
    assert protected(machine) == before


@pytest.mark.parametrize('slot', (0, 3))
def test_outer_pair_requires_actual_original_callback_registration_slots(setup, slot):
    machine = setup
    stop(machine, 0x03B4601A)
    assert machine.board.aux_serial_config.step == 26
    assert machine.read(CALLBACK_BASE, 0x10) == b''.join(v.to_bytes(4, 'little') for v in CALLBACKS)
    machine.w32(CALLBACK_BASE + slot * 4, CALLBACKS[slot] ^ 2)
    before = protected(machine)
    with pytest.raises(Trap): machine.board.write(BASE, 2, 0x200)
    assert protected(machine) == before


@pytest.mark.parametrize('boundary', (0x03BB9BF4, 0x03BB93D8))
def test_active_lease_state_restores_inside_native_delay_or_before_stored_write(setup, tmp_path, boundary):
    machine = setup
    stop(machine, boundary)
    assert 0 < machine.board.aux_serial_config.step < 26
    before = protected(machine)
    path = tmp_path / 'active-aux.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == before
    assert restored.board.aux_serial_config.machine is restored
    assert restored.board.aux_serial_config.firmware[0] is restored.firmware
    assert restored.board.aux_serial_config.firmware is not machine.board.aux_serial_config.firmware
    json.dumps(restored.summary())
    stop(restored, 0x03B3D768)
    assert restored.board.aux_serial_config.step == 29
    assert restored.board.aux_serial_config.owner is None
    assert restored.cpu.reg(13) == P and restored.board.interrupts.depth == 0


def test_retired_primary_frame_can_be_reused_before_outer_pair_and_completed_state(setup, tmp_path):
    machine = setup
    stop(machine, 0x03B45FE8)
    component = machine.board.aux_serial_config
    assert component.step == 26 and component.owner['primary_frame'] is None
    machine.write(S, b'\x5A' * 0x18)
    component.validate_state()
    path = tmp_path / 'retired-inner.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    stop(restored, 0x03B3D768)
    assert restored.board.aux_serial_config.step == 29
    # A fully completed endpoint retains no lease on expired TCB/frame/flags.
    restored.write(S, b'\xC3' * 0x80)
    restored.w32(0x2D30, 0)
    restored.w32(STACK_BASE, 0)
    restored.write(0x0315F59F, b'\0')
    restored.board.aux_serial_config.validate_state()
    done = tmp_path / 'completed-aux.ppst'; save_state(restored, done)
    adopted = load_state(restored, done)
    assert adopted.board.aux_serial_config.step == 29
    assert adopted.board.aux_serial_config.owner is None


@pytest.mark.parametrize('changed', ('step-bool', 'configuration-float', 'configuration-float-key',
                                    'primary-frame-type', 'retired-field'))
def test_saved_active_configuration_rejects_malformed_typed_phase_or_lease(setup, changed):
    machine = setup
    stop(machine, 0x03BB93A2)
    component = machine.board.aux_serial_config
    if changed == 'step-bool': component.step = True
    elif changed == 'configuration-float': component.configuration[C300] = 0.0
    elif changed == 'configuration-float-key':
        component.configuration[float(C300)] = component.configuration.pop(C300)
    elif changed == 'primary-frame-type': component.owner['primary_frame'] = bytearray(component.owner['primary_frame'])
    elif changed == 'retired-field': component.retired_primary_sp = S
    before = protected(machine)
    with pytest.raises(ValueError): component.validate_state()
    assert protected(machine) == before


def test_old_auxiliary_policy_rejects_before_constructing_or_adopting_replacement(setup, tmp_path, monkeypatch):
    machine = setup
    before = protected(machine)
    path = tmp_path / 'old-aux.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(aux_module, 'POLICY', 'ot756-native-1007-aux-config-obsolete')
        save_state(machine, path)
    def forbidden(*args): pytest.fail('old auxiliary policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


def test_shared_base_does_not_allow_cold_power_to_overlap_an_active_configuration_lease(setup):
    machine = setup
    stop(machine, 0x03BB93A2)
    machine.cpu.branch(0x03B4279B)
    before = protected(machine)
    with pytest.raises(Trap, match='cold power cannot overlap'):
        machine.board.write(BASE, 2, 0x10)
    assert protected(machine) == before


def test_reset_shared_base_dispatch_still_calls_the_existing_cold_power_endpoint(setup, monkeypatch):
    machine = setup
    assert machine.board.aux_serial_config.step == 0
    machine.cpu.branch(0x03B4279B)
    seen = []
    monkeypatch.setattr(machine.board.power, 'write', lambda *args: seen.append(args))
    machine.board.write(BASE, 2, 0x10)
    assert seen == [(BASE, 2, 0x10)]
    assert machine.board.aux_serial_config.step == 0
