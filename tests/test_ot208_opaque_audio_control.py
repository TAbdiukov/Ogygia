"""The FIR-enable echo preserves unknown bits until a known native overwrite."""
import hashlib
import os
import struct

import pytest

from ot208 import opaque_audio_control as opaque
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    monkeypatch.setattr(opaque, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    low, sram = bytearray(0x100000), bytearray(0xA000)
    struct.pack_into('<I', sram, 0x100C, opaque.NESTED_RETURN)
    struct.pack_into('<I', sram, 0x1024, opaque.SAVED_RETURN)
    low[0x45BA8] = 1
    copies = []
    for index, (name, source, destination, _) in enumerate(opaque.RAM_COPIES):
        data = bytes((index + offset) & 0xFF for offset in range(90))
        low[source:source + 90] = data
        copies.append(dict(name=name, source=source, destination=destination, writes=45,
            expected_writes=45, complete=True, captured_sha256_le16=hashlib.sha256(data).hexdigest()))
    states = dict(sherif=dict(enabled=True, active=True, firmware_sha256=opaque.UNLOCKED_SHA256),
        audio=dict(firmware_sha256=opaque.UNLOCKED_SHA256, writes=18, expected_writes=18,
            complete=True, native_index=0,
            parameter_sha256=hashlib.sha256(struct.pack('<H', 2) + image[0x2370D4:0x2370F6]).hexdigest()),
        bridge=dict(firmware_sha256=opaque.UNLOCKED_SHA256, writes=31, expected_writes=31,
            complete=True, source=opaque.BRIDGE_SOURCE, destination=opaque.BRIDGE_DESTINATION,
            captured_sha256_le16=hashlib.sha256(image[0x237398:0x2373D6]).hexdigest(),
            ram_copies_complete=True, total_writes=121, ram_copies=copies))
    mask, afe, records = [0], [0], []
    def read(address, size):
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('opaque audio guard read device/unknown memory')
    def record(*, value, pc):
        assert mask[0] == 0 and value == 3 and pc == opaque.STORE_PC
        mask[0] = 3
        records.append((value, pc))
    arguments = dict(memory_read=read, sherif_snapshot=lambda: states['sherif'], audio_snapshot=lambda: states['audio'],
        bridge_snapshot=lambda: states['bridge'], record_partial=record, word_known_mask=lambda address: mask[0],
        known_afe_value=lambda: afe[0])
    model = opaque.OpaqueDSPAudioControl(image, enabled=True, **arguments)
    return dict(model=model, image=image, low=low, sram=sram, states=states, mask=mask, afe=afe,
                records=records, arguments=arguments)


def issue(model, **changes):
    arguments = dict(address=opaque.ADDRESS, width=2, pc=opaque.READ_PC, sp=0x40001000, r2=opaque.ADDRESS)
    arguments.update(changes)
    return model.read_override(**arguments)


def instruction(model, pc, *, afe=0, **changes):
    arguments = dict(r0=afe, r1=8, r2=opaque.AFE_ADDRESS, cpsr=0x20000033, sp=0x40001000)
    arguments.update(changes)
    model.observe_instruction(pc, **arguments)


def up_to_store(model):
    assert issue(model) == 0
    for pc in opaque.FOLLOWING_PCS[:3]:
        instruction(model, pc)


def board_store(model, **changes):
    arguments = dict(address=opaque.ADDRESS, width=2, value=3, pc=opaque.STORE_PC, sp=0x40001000)
    arguments.update(changes)
    return model.write_override(**arguments)


def observed_store(model, **changes):
    arguments = dict(address=opaque.ADDRESS, size=2, value=3, pc=opaque.STORE_PC)
    arguments.update(changes)
    model.observe_guest_write(**arguments)


def test_default_disabled_never_resolves_the_shared_word_or_queries_afe(fixture):
    def unexpected():
        raise AssertionError('disabled policy accessed a device')
    arguments = fixture['arguments'] | dict(known_afe_value=unexpected)
    model = opaque.OpaqueDSPAudioControl(fixture['image'], **arguments)
    assert issue(model) is None and not model.sequence_pending
    assert not model.write_override(opaque.ADDRESS, 2, 3, pc=opaque.STORE_PC)
    assert model.snapshot()['known_mask'] is None


@pytest.mark.parametrize('observer_first', [False, True])
@pytest.mark.parametrize('afe', [0, 0x8000, 0xFFFF])
def test_both_callback_orders_record_only_mask3_and_known_afe_read_discards_taint(fixture, observer_first, afe):
    model = fixture['model']
    fixture['afe'][0] = afe
    up_to_store(model)
    first, second = (observed_store, board_store) if observer_first else (board_store, observed_store)
    first(model)
    second(model)
    for pc in opaque.FOLLOWING_PCS[3:]:
        instruction(model, pc, afe=afe)
    state = model.snapshot()
    assert not model.sequence_pending and state['discarded_register_and_flags_verified']
    assert fixture['records'] == [(3, opaque.STORE_PC)] and state['known_mask'] == 3
    assert state['unknown_mask'] == 0xFFFC and state['known_afe_clobber'] == afe
    assert issue(model) is None  # Future full reads are the SHERIF owner's responsibility.
    assert not model.write_override(opaque.ADDRESS, 2, 0x8000, pc=0x081851C0)
    fixture['mask'][0] = 0xFFFF  # Native full8000 overwrite releases the partial word.
    assert model.snapshot()['unknown_mask'] == 0


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(pc=opaque.READ_PC + 2),
    dict(r2=0), dict(sp=None), dict(sp=0x50000000), dict(sp=0x40001002)])
def test_only_exact_native_read_context_can_start_the_audio_echo(fixture, changes):
    with pytest.raises(Trap):
        issue(fixture['model'], **changes)
    assert not fixture['records'] and not fixture['model'].sequence_pending


@pytest.mark.parametrize('target', ['helper', 'caller', 'nested_return', 'outer_return', 'flag', 'ram_source',
                                  'bridge31', 'bridge45', 'audio', 'sherif'])
def test_completed_copy_sources_live_code_and_both_return_frames_are_required(fixture, target):
    if target in ('helper', 'caller'):
        fixture['image'][0x1854DC if target == 'helper' else 0x18515E] ^= 1
    elif target in ('nested_return', 'outer_return'):
        fixture['sram'][0x100C if target == 'nested_return' else 0x1024] ^= 2
    elif target == 'flag':
        fixture['low'][0x45C00] = 1
    elif target == 'ram_source':
        fixture['low'][opaque.RAM_COPIES[0][1]] ^= 1
    elif target == 'bridge31':
        fixture['states']['bridge']['writes'] = 30
    elif target == 'bridge45':
        fixture['states']['bridge']['ram_copies'][1]['writes'] = 44
    else:
        fixture['states'][target]['firmware_sha256'] = 'bad'
    with pytest.raises(Trap):
        issue(fixture['model'])


@pytest.mark.parametrize('afe', [None, True, -1, 0x10000])
def test_an_unknown_afe_clobber_source_cannot_authorize_the_echo(fixture, afe):
    fixture['afe'][0] = afe
    with pytest.raises(Trap, match='no known retained'):
        issue(fixture['model'])


@pytest.mark.parametrize('failure', ['irq', 'missing_board', 'missing_observer', 'duplicate_board', 'duplicate_observer',
    'wrong_write', 'wrong_width', 'wrong_value', 'changed_code', 'changed_afe', 'r0', 'r1', 'r2', 'flags'])
def test_unknown_bits_and_flags_cannot_escape_before_the_known_afe_clobber(fixture, failure):
    model = fixture['model']
    up_to_store(model)
    with pytest.raises(Trap):
        if failure == 'irq':
            instruction(model, 0x18)
        elif failure == 'missing_board':
            observed_store(model)
            instruction(model, 0x08185528)
        elif failure == 'missing_observer':
            board_store(model)
            instruction(model, 0x08185528)
        elif failure == 'duplicate_board':
            board_store(model)
            board_store(model)
        elif failure == 'duplicate_observer':
            observed_store(model)
            observed_store(model)
        elif failure == 'wrong_write':
            observed_store(model, address=0x40001000)
        elif failure == 'wrong_width':
            observed_store(model, size=4)
        elif failure == 'wrong_value':
            board_store(model, value=0)
        else:
            board_store(model)
            observed_store(model)
            if failure == 'changed_code':
                fixture['image'][0x185528] ^= 1
                instruction(model, 0x08185528)
            elif failure == 'changed_afe':
                instruction(model, 0x08185528)
                fixture['afe'][0] = 8
                instruction(model, 0x0818552A)
            else:
                for pc in opaque.FOLLOWING_PCS[3:-1]:
                    instruction(model, pc)
                # A wrong R0 must differ from the known zero AFE value.
                instruction(model, 0x0818552E, **{dict(flags='cpsr').get(failure, failure): 1})
    assert model.sequence_pending and len(fixture['records']) <= 1


def test_known_word_does_not_need_an_opaque_response_and_partial_word_is_not_reinitialized(fixture):
    fixture['mask'][0] = 0xFFFF
    assert issue(fixture['model']) is None
    fixture['mask'][0] = 3
    with pytest.raises(Trap, match='partially initialized'):
        issue(fixture['model'])


def test_factory_checks_external_identity_and_typed_enable(fixture):
    with pytest.raises(ValueError, match='identity mismatch'):
        opaque.OpaqueDSPAudioControl(fixture['image'][:-1], **fixture['arguments'])
    with pytest.raises(ValueError, match='boolean'):
        opaque.OpaqueDSPAudioControl(fixture['image'], enabled=1, **fixture['arguments'])


def test_external_raw_audio_echo_is_nonessential_across_all_words_and_known_afe_extremes():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_CPSR
    image, _ = load_unlocked(path)
    assert hashlib.sha256(image.data[0x185520:0x18552E]).hexdigest() == (
        'd39bf508e1e18ea0b8a059a291ffcfecf5c16e480d33d26039463ade81d68b2f')
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0x08000000, 0x400000), (0x58000000, 0x1000), (0x80400000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image.data)
    registers = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_CPSR)
    for afe in (0, 0x8000, 0xFFFF):
        cpu.mem_write(opaque.AFE_ADDRESS, afe.to_bytes(2, 'little'))
        baseline = None
        for value in range(65536):
            cpu.reg_write(UC_ARM_REG_R2, opaque.ADDRESS)
            cpu.reg_write(UC_ARM_REG_CPSR, 0xA00000F3)
            cpu.mem_write(opaque.ADDRESS, value.to_bytes(2, 'little'))
            cpu.emu_start(opaque.READ_PC | 1, 0x0818552E, count=10)
            assert int.from_bytes(cpu.mem_read(opaque.ADDRESS, 2), 'little') == value | 3
            result = tuple(cpu.reg_read(register) for register in registers)
            if baseline is None:
                baseline = result
            assert result == baseline
        assert baseline[:3] == (afe, 8, opaque.AFE_ADDRESS)
        assert baseline[3] & 0xF0000000 == 0x20000000
