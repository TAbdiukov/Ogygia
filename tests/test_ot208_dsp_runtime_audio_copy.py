"""Fresh MCU audio output is distinct from bootstrap data and DSP replies."""
import hashlib
import os
import struct

import pytest

from ot208 import dsp_runtime_audio_copy as audio
from ot208.variant import load_unlocked
from phoneemu.errors import Trap


SP = 0x27FF4


def build_fixture(image):
    live, low = bytearray(image), bytearray(0x100000)
    struct.pack_into('<I', low, 0x8330, 0x62374)
    low[0x45BA8] = 1
    for offset, value in (*audio.SAVED_RETURNS, (0x10, 0x8330)):
        struct.pack_into('<I', low, SP + offset, value)
    values = [tuple(0x80 + 13 * index + 0x100 * stage for index in range(45)) for stage in range(2)]
    for source, words in zip(audio.SOURCES, values):
        struct.pack_into('<45H', low, source, *words)
    bridge = dict(firmware_sha256=audio.UNLOCKED_SHA256, complete=True, writes=31,
        expected_writes=31, total_writes=300, ram_copies_complete=True,
        rom_copies_complete=True, late_ram_copies_complete=True, runtime_parameter_writes=12,
        runtime_parameters=dict(enabled=True, complete=True, writes=12, expected_writes=12,
            source=0x45C14, destination=0x68217F2C, completed_copies=1))
    reads = []
    def read(address, size):
        reads.append((address, size))
        for base, data in ((0, low), (0x08000000, live)):
            if base <= address < address + size <= base + len(data):
                return bytes(data[address - base:address - base + size])
        raise AssertionError('model inspected device or unbounded memory')
    args = dict(memory_read=read, bridge_snapshot=lambda: bridge)
    model = audio.DSPRuntimeAudioCopy(image, enabled=True, **args)
    return dict(model=model, low=low, image=live, values=values, bridge=bridge, reads=reads, args=args)


@pytest.fixture
def fixture(monkeypatch):
    image = b'\xA5' * 0x400000
    monkeypatch.setattr(audio, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    return build_fixture(image)


def store(fixture, stage=0, index=0, **changes):
    address = audio.DESTINATIONS[stage] + 2 * index
    value = fixture['values'][stage][index]
    registers = ((audio.SOURCES[0] + 2 * (index + 1), audio.SOURCES[1], index, address) if stage == 0 else
                 (index, audio.SOURCES[1] + 2 * (index + 1), address, value))
    args = dict(address=address, width=2, value=value, pc=audio.STORE_PCS[stage], sp=SP,
                **dict(zip(('r0', 'r1', 'r2', 'r3'), registers)))
    args.update(changes)
    return fixture['model'].write_override(**args)


def complete(fixture):
    for stage in range(2):
        for index in range(45):
            assert store(fixture, stage, index)


def test_complete_pair_retains_only_actual_mcu_words_and_no_read_reply(fixture):
    before = dict(fixture['bridge'])
    complete(fixture)
    model, state = fixture['model'], fixture['model'].snapshot()
    assert state['complete'] and state['writes'] == state['expected_writes'] == state['total_writes'] == 90
    assert state['completed_copies'] == 1 and state['frame_sp'] == SP
    assert state['captured_sha256_le16'] == [hashlib.sha256(struct.pack('<45H', *words)).hexdigest()
                                             for words in fixture['values']]
    assert fixture['bridge'] == before and state['reads_acknowledgements_and_results'] == 'unsupported'
    for stage, destination in enumerate(audio.DESTINATIONS):
        for index, word in enumerate(fixture['values'][stage]):
            assert model.registers[destination + 2 * index] == word
        with pytest.raises(Trap, match='read outputs are UNKNOWN'):
            model.read_override(destination, 2)
    assert all(address < 0x100000 or 0x08000000 <= address < 0x08400000 for address, size in fixture['reads'])


def test_new_complete_native_pair_recaptures_fresh_source_and_keeps_history(fixture):
    complete(fixture)
    old = fixture['model'].snapshot()['captured_sha256_le16']
    for stage, source in enumerate(audio.SOURCES):
        words = tuple(0x400 + 17 * index + 0x100 * stage for index in range(45))
        fixture['values'][stage] = words
        struct.pack_into('<45H', fixture['low'], source, *words)
    complete(fixture)
    state = fixture['model'].snapshot()
    assert state['completed_copies'] == 2 and state['total_writes'] == 180
    assert state['captured_sha256_le16'] != old
    assert len(state['recent_copies']) == 2
    state['recent_copies'][0]['source_sha256_le16'][0] = 'modified caller copy'
    assert fixture['model'].snapshot()['recent_copies'][0]['source_sha256_le16'] == old


def test_disabled_and_unowned_writes_delegate_without_inspection(fixture):
    fixture['model'] = audio.DSPRuntimeAudioCopy(fixture['image'], **fixture['args'])
    assert not store(fixture) and fixture['model'].read_override(audio.DESTINATIONS[0], 2) is None
    assert not fixture['reads']
    fixture['model'].enabled = True
    for address in (0x68107E92, 0x68107F48, 0x68217F2C, 0x58000220):
        assert not fixture['model'].write_override(address, 2, 0, pc=0)
        assert fixture['model'].read_override(address, 2) is None
    assert not fixture['reads']


def test_exact_initial_edae_efca_sources_delegate_to_existing_owner(fixture):
    for index in range(45):
        assert not store(fixture, 0, index, r0=0xEDAE + 2 * (index + 1), r1=0xEFCA)
        assert not store(fixture, 1, index, r1=0xEFCA + 2 * (index + 1))
    assert not fixture['reads'] and fixture['model'].snapshot()['total_writes'] == 0


@pytest.mark.parametrize('failure', ['width', 'bool_width', 'alignment', 'value', 'bool_value', 'pc',
    'r0', 'r1', 'r2', 'r3', 'sp', 'unbounded_sp', 'stage', 'order', 'helper', 'wrapper', 'caller',
    'selection', 'outer_caller', 'saved_wrapper', 'saved_index', 'saved_selection', 'saved_outer',
    'saved_med', 'index', 'sourcebase', 'helper_disabled', 'native_flag', 'prefix', 'runtime12',
    'runtime12_count', 'runtime12_source'])
def test_admission_requires_exact_code_call_chain_native_context_and_prior_outputs(fixture, failure):
    changes, stage, index = {}, 0, 0
    if failure in ('width', 'bool_width', 'alignment', 'value', 'bool_value', 'pc', 'r0', 'r1', 'r2', 'r3', 'sp', 'unbounded_sp'):
        key = dict(bool_width='width', bool_value='value', alignment='address', unbounded_sp='sp').get(failure, failure)
        changes[key] = dict(width=4, bool_width=True, alignment=audio.DESTINATIONS[0] + 1,
            value=0x10000, bool_value=True, pc=0, r0=audio.SOURCES[0], r1=0,
            r2=1, r3=0, sp=SP + 1, unbounded_sp=0x50000000)[failure]
    elif failure in ('stage', 'order'):
        stage, index = (1, 0) if failure == 'stage' else (0, 1)
    elif failure in ('helper', 'wrapper', 'caller', 'selection', 'outer_caller'):
        fixture['image'][audio.CODE_WINDOWS[('helper', 'wrapper', 'caller', 'selection', 'outer_caller').index(failure)][0] - 0x08000000] ^= 1
    elif failure.startswith('saved_'):
        offset = dict(saved_wrapper=0xC, saved_index=0x14, saved_selection=0x24, saved_outer=0x2C, saved_med=0x4C)[failure]
        fixture['low'][SP + offset] ^= 1
    elif failure == 'index':
        fixture['low'][SP] = 1
    elif failure == 'sourcebase':
        fixture['low'][0x8330] ^= 1
    elif failure in ('helper_disabled', 'native_flag'):
        fixture['low'][0x45C00 if failure == 'helper_disabled' else 0x45BA8] ^= 1
    elif failure == 'prefix':
        fixture['bridge']['total_writes'] = 299
    else:
        if failure == 'runtime12':
            fixture['bridge']['runtime_parameters']['complete'] = False
        elif failure == 'runtime12_count':
            fixture['bridge']['runtime_parameter_writes'] = 11
        else:
            fixture['bridge']['runtime_parameters']['source'] ^= 1
    with pytest.raises(Trap):
        store(fixture, stage, index, **changes)
    assert fixture['model'].snapshot()['total_writes'] == 0 and not fixture['model'].registers


@pytest.mark.parametrize('failure', ['source_a', 'source_b', 'frame', 'bridge', 'reorder'])
def test_partial_pair_cannot_change_fresh_sources_frame_or_order(fixture, failure):
    assert store(fixture)
    changes, stage, index = {}, 0, 1
    if failure == 'source_a':
        fixture['low'][audio.SOURCES[0] + 2] ^= 1
    elif failure == 'source_b':
        fixture['low'][audio.SOURCES[1]] ^= 1
        for i in range(1, 45):
            store(fixture, 0, i)
        stage, index = 1, 0
    elif failure == 'frame':
        fixture['low'][SP + 0x1C] ^= 1
    elif failure == 'bridge':
        fixture['bridge']['runtime_parameters']['completed_copies'] = 2
        fixture['bridge']['runtime_parameter_writes'] = 24
    else:
        index = 2
    before = fixture['model'].snapshot()['total_writes']
    with pytest.raises(Trap):
        store(fixture, stage, index, **changes)
    assert fixture['model'].snapshot()['total_writes'] == before
    assert fixture['model'].snapshot()['completed_copies'] == 0


@pytest.mark.parametrize('failure', ['enable', 'image_type', 'image_identity', 'memory_callback', 'bridge_callback'])
def test_constructor_is_strict(fixture, failure):
    args = dict(firmware_data=fixture['image'], **fixture['args'])
    if failure == 'enable':
        args['enabled'] = 1
    elif failure == 'image_type':
        args['firmware_data'] = 'firmware.bin'
    elif failure == 'image_identity':
        args['firmware_data'] = b'\0' * 0x400000
    else:
        args['memory_read' if failure == 'memory_callback' else 'bridge_snapshot'] = None
    with pytest.raises(ValueError):
        audio.DSPRuntimeAudioCopy(**args)


def test_real_external_helper_emits_exactly_two45word_blocks_and_no_bridge_read():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = load_unlocked(path)[0].data
    fixture = build_fixture(image)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for base, size in ((0, 0x100000), (0x08000000, 0x400000), (0x58000000, 0x1000), (0x68107000, 0x1000)):
        cpu.mem_map(base, size)
    cpu.mem_write(0, bytes(fixture['low']))
    cpu.mem_write(0x08000000, image)
    for name, value in dict(R0=audio.SOURCES[0], R1=audio.SOURCES[1], SP=SP + 16, LR=0x0819CD1F).items():
        cpu.reg_write(getattr(arm, 'UC_ARM_REG_' + name), value)
    model = audio.DSPRuntimeAudioCopy(image, memory_read=cpu.mem_read,
        bridge_snapshot=lambda: fixture['bridge'], enabled=True)
    writes, reads, requests = [], [], []
    def write(c, access, address, width, value, user):
        if 0x68107000 <= address < 0x68108000:
            assert model.write_override(address, width, value, pc=c.reg_read(arm.UC_ARM_REG_PC),
                sp=c.reg_read(arm.UC_ARM_REG_SP), **{'r' + str(i): c.reg_read(getattr(arm, 'UC_ARM_REG_R' + str(i))) for i in range(4)})
            writes.append((address, width, value))
        elif 0x58000000 <= address < 0x58001000:
            requests.append((address, width, value))
    def read(c, access, address, width, value, user):
        if 0x58000000 <= address < 0x70000000:
            reads.append(address)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.emu_start(0x081854DD, 0x0818551C, count=1000)
    assert model.snapshot()['complete'] and model.snapshot()['total_writes'] == 90
    assert writes == [(destination + 2 * i, 2, value) for destination, words in zip(audio.DESTINATIONS, fixture['values'])
                      for i, value in enumerate(words)]
    assert requests == [(0x58000220, 2, 45), (0x58000224, 2, 45)]
    assert not reads and cpu.reg_read(arm.UC_ARM_REG_PC) == 0x0818551C
    # Stop before the separate, still-guarded SHERIF/AFE RMW requests.
