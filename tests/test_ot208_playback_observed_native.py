"""The real source-cold request token guards the unchanged initial native poll."""
import copy
import hashlib
import json
import os
from pathlib import Path

import pytest

from ot208.virtual_initial_playback_ack import ADDRESS, READ_PC, VirtualInitialPlaybackAck
from phoneemu.errors import Trap


@pytest.fixture
def actual_observed_poll():
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    capture = os.environ.get('OT208_PLAYBACK_OBSERVED_CHECKPOINT')
    if not path or not capture:
        pytest.skip('external unlocked image and source-cold observed playback checkpoint are not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, arm_const as arm
    image, root = load_unlocked(path)[0].data, Path(capture)
    assert not (root / 'INVALID-CAPTURE.json').exists()
    diagnostic_data = (root / 'diagnostic.json').read_bytes()
    assert hashlib.sha256(diagnostic_data).hexdigest() == 'b239e00d28429feb3a4570ea9d3bafeb8fbbc31de07ebf1787c472baab2f6184'
    diagnostic = json.loads(diagnostic_data)
    captured = json.loads((root / 'playback-ack-host-state.json').read_text())
    assert set(captured) == {'enabled', '_request', '_issued', '_invalidated_write', '_last_total_writes'}
    assert captured['enabled'] is False and captured['_issued'] is None and captured['_invalidated_write'] is None
    assert captured['_request'] == diagnostic['virtual_initial_playback_ack']['request']
    assert captured['_request']['source'] == 'observed-native-store'
    assert captured['_request']['write_ordinal'] == captured['_request']['total_writes'] == 29962
    assert captured['_request']['captured_device_tick'] == 199315406
    assert captured['_request']['captured_kernel_clock'] == 853
    words = json.loads((root / 'sherif-authored-words.json').read_text())
    assert words[hex(ADDRESS)] == 1
    assert not any(int(address, 0) == ADDRESS for address in diagnostic['known_mcu_sherif']['partial_words'])
    assert not any(row.get('address') == ADDRESS for row in diagnostic['known_mcu_sherif']['recent'])
    assert len(diagnostic['known_mcu_sherif']['recent']) == 64
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000),
                          (0x40000000, 0xA000), (0x58000000, 0x1000)):
        cpu.mem_map(address, size)
    low, sram = (root / 'low-ram.bin').read_bytes(), (root / 'sram.bin').read_bytes()
    for address, data in ((0, low), (0x08000000, image), (0x40000000, sram), (ADDRESS, b'\x01\0')):
        cpu.mem_write(address, data)
    ids = [getattr(arm, f'UC_ARM_REG_R{n}') for n in range(13)] + [
        arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    cpu.reg_write(arm.UC_ARM_REG_CPSR, diagnostic['registers']['cpsr'])
    for register, value in zip(ids, diagnostic['registers']['registers']): cpu.reg_write(register, value)
    owner = VirtualInitialPlaybackAck(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), authored_word=lambda: (words[hex(ADDRESS)], 0xFFFF),
        sherif_snapshot=lambda: diagnostic['known_mcu_sherif'],
        afe_start_snapshot=lambda: diagnostic['afe_pending_audio_start'],
        vbi_snapshot=lambda: diagnostic['vbi_pending_audio_notification'],
        device_clock=lambda: diagnostic['device_clock_ticks'])
    for field, value in captured.items(): setattr(owner, field, copy.deepcopy(value))
    return dict(owner=owner, captured=captured, cpu=cpu, ids=ids, words=words,
        diagnostic=diagnostic, low=low, sram=sram, image=image)


@pytest.mark.parametrize('enabled', [False, True])
def test_real_observed_request_native_poll_retains_one_or_accepts_only_the_single_test_two(actual_observed_poll, enabled):
    from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ
    c = actual_observed_poll
    owner, cpu, ids = c['owner'], c['cpu'], c['ids']
    before_metadata = copy.deepcopy(c['diagnostic'])
    before_words = copy.deepcopy(c['words'])
    before_request = copy.deepcopy(owner._request)
    owner.enabled = enabled
    stop_pc, reads = (0x08188142 if enabled else 0x08188134), []
    def code(cpu, pc, width, user):
        if pc == stop_pc:
            # Restore the temporary mapped bus cell after its native read.
            # Authoritative KnownMCUSherif storage always remains the real1.
            cpu.mem_write(ADDRESS, b'\x01\0')
            cpu.emu_stop()
    def read_bus(cpu, access, address, width, value, user):
        reply = owner.read_override(address, width, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
        reads.append((address, width, reply))
        cpu.mem_write(address, (c['words'][hex(address)] if reply is None else reply).to_bytes(width, 'little'))
    cpu.hook_add(UC_HOOK_CODE, code)
    cpu.hook_add(UC_HOOK_MEM_READ, read_bus, begin=ADDRESS, end=ADDRESS + 1)
    cpu.emu_start(READ_PC | 1, 0, count=30)
    assert cpu.reg_read(ids[15]) == stop_pc
    assert reads == [(ADDRESS, 2, 2 if enabled else None)]
    assert owner._request == before_request == c['captured']['_request']
    assert owner._invalidated_write is None and owner.snapshot()['issued_test_inputs'] == int(enabled)
    assert owner._last_total_writes == (30051 if enabled else c['captured']['_last_total_writes'])
    if enabled:
        assert owner.snapshot()['latest_input'] == dict(address=ADDRESS, width=2, value=2,
            pc=READ_PC, iteration=1, device_tick=199635346, kernel_clock=855)
        with pytest.raises(Trap): owner.read_override(ADDRESS, 2, pc=READ_PC, sp=0x27FA4)
    assert c['words'] == before_words and c['words'][hex(ADDRESS)] == 1
    assert bytes(cpu.mem_read(ADDRESS, 2)) == b'\x01\0'
    assert c['diagnostic'] == before_metadata
    assert bytes(cpu.mem_read(0, len(c['low']))) == c['low']
    assert bytes(cpu.mem_read(0x40000000, len(c['sram']))) == c['sram']
    assert bytes(cpu.mem_read(0x08000000, len(c['image']))) == c['image']


@pytest.mark.parametrize('failure', ['width', 'poll_pc', 'captured_clock', 'captured_total', 'later_write'])
def test_real_observed_token_cannot_publish_for_unproved_operands_or_changed_provenance(actual_observed_poll, failure):
    c = actual_observed_poll
    owner = c['owner']
    owner.enabled = True
    args = dict(address=ADDRESS, width=2, pc=READ_PC, sp=0x27FA4)
    if failure == 'width': args['width'] = 4
    elif failure == 'poll_pc': args['pc'] += 2
    elif failure == 'captured_clock': owner._request['captured_kernel_clock'] += 1
    elif failure == 'captured_total': owner._request['total_writes'] += 100
    else: owner.observe_native_request(ADDRESS, 2, 1, pc=0x08188108, sp=0x27FA4)
    with pytest.raises(Trap): owner.read_override(**args)
    assert owner.snapshot()['issued_test_inputs'] == 0 and c['words'][hex(ADDRESS)] == 1
