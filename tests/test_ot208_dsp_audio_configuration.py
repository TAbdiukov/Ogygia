"""Observed audio parameter requests are retained without DSP responses."""
import hashlib
import os
import struct

import pytest

from ot208 import dsp_audio_configuration as audio
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


def completed_bootstrap():
    return dict(firmware_sha256=audio.UNLOCKED_SHA256, complete=True, writes=12,
                parent_configuration_complete=True, parent_writes=18, parent_rmw_reads=3)


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    image[audio.LENGTH_TABLE - 0x08000000] = 17
    values = (2, *(0x123 + 37 * index for index in range(17)))
    struct.pack_into('<17H', image, audio.PARAMETER_TABLE - 0x08000000, *values[1:])
    monkeypatch.setattr(audio, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    sram = bytearray(0xA000)
    struct.pack_into('<I', sram, 0x1004, 0x08185101)
    state = completed_bootstrap()
    reads = []
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('audio component attempted a device or unknown memory read')
    model = audio.DSPAudioConfiguration(image, memory_read=read, bootstrap_snapshot=lambda: state)
    return dict(model=model, image=image, sram=sram, state=state, values=values, reads=reads, read=read)


def store(fixture, index=0, **changes):
    arguments = dict(address=audio.DESTINATION + 2 * index, width=2, value=fixture['values'][index],
        pc=audio.HEADER_PC if index == 0 else audio.DATA_PC, sp=0x40001000,
        r2=17, r3=audio.PARAMETER_TABLE + 2 * index)
    arguments.update(changes)
    return fixture['model'].write_override(**arguments)


def test_header_and_seventeen_external_words_are_retained_in_native_order(fixture):
    model = fixture['model']
    for index in range(18):
        address = audio.DESTINATION + 2 * index
        with pytest.raises(Trap, match='no prior MCU-authored'):
            model.read_override(address, 2)
        assert store(fixture, index)
        assert model.read_override(address, 2) == fixture['values'][index]
    state = model.snapshot()
    assert state['complete'] and state['writes'] == 18 and state['expected_writes'] == 18
    assert state['parameter_sha256'] == hashlib.sha256(struct.pack('<18H', *fixture['values'])).hexdigest()
    assert state['acknowledgements_and_audio_results'] == 'unsupported'
    assert not any(0x50000000 <= address < 0x70000000 for address, _ in fixture['reads'])
    with pytest.raises(Trap, match='repeated'):
        store(fixture)


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True), dict(value=0),
    dict(value=True), dict(pc=audio.DATA_PC), dict(address=audio.DESTINATION + 2),
    dict(r2=8), dict(r2=None), dict(r3=audio.PARAMETER_TABLE + 34),
    dict(sp=None), dict(sp=0x50000000), dict(sp=0x40001002)])
def test_different_indices_widths_values_and_context_cannot_start_a_request(fixture, changes):
    with pytest.raises(Trap):
        store(fixture, **changes)
    assert fixture['model'].index == 0 and fixture['model'].registers == {}


@pytest.mark.parametrize('target', ['helper', 'caller', 'length', 'parameters', 'saved_return', 'bootstrap'])
def test_start_requires_live_native_sources_exact_caller_and_completed_bootstrap(fixture, target):
    if target == 'saved_return':
        fixture['sram'][0x1004] ^= 2
    elif target == 'bootstrap':
        fixture['state']['parent_configuration_complete'] = False
    else:
        offset = dict(helper=0xD9FA8, caller=0x1850FC,
                      length=0x2370C8, parameters=0x2370D4)[target]
        fixture['image'][offset] ^= 1
    with pytest.raises(Trap):
        store(fixture)
    assert fixture['model'].index == 0


@pytest.mark.parametrize('failure', ['order', 'source_pointer', 'source_bytes', 'frame', 'instruction'])
def test_every_following_word_keeps_native_source_code_and_frame(fixture, failure):
    store(fixture)
    index, changes = 1, {}
    if failure == 'order':
        index = 2
    elif failure == 'source_pointer':
        changes['r3'] = audio.PARAMETER_TABLE
    elif failure == 'source_bytes':
        fixture['image'][0x2370D4] ^= 1
    elif failure == 'frame':
        changes['sp'] = 0x40002000
    else:
        fixture['image'][0xD9FCC] ^= 1
    with pytest.raises(Trap):
        store(fixture, index, **changes)
    assert fixture['model'].index == 1


def test_unrelated_mailboxes_algorithms_and_later_audio_fields_stay_unowned(fixture):
    model = fixture['model']
    for address in (0x50000000, 0x58000000, 0x580002A2, 0x580002C8, 0x580003FC, 0x60100000):
        assert model.read_override(address, 2) is None
        assert not model.write_override(address, 2, 0, pc=0)
    with pytest.raises(Trap, match='aligned halfword'):
        model.read_override(audio.DESTINATION, 4)


def test_factory_requires_runtime_image_identity(fixture):
    with pytest.raises(ValueError, match='identity mismatch'):
        audio.DSPAudioConfiguration(fixture['image'][:-1], memory_read=fixture['read'], bootstrap_snapshot=lambda: {})


def test_real_external_helper_emits_exact_header_and_seventeen_original_parameters():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (0x58000000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image.data)
    for register, value in ((UC_ARM_REG_R0, audio.DESTINATION), (UC_ARM_REG_R1, 2),
                            (UC_ARM_REG_R2, 0), (UC_ARM_REG_SP, 0x40005000), (UC_ARM_REG_LR, 0x08185101)):
        cpu.reg_write(register, value)
    model = audio.DSPAudioConfiguration(image.data, memory_read=cpu.mem_read, bootstrap_snapshot=completed_bootstrap)
    writes, reads = [], []
    def written(cpu, access, address, width, value, user):
        if 0x58000000 <= address < 0x58001000:
            assert model.write_override(address, width, value, pc=cpu.reg_read(UC_ARM_REG_PC),
                sp=cpu.reg_read(UC_ARM_REG_SP), r2=cpu.reg_read(UC_ARM_REG_R2), r3=cpu.reg_read(UC_ARM_REG_R3))
            writes.append((address, width, value))
    def read(cpu, access, address, width, value, user):
        if 0x58000000 <= address < 0x58001000:
            reads.append((address, width))
    cpu.hook_add(UC_HOOK_MEM_WRITE, written)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.emu_start(0x080D9FA9, 0x08185100, count=1000)
    assert model.snapshot()['complete'] and not reads
    assert len(writes) == 18 and writes[0] == (audio.DESTINATION, 2, 2)
    assert [value for _, _, value in writes[1:]] == list(struct.unpack_from('<17H', image.data, 0x2370D4))
