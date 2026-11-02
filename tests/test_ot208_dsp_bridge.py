"""A native bridge copy captures MCU data without fabricating DSP data."""
import hashlib
import os
import struct

import pytest

from ot208 import dsp_bridge as bridge
from phoneemu.errors import Trap


def completed_audio():
    return dict(firmware_sha256=bridge.UNLOCKED_SHA256, complete=True, writes=18,
                expected_writes=18, native_index=0)


@pytest.fixture
def fixture(monkeypatch):
    image = bytearray(b'\xA5' * 0x400000)
    values = tuple((0x0317 + 79 * index) & 0xFFFF for index in range(bridge.WORD_COUNT))
    struct.pack_into(f'<{bridge.WORD_COUNT}H', image, bridge.SOURCE - 0x08000000, *values)
    rom_values = []
    for stage, (_, source, _, count, _) in enumerate(bridge.ROM_COPIES):
        words = tuple(0x0319 + 29 * index + stage * 0x1000 for index in range(count))
        struct.pack_into(f'<{count}H', image, source - 0x08000000, *words)
        rom_values.append(words)
    monkeypatch.setattr(bridge, 'UNLOCKED_SHA256', hashlib.sha256(image).hexdigest())
    sram = bytearray(0xA000)
    struct.pack_into('<I', sram, 0x1014, bridge.SAVED_RETURN)
    struct.pack_into('<I', sram, 0xFFC, bridge.NESTED_RETURN)
    low = bytearray(0x100000)
    low[0x45BA8] = 1
    ram_values = [tuple(0x80 + 11 * index + 0x200 * stage for index in range(45)) for stage in range(2)]
    for (_, source, _, _), words in zip(bridge.RAM_COPIES, ram_values):
        struct.pack_into('<45H', low, source, *words)
    late_values = []
    for stage, (_, source, _, count, _) in enumerate(bridge.LATE_RAM_COPIES):
        words = tuple(17 * index + stage * 0x100 for index in range(count))
        struct.pack_into(f'<{count}H', low, source, *words)
        late_values.append(words)
    state, reads = completed_audio(), []
    def read(address, size):
        reads.append((address, size))
        for start, data in ((0, low), (0x08000000, image), (0x40000000, sram)):
            if start <= address < address + size <= start + len(data):
                return bytes(data[address - start:address - start + size])
        raise AssertionError('capture attempted a device or unknown memory read')
    model = bridge.DSPBridgeWrites(image, memory_read=read, audio_snapshot=lambda: state)
    return dict(model=model, image=image, values=values, sram=sram, low=low, ram_values=ram_values, rom_values=rom_values,
                late_values=late_values, state=state, reads=reads, read=read)


def store(fixture, index=0, **changes):
    address = bridge.DESTINATION + 2 * index
    arguments = dict(address=address, width=2, value=fixture['values'][index],
                     pc=bridge.STORE_PC, sp=0x40001000, r0=bridge.WORD_COUNT - 1 - index,
                     r1=bridge.SOURCE + 2 * (index + 1), r2=address)
    arguments.update(changes)
    return fixture['model'].write_override(**arguments)


def test_one_complete_ordered_copy_retains_only_actual_mcu_data(fixture):
    model = fixture['model']
    for index in range(bridge.WORD_COUNT):
        address = bridge.DESTINATION + 2 * index
        with pytest.raises(Trap, match='read outputs are UNKNOWN'):
            model.read_override(address, 2)
        assert store(fixture, index)
        assert model.registers[address] == fixture['values'][index]
        with pytest.raises(Trap, match='read outputs are UNKNOWN'):
            model.read_override(address, 2)
    state = model.snapshot()
    assert state['complete'] and state['writes'] == state['expected_writes'] == 31
    assert state['captured_sha256_le16'] == hashlib.sha256(struct.pack('<31H', *fixture['values'])).hexdigest()
    assert state['reads_acknowledgements_and_results'] == 'unsupported'
    with pytest.raises(Trap, match='repeated'):
        store(fixture)
    assert all(0x08000000 <= address < 0x08400000 or 0x40000000 <= address < 0x4000A000
               for address, _ in fixture['reads'])


@pytest.mark.parametrize('changes', [dict(width=1), dict(width=4), dict(width=True),
    dict(address=bridge.DESTINATION + 1), dict(value=True), dict(value=0x10000), dict(value=0),
    dict(pc=bridge.STORE_PC + 2), dict(pc=None), dict(r0=31), dict(r0=True), dict(r1=bridge.SOURCE),
    dict(r1=None), dict(r2=bridge.DESTINATION + 2), dict(sp=None), dict(sp=0x50000000),
    dict(sp=0x40001002), dict(sp=0x40009FEC)])
def test_mismatched_access_and_native_context_do_not_advance(fixture, changes):
    with pytest.raises(Trap):
        store(fixture, **changes)
    assert fixture['model'].index == 0 and fixture['model'].registers == {}


@pytest.mark.parametrize('target', ['helper', 'caller', 'source', 'saved_return', 'audio', 'audio_type'])
def test_admission_requires_unchanged_code_source_caller_and_previous_audio(fixture, target):
    if target == 'saved_return':
        fixture['sram'][0x1014] ^= 2
    elif target == 'audio':
        fixture['state']['complete'] = False
    elif target == 'audio_type':
        fixture['state']['complete'] = 1
    else:
        address = dict(helper=bridge.HELPER[0], caller=bridge.CALLER[0], source=bridge.SOURCE)[target]
        fixture['image'][address - 0x08000000] ^= 1
    with pytest.raises(Trap):
        store(fixture)
    assert fixture['model'].index == 0


@pytest.mark.parametrize('failure', ['order', 'source', 'instruction', 'stack', 'saved_return', 'source_pointer', 'count'])
def test_each_word_preserves_order_source_provenance_and_frame(fixture, failure):
    store(fixture)
    index, changes = 1, {}
    if failure == 'order':
        index = 2
    elif failure == 'source':
        fixture['image'][bridge.SOURCE - 0x08000000 + 2] ^= 1
    elif failure == 'instruction':
        fixture['image'][bridge.STORE_PC - 0x08000000] ^= 1
    elif failure == 'stack':
        changes['sp'] = 0x40002000
    elif failure == 'saved_return':
        fixture['sram'][0x1014] ^= 2
    elif failure == 'source_pointer':
        changes['r1'] = bridge.SOURCE + 2
    else:
        changes['r0'] = 30
    with pytest.raises(Trap):
        store(fixture, index, **changes)
    assert fixture['model'].index == 1 and len(fixture['model'].registers) == 1


def test_other_bridge_pages_shared_registers_and_outside_copy_bounds_stay_unowned(fixture):
    for address in (0x580003FC, 0x60100000, 0x68107E92, 0x68107FE0, 0x68216A7E, 0x68216B64):
        assert fixture['model'].read_override(address, 2) is None
        assert not fixture['model'].write_override(address, 2, 0, pc=0)


@pytest.mark.parametrize('kind', ['image', 'size', 'memory_callback', 'audio_callback'])
def test_constructor_requires_identified_external_input_and_callbacks(fixture, kind):
    arguments = dict(firmware_data=fixture['image'], memory_read=fixture['read'], audio_snapshot=completed_audio)
    if kind == 'image':
        arguments['firmware_data'] = 'firmware.bin'
    elif kind == 'size':
        arguments['firmware_data'] = fixture['image'][:-1]
    else:
        arguments['memory_read' if kind == 'memory_callback' else 'audio_snapshot'] = None
    with pytest.raises(ValueError):
        bridge.DSPBridgeWrites(**arguments)


def complete_initial(fixture):
    for index in range(bridge.WORD_COUNT):
        store(fixture, index)


def ram_store(fixture, stage=0, index=0, **changes):
    _, source, destination, pc = bridge.RAM_COPIES[stage]
    address = destination + 2 * index
    r0, r1, r2 = ((source + 2 * (index + 1), bridge.RAM_COPIES[1][1], index) if stage == 0
                  else (index, source + 2 * (index + 1), address))
    arguments = dict(address=address, width=2, value=fixture['ram_values'][stage][index],
                     pc=pc, sp=0x40000FF0, r0=r0, r1=r1, r2=r2)
    arguments.update(changes)
    return fixture['model'].write_override(**arguments)


def test_two_ram_copies_capture_actual_guest_data_preserving_first_copy_proof(fixture):
    model = fixture['model']
    complete_initial(fixture)
    first = model.snapshot()
    for stage in range(2):
        for index in range(45):
            assert ram_store(fixture, stage, index)
        copy = model.snapshot()['ram_copies'][stage]
        assert copy['complete'] and copy['writes'] == copy['expected_writes'] == 45
        assert copy['captured_sha256_le16'] == hashlib.sha256(struct.pack('<45H', *fixture['ram_values'][stage])).hexdigest()
    state = model.snapshot()
    for key in ('source', 'destination', 'writes', 'expected_writes', 'complete', 'captured_sha256_le16'):
        assert state[key] == first[key]
    assert state['ram_copies_complete'] and state['total_writes'] == 121
    for _, _, address, _ in bridge.RAM_COPIES:
        with pytest.raises(Trap, match='read outputs are UNKNOWN'):
            model.read_override(address, 2)
    with pytest.raises(Trap, match='repeated'):
        ram_store(fixture)


@pytest.mark.parametrize('failure', ['earlier_copy', 'stage_order', 'address', 'width', 'pc', 'value',
    'r0', 'r1', 'r2', 'stack', 'nested_return', 'parent_return', 'flag', 'mode_flag', 'code', 'caller'])
def test_ram_stage_admission_cannot_bypass_native_context_or_earlier_copy(fixture, failure):
    if failure != 'earlier_copy':
        complete_initial(fixture)
    changes, stage = {}, 0
    if failure == 'stage_order':
        stage = 1
    elif failure in ('address', 'width', 'pc', 'value', 'r0', 'r1', 'r2', 'stack'):
        key = 'sp' if failure == 'stack' else failure
        changes[key] = dict(address=0x68107E96, width=4, pc=0x081854FE, value=True,
                            r0=0xEDAE, r1=0, r2=1, sp=0x40001000)[key]
    elif failure in ('nested_return', 'parent_return'):
        fixture['sram'][0xFFC if failure == 'nested_return' else 0x1014] ^= 2
    elif failure in ('flag', 'mode_flag'):
        fixture['low'][0x45BA8 if failure == 'flag' else 0x45C00] ^= 1
    elif failure in ('code', 'caller'):
        fixture['image'][0x1854DC if failure == 'code' else 0x18515E] ^= 1
    with pytest.raises(Trap):
        ram_store(fixture, stage, **changes)
    assert fixture['model'].snapshot()['ram_copies'][0]['writes'] == 0


@pytest.mark.parametrize('failure', ['order', 'source', 'value', 'frame'])
def test_later_ram_words_still_match_captured_guest_source(fixture, failure):
    complete_initial(fixture)
    ram_store(fixture)
    changes, index = {}, 1
    if failure == 'order':
        index = 2
    elif failure == 'source':
        fixture['low'][0xEDB0] ^= 1
    elif failure == 'value':
        changes['value'] = 0xFFFF
    else:
        changes['sp'] = 0x40002000
    with pytest.raises(Trap):
        ram_store(fixture, 0, index, **changes)
    assert fixture['model'].snapshot()['ram_copies'][0]['writes'] == 1


def test_second_ram_source_cannot_change_while_first_copy_is_running(fixture):
    complete_initial(fixture)
    for index in range(45):
        ram_store(fixture, 0, index)
    fixture['low'][0xEFCA] ^= 1
    with pytest.raises(Trap, match='RAM source changed'):
        ram_store(fixture, 1)
    assert fixture['model'].snapshot()['ram_copies'][1]['writes'] == 0


def complete_ram(fixture):
    complete_initial(fixture)
    for stage in range(2):
        for index in range(45):
            ram_store(fixture, stage, index)


def rom_store(fixture, stage=0, index=0, **changes):
    _, source, destination, count, pc = bridge.ROM_COPIES[stage]
    address = destination + 2 * index
    arguments = dict(address=address, width=2, value=fixture['rom_values'][stage][index],
                     pc=pc, sp=0x40001000, r0=address, r1=count - 1 - index,
                     r2=source + 2 * (index + 1))
    arguments.update(changes)
    return fixture['model'].write_override(**arguments)


def test_later_rom_copies_keep_all_earlier_stage_proof_fields(fixture):
    model = fixture['model']
    complete_ram(fixture)
    prefix = model.snapshot()
    for stage, (_, _, _, count, _) in enumerate(bridge.ROM_COPIES):
        for index in range(count):
            assert rom_store(fixture, stage, index)
        copy = model.snapshot()['rom_copies'][stage]
        assert copy['complete'] and copy['writes'] == copy['expected_writes'] == count
        assert copy['captured_sha256_le16'] == hashlib.sha256(struct.pack(f'<{count}H', *fixture['rom_values'][stage])).hexdigest()
    state = model.snapshot()
    for key in ('source', 'destination', 'writes', 'expected_writes', 'complete', 'captured_sha256_le16',
                'ram_copies', 'ram_copies_complete'):
        assert state[key] == prefix[key]
    assert state['rom_copies_complete'] and state['total_writes'] == 280
    with pytest.raises(Trap, match='repeated'):
        rom_store(fixture)
    for _, _, address, _, _ in bridge.ROM_COPIES:
        with pytest.raises(Trap, match='read outputs are UNKNOWN'):
            model.read_override(address, 2)


@pytest.mark.parametrize('failure', ['prefix', 'stage_order', 'width', 'address', 'value', 'pc',
    'r0', 'r1', 'r2', 'sp', 'saved_return', 'helper', 'caller', 'source'])
def test_rom_copy_requires_exact_prefix_native_context_and_live_sources(fixture, failure):
    if failure != 'prefix':
        complete_ram(fixture)
    changes, stage = {}, 0
    if failure == 'stage_order':
        stage = 1
    elif failure in ('width', 'address', 'value', 'pc', 'r0', 'r1', 'r2', 'sp'):
        changes[failure] = dict(width=4, address=0x68216A82, value=True, pc=0,
                                r0=0x68216A82, r1=114, r2=0x0823724A, sp=0x40000FF0)[failure]
    elif failure == 'saved_return':
        fixture['sram'][0x1014] ^= 2
    elif failure in ('helper', 'caller', 'source'):
        fixture['image'][dict(helper=0x1850E4, caller=0xE95F8, source=0x23724A)[failure]] ^= 1
    with pytest.raises(Trap):
        rom_store(fixture, stage, **changes)
    assert fixture['model'].snapshot()['rom_copies'][0]['writes'] == 0


@pytest.mark.parametrize('failure', ['order', 'source', 'instruction', 'count', 'frame'])
def test_later_rom_words_cannot_change_order_code_source_count_or_frame(fixture, failure):
    complete_ram(fixture)
    rom_store(fixture)
    changes, index = {}, 1
    if failure == 'order':
        index = 2
    elif failure in ('source', 'instruction'):
        fixture['image'][0x23724C if failure == 'source' else 0x18517E] ^= 1
    else:
        changes['r1' if failure == 'count' else 'sp'] = 113 if failure == 'count' else 0x40002000
    with pytest.raises(Trap):
        rom_store(fixture, 0, index, **changes)
    assert fixture['model'].snapshot()['rom_copies'][0]['writes'] == 1


def prepare_late(fixture):
    complete_ram(fixture)
    for stage, (_, _, _, count, _) in enumerate(bridge.ROM_COPIES):
        for index in range(count):
            rom_store(fixture, stage, index)
    for offset, saved in ((0x1000, 0x081A9C43), (0x1004, 0x080F1219), (0x1014, 0x080E9605)):
        struct.pack_into('<I', fixture['sram'], offset, saved)


def late_store(fixture, stage=0, index=0, **changes):
    _, source, destination, count, pc = bridge.LATE_RAM_COPIES[stage]
    address, value = destination + 2 * index, fixture['late_values'][stage][index]
    registers = ((source + 2 * (index + 1), 0xECAE, address, count - 1 - index) if stage == 0
                 else (address, source + 2 * (index + 1), count - 1 - index, value))
    arguments = dict(address=address, width=2, value=value, pc=pc, sp=0x40000FFC,
                     **dict(zip(('r0', 'r1', 'r2', 'r3'), registers)))
    arguments.update(changes)
    return fixture['model'].write_override(**arguments)


def test_late_twelve_and_eight_ram_words_keep_all_previous_proof_fields(fixture):
    prepare_late(fixture)
    model, prefix = fixture['model'], fixture['model'].snapshot()
    for stage, (_, _, _, count, _) in enumerate(bridge.LATE_RAM_COPIES):
        for index in range(count):
            assert late_store(fixture, stage, index)
        state = model.snapshot()['late_ram_copies'][stage]
        assert state['complete'] and state['writes'] == state['expected_writes'] == count
        assert state['captured_sha256_le16'] == hashlib.sha256(struct.pack(f'<{count}H', *fixture['late_values'][stage])).hexdigest()
    state = model.snapshot()
    for key in ('source', 'destination', 'writes', 'expected_writes', 'complete', 'captured_sha256_le16',
                'ram_copies', 'ram_copies_complete', 'rom_copies', 'rom_copies_complete'):
        assert state[key] == prefix[key]
    assert state['late_ram_copies_complete'] and state['total_writes'] == 300
    with pytest.raises(Trap, match='repeated'):
        late_store(fixture)
    with pytest.raises(Trap, match='read outputs are UNKNOWN'):
        model.read_override(0x68217F2C, 2)
    assert model.read_override(0x68217F54, 2) is None


@pytest.mark.parametrize('failure', ['prefix', 'stage_order', 'address', 'width', 'value', 'pc',
    'r0', 'r1', 'r2', 'r3', 'sp', 'saved_helper', 'saved_wrapper', 'saved_outer', 'helper', 'caller'])
def test_late_ram_stages_require_exact_count_three_frames_and_provenance(fixture, failure):
    if failure != 'prefix':
        prepare_late(fixture)
    stage, changes = 0, {}
    if failure == 'stage_order':
        stage = 1
    elif failure in ('address', 'width', 'value', 'pc', 'r0', 'r1', 'r2', 'r3', 'sp'):
        changes[failure] = dict(address=0x68217F2E, width=4, value=True, pc=0, r0=0xEC96,
                                r1=0, r2=0x68217F2E, r3=None, sp=0x40001000)[failure]
    elif failure.startswith('saved_'):
        fixture['sram'][dict(saved_helper=0x1000, saved_wrapper=0x1004, saved_outer=0x1014)[failure]] ^= 2
    elif failure in ('helper', 'caller'):
        fixture['image'][0x1A9C2C if failure == 'helper' else 0xF1214] ^= 1
    with pytest.raises(Trap):
        late_store(fixture, stage, **changes)
    assert fixture['model'].snapshot()['late_ram_copies'][0]['writes'] == 0


def test_late_source_mutation_cannot_be_promoted_to_known_bridge_data(fixture):
    prepare_late(fixture)
    late_store(fixture)
    fixture['low'][0xEC98] ^= 1
    with pytest.raises(Trap, match='source changed'):
        late_store(fixture, 0, 1)
    assert fixture['model'].snapshot()['late_ram_copies'][0]['writes'] == 1


RUNTIME_SP = 0x2802C


def prepare_runtime(fixture, *, complete_prefix=True):
    if complete_prefix:
        prepare_late(fixture)
        for stage, (_, _, _, count, _) in enumerate(bridge.LATE_RAM_COPIES):
            for index in range(count):
                late_store(fixture, stage, index)
    words = tuple(0x314 + 23 * index for index in range(bridge.RUNTIME_WORD_COUNT))
    struct.pack_into('<12H', fixture['low'], bridge.RUNTIME_SOURCE, *words)
    for offset, saved in ((0, bridge.RUNTIME_SOURCE), (4, 0x080F125B), (0xC, 0x081B6FFB), (0x14, 0x0813CE6D)):
        struct.pack_into('<I', fixture['low'], RUNTIME_SP + offset, saved)
    fixture['runtime_values'] = words


def runtime_store(fixture, index=0, **changes):
    address = bridge.RUNTIME_DESTINATION + 2 * index
    arguments = dict(address=address, width=2, value=fixture['runtime_values'][index], pc=0x081A9C68,
        sp=RUNTIME_SP, r0=bridge.RUNTIME_SOURCE + 2 * (index + 1), r1=0,
        r2=address, r3=bridge.RUNTIME_WORD_COUNT - 1 - index)
    arguments.update(changes)
    return fixture['model'].write_override(**arguments)


def test_runtime_policy_is_default_off_and_never_resets_initial_late_counters(fixture):
    prepare_runtime(fixture)
    before = fixture['model'].snapshot()
    with pytest.raises(Trap, match='policy is disabled'):
        runtime_store(fixture)
    assert fixture['model'].snapshot() == before
    assert before['total_writes'] == 300 and before['late_ram_copies_complete']


def test_distinct_runtime_calls_capture_fresh_words_and_preserve_all_initial_proof_fields(fixture):
    prepare_runtime(fixture)
    model = fixture['model']
    prefix = model.snapshot()
    model.configure_runtime_parameters(enabled=True)
    hashes = []
    for copy in range(2):
        words = tuple(0xA010 + copy * 0x100 + index for index in range(12))
        struct.pack_into('<12H', fixture['low'], bridge.RUNTIME_SOURCE, *words)
        fixture['runtime_values'] = words
        for index in range(12):
            assert runtime_store(fixture, index)
        digest = hashlib.sha256(struct.pack('<12H', *words)).hexdigest()
        hashes.append(digest)
        state = model.snapshot()
        assert state['runtime_parameters']['completed_copies'] == copy + 1
        assert state['runtime_parameters']['captured_sha256_le16'] == digest
        assert state['runtime_parameter_writes'] == 12 * (copy + 1)
        assert state['all_captured_writes'] == 300 + 12 * (copy + 1)
        assert state['total_writes'] == 300
        for key, value in prefix.items():
            if key not in ('runtime_parameter_writes', 'all_captured_writes', 'runtime_parameters'):
                assert state[key] == value
        assert [model.registers[bridge.RUNTIME_DESTINATION + 2 * index] for index in range(12)] == list(words)
    assert [record['captured_sha256_le16'] for record in state['runtime_parameters']['recent_copies']] == hashes
    with pytest.raises(Trap, match='read outputs are UNKNOWN'):
        model.read_override(bridge.RUNTIME_DESTINATION, 2)


def test_held_metadata_upgrade_reads_or_changes_no_guest_state_and_preserves_300_real_prefix_stores(fixture):
    prepare_runtime(fixture)
    model = fixture['model']
    before = model.snapshot()
    guest = bytes(fixture['low']), bytes(fixture['sram']), dict(model.registers), len(fixture['reads'])
    for name in list(vars(model)):
        if name.startswith('_runtime_'):
            delattr(model, name)
    model.configure_runtime_parameters(enabled=True)
    assert (bytes(fixture['low']), bytes(fixture['sram']), dict(model.registers), len(fixture['reads'])) == guest
    assert model.snapshot()['total_writes'] == before['total_writes'] == 300
    assert model.snapshot()['late_ram_copies'] == before['late_ram_copies']
    assert model.snapshot()['runtime_parameter_writes'] == 0
    assert runtime_store(fixture)


@pytest.mark.parametrize('enabled', [None, 0, 1, 'true'])
def test_runtime_policy_requires_a_boolean(enabled, fixture):
    with pytest.raises(ValueError, match='boolean'):
        fixture['model'].configure_runtime_parameters(enabled=enabled)
    assert not fixture['model'].snapshot()['runtime_parameters']['enabled']


def test_runtime_policy_cannot_change_during_a_partial_call(fixture):
    prepare_runtime(fixture)
    fixture['model'].configure_runtime_parameters(enabled=True)
    assert runtime_store(fixture)
    with pytest.raises(Trap, match='incomplete native copy'):
        fixture['model'].configure_runtime_parameters()
    assert fixture['model'].snapshot()['runtime_parameters']['enabled']


@pytest.mark.parametrize('failure', ['prefix', 'order', 'width', 'value', 'pc', 'source', 'null', 'bool_null',
    'destination', 'count', 'sp', 'saved_source', 'saved_helper', 'saved_caller', 'saved_outer',
    'helper', 'caller', 'outer_code', 'grandcaller'])
def test_runtime_copy_needs_its_distinct_native_caller_frame_source_and_exact_order(fixture, failure):
    prepare_runtime(fixture, complete_prefix=failure != 'prefix')
    model = fixture['model']
    model.configure_runtime_parameters(enabled=True)
    changes, index = {}, 0
    if failure == 'order':
        index = 1
    elif failure in ('width', 'value', 'pc', 'source', 'null', 'bool_null', 'destination', 'count', 'sp'):
        name, value = dict(width=('width', 4), value=('value', True), pc=('pc', 0), source=('r0', 0xEC98),
            null=('r1', 0x45C2C), bool_null=('r1', False), destination=('r2', bridge.RUNTIME_DESTINATION + 2),
            count=('r3', 12), sp=('sp', 0x80010000))[failure]
        changes[name] = value
    elif failure.startswith('saved_'):
        fixture['low'][RUNTIME_SP + dict(saved_source=0, saved_helper=4, saved_caller=0xC, saved_outer=0x14)[failure]] ^= 1
    elif failure in ('helper', 'caller', 'outer_code', 'grandcaller'):
        fixture['image'][dict(helper=0x1A9C58, caller=0xF1256, outer_code=0x1B6FF6, grandcaller=0x13CE68)[failure]] ^= 1
    with pytest.raises(Trap):
        runtime_store(fixture, index, **changes)
    assert model.snapshot()['runtime_parameter_writes'] == 0


@pytest.mark.parametrize('failure', ['source', 'frame', 'saved_caller', 'code', 'repeat_word'])
def test_runtime_partial_copy_cannot_consume_changed_source_or_caller(fixture, failure):
    prepare_runtime(fixture)
    model = fixture['model']
    model.configure_runtime_parameters(enabled=True)
    runtime_store(fixture)
    changes, index = {}, 1
    if failure == 'source':
        fixture['low'][bridge.RUNTIME_SOURCE + 2] ^= 1
    elif failure == 'frame':
        changes['sp'] = RUNTIME_SP + 4
    elif failure == 'saved_caller':
        fixture['low'][RUNTIME_SP + 0xC] ^= 1
    elif failure == 'code':
        fixture['image'][0x1A9C68] ^= 1
    else:
        index = 0
    with pytest.raises(Trap):
        runtime_store(fixture, index, **changes)
    assert model.snapshot()['runtime_parameter_writes'] == 1


def test_real_external_loop_emits_exactly_thirty_one_source_words_without_device_reads():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP, UC_ARM_REG_PC
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0x08000000, 0x400000), (0x40000000, 0xA000), (0x68107000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image.data)
    cpu.reg_write(UC_ARM_REG_SP, 0x40005000)
    cpu.mem_write(0x40005014, struct.pack('<I', bridge.SAVED_RETURN))
    model = bridge.DSPBridgeWrites(image.data, memory_read=cpu.mem_read, audio_snapshot=completed_audio)
    writes, reads = [], []
    def written(cpu, access, address, width, value, user):
        if 0x68107000 <= address < 0x68108000:
            assert model.write_override(address, width, value, pc=cpu.reg_read(UC_ARM_REG_PC),
                sp=cpu.reg_read(UC_ARM_REG_SP), r0=cpu.reg_read(UC_ARM_REG_R0),
                r1=cpu.reg_read(UC_ARM_REG_R1), r2=cpu.reg_read(UC_ARM_REG_R2))
            writes.append((address, width, value))
    def read(cpu, access, address, width, value, user):
        if 0x68107000 <= address < 0x68108000:
            reads.append((address, width))
    cpu.hook_add(UC_HOOK_MEM_WRITE, written)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.emu_start(0x0818510D, 0x08185120, count=1000)
    assert model.snapshot()['complete'] and not reads
    assert len(writes) == 31 and writes[0] == (bridge.DESTINATION, 2, 0x011F)
    assert [value for _, _, value in writes] == list(struct.unpack_from('<31H', image.data, 0x237398))


def test_real_external_nested_helper_copies_two_guest_ram_blocks_without_device_reads():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('OT208_UNLOCKED_FIRMWARE external scatter directory is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
    image, _ = load_unlocked(path)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000),
                              (0x58000000, 0x1000), (0x68107000, 0x1000), (0x68216000, 0x1000), (0x68217000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image.data)
    cpu.reg_write(UC_ARM_REG_SP, 0x40005000)
    cpu.mem_write(0x40005014, struct.pack('<I', bridge.SAVED_RETURN))
    model = bridge.DSPBridgeWrites(image.data, memory_read=cpu.mem_read, audio_snapshot=completed_audio)
    writes, reads, shared_writes = [], [], []
    def written(cpu, access, address, width, value, user):
        if 0x68107000 <= address < 0x68108000 or 0x68216000 <= address < 0x68218000:
            assert model.write_override(address, width, value, pc=cpu.reg_read(UC_ARM_REG_PC),
                sp=cpu.reg_read(UC_ARM_REG_SP), r0=cpu.reg_read(UC_ARM_REG_R0),
                r1=cpu.reg_read(UC_ARM_REG_R1), r2=cpu.reg_read(UC_ARM_REG_R2), r3=cpu.reg_read(UC_ARM_REG_R3))
            writes.append((address, width, value))
        if 0x58000000 <= address < 0x58001000:
            shared_writes.append((address, width, value))
    def read(cpu, access, address, width, value, user):
        if 0x58000000 <= address < 0x70000000:
            reads.append((address, width))
    cpu.hook_add(UC_HOOK_MEM_WRITE, written)
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.emu_start(0x0818510D, 0x08185120, count=1000)
    first = model.snapshot()
    words = [tuple(0x0080 + stage * 0x200 + 13 * index for index in range(45)) for stage in range(2)]
    for (_, source, _, _), values in zip(bridge.RAM_COPIES, words):
        cpu.mem_write(source, struct.pack('<45H', *values))
    cpu.reg_write(UC_ARM_REG_R0, 0xEDAE)
    cpu.reg_write(UC_ARM_REG_R1, 0xEFCA)
    cpu.reg_write(UC_ARM_REG_LR, bridge.NESTED_RETURN)
    cpu.emu_start(0x081854DD, 0x0818551C, count=1000)
    state = model.snapshot()
    assert state['ram_copies_complete'] and state['total_writes'] == 121 and not reads
    for key in ('source', 'destination', 'writes', 'expected_writes', 'complete', 'captured_sha256_le16'):
        assert state[key] == first[key]
    assert shared_writes == [(0x58000220, 2, 45), (0x58000224, 2, 45)]
    assert [value for _, _, value in writes[31:]] == list(words[0] + words[1])

    # Execute the later parent fragment separately. Its intervening shared
    # control/analog operations are outside this bridge component's contract.
    ram_proof = model.snapshot()['ram_copies']
    cpu.reg_write(UC_ARM_REG_SP, 0x40005000)
    cpu.emu_start(0x08185163, 0x081851A2, count=2000)
    state = model.snapshot()
    assert state['rom_copies_complete'] and state['total_writes'] == 280 and not reads
    assert state['ram_copies'] == ram_proof
    assert state['captured_sha256_le16'] == first['captured_sha256_le16']
    assert shared_writes[2:] == [(0x5800022E, 2, 47), (0x580003AA, 2, 1), (0x58000238, 2, 45)]
    expected_rom = (list(struct.unpack_from('<114H', image.data, 0x23724A))
                    + list(struct.unpack_from('<45H', image.data, 0x23732E)))
    assert [value for _, _, value in writes[121:]] == expected_rom

    # Later L1SP initialization has its own native wrapper and frame. The
    # fixture supplies the already-validated outer call frame, not DSP input.
    prior_rom_proof = model.snapshot()['rom_copies']
    late_words = []
    for stage, (_, source, _, count, _) in enumerate(bridge.LATE_RAM_COPIES):
        values = tuple(stage * 0x100 + 17 * index for index in range(count))
        cpu.mem_write(source, struct.pack(f'<{count}H', *values))
        late_words.extend(values)
    cpu.mem_write(0x40005014, struct.pack('<I', 0x080E9605))
    cpu.reg_write(UC_ARM_REG_SP, 0x40005008)
    cpu.reg_write(UC_ARM_REG_LR, 0x080F1219)
    cpu.emu_start(0x081A9C2D, 0x081A9C42, count=1000)
    state = model.snapshot()
    assert state['late_ram_copies_complete'] and state['total_writes'] == 300 and not reads
    assert state['rom_copies'] == prior_rom_proof
    assert shared_writes[-2:] == [(0x58000340, 2, 0), (0x5800023C, 2, 0)]
    assert [value for _, _, value in writes[280:]] == late_words
