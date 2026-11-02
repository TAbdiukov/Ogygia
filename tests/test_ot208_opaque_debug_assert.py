"""A proven nonessential RMW preserves unknown bits rather than inventing reset."""
import hashlib
import os
import struct

import pytest

from ot208 import opaque_debug_assert as opaque
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    sram = bytearray(0xA000)
    struct.pack_into('<I', sram, 0x1014, opaque.SAVED_RETURN)
    state = dict(sherif=dict(enabled=True, active=True, firmware_sha256=opaque.UNLOCKED_SHA256),
        audio=dict(firmware_sha256=opaque.UNLOCKED_SHA256, writes=18, expected_writes=18,
            complete=True, native_index=0,
            parameter_sha256=hashlib.sha256(struct.pack('<H', 2) + image[0x2370D4:0x2370F6]).hexdigest()),
        bridge=dict(firmware_sha256=opaque.UNLOCKED_SHA256, writes=31, expected_writes=31,
            complete=True, source=opaque.BRIDGE_SOURCE, destination=opaque.BRIDGE_DESTINATION,
            captured_sha256_le16=hashlib.sha256(image[0x237398:0x2373D6]).hexdigest()))
    mask, records, reads = [0], [], []
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('opaque policy attempted a device/unbounded memory read')
    def record(*, value, pc):
        assert mask[0] == 0 and value == 4 and pc == opaque.STORE_PC
        records.append((value, pc))
        mask[0] = 4
    arguments = dict(memory_read=read, sherif_snapshot=lambda: state['sherif'], audio_snapshot=lambda: state['audio'],
        bridge_snapshot=lambda: state['bridge'], record_partial=record, word_known_mask=lambda address: mask[0])
    model = opaque.OpaqueDSPDebugControl(image, enabled=True, **arguments)
    return dict(model=model, image=image, sram=sram, state=state, mask=mask, records=records,
                reads=reads, arguments=arguments)


def issue(model, **changes):
    arguments = dict(address=opaque.ADDRESS, width=2, pc=opaque.READ_PC, sp=0x40001000, r2=opaque.ADDRESS)
    arguments.update(changes)
    return model.read_override(**arguments)


def instruction(model, pc, **changes):
    arguments = dict(r0=0x45BA8, r1=4, r2=opaque.ADDRESS, cpsr=0x20000033, sp=0x40001000)
    arguments.update(changes)
    model.observe_instruction(pc, **arguments)


def up_to_store(model):
    assert issue(model) == 0
    for pc in opaque.FOLLOWING_PCS[:3]:
        instruction(model, pc)


def board_store(model, **changes):
    arguments = dict(address=opaque.ADDRESS, width=2, value=4, pc=opaque.STORE_PC, sp=0x40001000)
    arguments.update(changes)
    return model.write_override(**arguments)


def observed_store(model, **changes):
    arguments = dict(address=opaque.ADDRESS, size=2, value=4, pc=opaque.STORE_PC)
    arguments.update(changes)
    model.observe_guest_write(**arguments)


def test_default_disabled_does_not_read_metadata_or_resolve_unknown_word(fixture):
    def unexpected():
        raise AssertionError('disabled policy accessed state')
    arguments = fixture['arguments'] | dict(sherif_snapshot=unexpected, word_known_mask=lambda address: unexpected())
    model = opaque.OpaqueDSPDebugControl(fixture['image'], **arguments)
    assert issue(model) is None and not model.sequence_pending
    assert not model.write_override(opaque.ADDRESS, 2, 4, pc=opaque.STORE_PC)
    assert model.snapshot()['known_mask'] is None


@pytest.mark.parametrize('observer_first', [False, True])
def test_board_and_global_observer_order_never_double_counts_or_marks_unknown_bits_known(fixture, observer_first):
    model = fixture['model']
    up_to_store(model)
    first, second = (observed_store, board_store) if observer_first else (board_store, observed_store)
    first(model)
    second(model)
    assert fixture['records'] == [(4, opaque.STORE_PC)] and fixture['mask'][0] == 4
    for pc in opaque.FOLLOWING_PCS[3:]:
        instruction(model, pc)
    state = model.snapshot()
    assert not model.sequence_pending and state['discarded_register_and_flags_verified']
    assert state['known_mask'] == 4 and state['unknown_mask'] == 0xFFFB
    assert state['physical_initial_word'] == 'UNKNOWN'
    # Partial-word reads now delegate to SHERIF's diagnostic rejection.
    assert issue(model) is None
    assert not model.write_override(opaque.ADDRESS, 2, 0x1234, pc=0x100)
    fixture['mask'][0] = 0xFFFF  # A later ordinary known MCU overwrite.
    assert model.snapshot()['unknown_mask'] == 0


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(pc=opaque.READ_PC + 2),
                                    dict(r2=0), dict(sp=None), dict(sp=0x50000000), dict(sp=0x40001002)])
def test_only_exact_initial_read_and_bounded_context_can_authorize_echo(fixture, changes):
    with pytest.raises(Trap):
        issue(fixture['model'], **changes)
    assert not fixture['model'].sequence_pending and not fixture['records']


@pytest.mark.parametrize('stage', ['sherif', 'audio', 'bridge'])
def test_all_native_completion_stages_are_required(fixture, stage):
    fixture['state'][stage]['firmware_sha256'] = 'bad'
    with pytest.raises(Trap):
        issue(fixture['model'])
    assert not fixture['records']


@pytest.mark.parametrize('target', ['helper', 'caller', 'return'])
def test_live_code_and_saved_caller_are_checked(fixture, target):
    if target == 'return':
        fixture['sram'][0x1014] ^= 2
    else:
        fixture['image'][opaque.HELPER[0] - 0x08000000 if target == 'helper' else opaque.CALLER[0] - 0x08000000] ^= 1
    with pytest.raises(Trap):
        issue(fixture['model'])


def test_already_known_word_needs_no_policy_and_partial_word_cannot_be_reinitialized(fixture):
    fixture['mask'][0] = 0xFFFF
    assert issue(fixture['model']) is None
    fixture['mask'][0] = 4
    with pytest.raises(Trap, match='partially initialized'):
        issue(fixture['model'])


@pytest.mark.parametrize('failure', ['irq', 'skip_observer', 'skip_board', 'duplicate_observer', 'duplicate_board',
    'wrong_write', 'wrong_width', 'wrong_value', 'sp_change', 'changed_code', 'r0', 'r1', 'r2', 'flags'])
def test_register_and_flag_uncertainty_cannot_escape_the_native_sequence(fixture, failure):
    model = fixture['model']
    up_to_store(model)
    with pytest.raises(Trap):
        if failure == 'irq':
            instruction(model, 0x18)
        elif failure == 'skip_observer':
            board_store(model)
            instruction(model, 0x08185150)
        elif failure == 'skip_board':
            observed_store(model)
            instruction(model, 0x08185150)
        elif failure == 'duplicate_observer':
            observed_store(model)
            observed_store(model)
        elif failure == 'duplicate_board':
            board_store(model)
            board_store(model)
        elif failure == 'wrong_write':
            observed_store(model, address=0x40001000)
        elif failure == 'wrong_width':
            observed_store(model, size=4)
        elif failure == 'wrong_value':
            board_store(model, value=0)
        else:
            board_store(model)
            observed_store(model)
            if failure == 'sp_change':
                instruction(model, 0x08185150, sp=0x40002000)
            elif failure == 'changed_code':
                fixture['image'][0x185150] ^= 1
                instruction(model, 0x08185150)
            else:
                for pc in opaque.FOLLOWING_PCS[3:-1]:
                    instruction(model, pc)
                instruction(model, 0x08185154, **{dict(flags='cpsr').get(failure, failure): 0})
    assert model.sequence_pending
    assert len(fixture['records']) <= 1


def test_factory_rejects_unverified_image_and_untyped_enable(fixture):
    with pytest.raises(ValueError, match='identity mismatch'):
        opaque.OpaqueDSPDebugControl(fixture['image'][:-1], **fixture['arguments'])
    with pytest.raises(ValueError, match='boolean'):
        opaque.OpaqueDSPDebugControl(fixture['image'], enabled=1, **fixture['arguments'])


def test_external_raw_echo_and_clobber_are_independent_for_all_65536_halfwords():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_CPSR
    image, _ = load_unlocked(path)
    assert hashlib.sha256(image.data[0x185148:0x185154]).hexdigest() == (
        'fa1fb48a43a38291f8161dc40c5cebe7fb4902b0e79a881a4d0e3844134ae94f')
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x08000000, 0x400000)
    cpu.mem_write(0x08000000, image.data)
    cpu.mem_map(0x58000000, 0x1000)
    registers = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_CPSR)
    baseline = None
    for value in range(65536):
        cpu.reg_write(UC_ARM_REG_R2, opaque.ADDRESS)
        cpu.reg_write(UC_ARM_REG_CPSR, 0xA00000F3)
        cpu.mem_write(opaque.ADDRESS, value.to_bytes(2, 'little'))
        cpu.emu_start(opaque.READ_PC | 1, 0x08185154, count=10)
        assert int.from_bytes(cpu.mem_read(opaque.ADDRESS, 2), 'little') == value | 4
        result = tuple(cpu.reg_read(register) for register in registers)
        if baseline is None:
            baseline = result
        assert result == baseline
    assert baseline[:3] == (0x45BA8, 4, opaque.ADDRESS)
    assert baseline[3] & 0xF0000000 == 0x20000000
