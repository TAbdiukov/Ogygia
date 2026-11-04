"""Actual WT5 mask3 cleanup; source mutations are detached fixtures."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from ot208.machine import OT208Machine
from ot208.profile import OT208Profile
from ot208.opaque_audio_off_cycle import OpaqueDSPAudioOffCycle, _digest
from ot208.opaque_audio_off_control import ADDRESS, READ_PC, PATH
from phoneemu.errors import Trap
from phoneemu.savestates import load_state, save_state
from tests import test_ot208_audio_off_cycle as legacy
from tests.ot208_state_comparison import compare


@pytest.fixture(scope='module')
def evidence():
    fw, value = os.environ.get('OT208_UNLOCKED_FIRMWARE'), os.environ.get('OT208_AUDIO_OFF_OWNED_FOLLOWUP_STATE')
    if not fw or not value:
        pytest.skip('external image and genuine fifth-stop pre-clear archive required')
    p = Path(value)
    assert sha256(p.read_bytes()).hexdigest() == '8290780431ae91f4e3b0d2347d176129efcc34abaf2fb0349e05279c94c0a174'
    return fw, OT208Profile(**json.loads((p.parent/'diagnostic.json').read_text())['settings']), p


@pytest.fixture(scope='module')
def actual(evidence):
    m = load_state(OT208Machine(evidence[0], evidence[1]), evidence[2])
    assert (m.instruction_clock(), m.device_clock(), m.cpu.reg(15)) == (212437146, 397389179, READ_PC)
    assert m.virtual_wt_stop_cycle.cycle_serial == 5 and not m.keypad.pressed
    return m


@pytest.fixture
def fixture(actual):
    f = legacy.f.__wrapped__(actual)
    f.prior.append(deepcopy(actual.audio_runtime_epochs.epochs[-2].off.snapshot()))
    f.kwargs.update(cycle_serial=5, prior_clear_snapshots=tuple(lambda n=n: f.prior[n] for n in range(4)),
        record_partial=lambda value, pc: f.authority.record_audio_ctrl2_cycle_clear(
            value, pc=pc, cycle_serial=5, request_sha256=_digest(f.stop['request'])))
    f.owner = OpaqueDSPAudioOffCycle(f.image, **f.kwargs)
    return f


def execute(f, global_first=False):
    # Reuse the original native proof driver with its final counter assertion
    # expressed for this new actual fifth request below.
    cpu = legacy.Uc(legacy.UC_ARCH_ARM, legacy.UC_MODE_ARM)
    for base, data in ((0, f.low), (0x40000000, f.sram), (0x08000000, f.image), (0x58000000, bytes(0x1000))):
        cpu.mem_map(base, len(data)); cpu.mem_write(base, bytes(data))
    cpu.reg_write(legacy.arm.UC_ARM_REG_CPSR, f.cpsr)
    for reg, value in zip(legacy.REGS, f.regs): cpu.reg_write(reg, value)
    owner = OpaqueDSPAudioOffCycle(f.image, **(f.kwargs | dict(enabled=True, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(legacy.REGS[n]))))
    before = deepcopy((f.stop, f.prior, f.authority.snapshot()))
    writes = []
    def read(uc, access, a, n, value, user):
        assert owner.read_override(a, n, pc=uc.reg_read(legacy.REGS[15]), sp=uc.reg_read(legacy.REGS[13]),
            r2=uc.reg_read(legacy.REGS[2])) == 0
        uc.mem_write(a, bytes(n))
    def write(uc, access, a, n, value, user):
        pc = uc.reg_read(legacy.REGS[15]); writes.append((a, n, value, pc))
        board = lambda: owner.write_override(a, n, value, pc=pc, sp=uc.reg_read(legacy.REGS[13]))
        global_ = lambda: owner.observe_guest_write(a, n, value, pc=pc)
        if global_first: global_(); assert board()
        else: assert board(); global_()
    def code(uc, pc, n, user):
        if owner.sequence_pending:
            owner.observe_instruction(pc, r0=uc.reg_read(legacy.REGS[0]), r1=uc.reg_read(legacy.REGS[1]),
                r2=uc.reg_read(legacy.REGS[2]), cpsr=uc.reg_read(legacy.arm.UC_ARM_REG_CPSR), sp=uc.reg_read(legacy.REGS[13]))
        if pc == PATH[-1]: uc.emu_stop()
    cpu.hook_add(legacy.UC_HOOK_MEM_READ, read, begin=ADDRESS, end=ADDRESS+1)
    cpu.hook_add(legacy.UC_HOOK_MEM_WRITE, write); cpu.hook_add(UC_HOOK_CODE, code)
    cpu.emu_start(READ_PC | 1, 0, count=20)
    assert owner._completed and owner._board_store and owner._global_store
    assert writes == [(ADDRESS, 2, 0, legacy.original.STORE_PC)]
    assert f.authority.counts['audio_ctrl2_cycle_clears'] == 2 and f.authority.word_known_mask(ADDRESS) == 3
    assert (f.stop, f.prior) == before[:2]
    assert f.authority.snapshot()['full_known_words_sha256'] == before[2]['full_known_words_sha256']
    assert bytes(cpu.mem_read(0, len(f.low))) == bytes(f.low) and bytes(cpu.mem_read(0x40000000, len(f.sram))) == bytes(f.sram)
    with pytest.raises(Trap, match='unknown bits'): f.authority.read_override(ADDRESS, 2)
    owner._read = lambda *args: pytest.fail('retained A5 clear reread expired ordinary memory')
    owner.validate_state()
    return owner


@pytest.mark.parametrize('global_first', [False, True])
def test_exact_native_nine_instructions_publish_only_partial0_in_either_observer_order(fixture, global_first):
    execute(fixture, global_first)


@pytest.mark.parametrize('kind', ['address', 'address-type', 'source', 'request-width', 'request-time', 'parents',
    'prior', 'event', 'enqueue', 'dequeue', 'mask', 'counter', 'missing', 'width', 'pc', 'frame'])
def test_malformed_current_request_or_source_cannot_admit_unknown_read(fixture, kind):
    f = fixture; f.owner.enabled = True
    q = f.stop['request']; changes = {}
    if kind == 'address': q['address'] = 0x12749
    elif kind == 'address-type': q['address'] = True
    elif kind == 'source': q['source'] = 'reconstructed'
    elif kind == 'request-width': q['width'] = 2
    elif kind == 'request-time': q['store_device_tick'] = q['commit_device_tick'] + 1
    elif kind == 'parents': q['parents']['analog'] = True
    elif kind == 'prior': f.prior[-1]['known_mask'] = 0xFFFF
    elif kind == 'event': f.stop['virtual_inputs'][-1]['control'] = 2
    elif kind == 'enqueue': f.stop['native_shutdown_enqueue']['request_sha256'] = '0' * 64
    elif kind == 'dequeue': f.stop['native_shutdown_dequeue']['cursor'] = 9
    elif kind == 'mask': f.authority._known_masks[ADDRESS] = 0xFFFF
    elif kind == 'counter': f.authority.counts['audio_ctrl2_cycle_clears'] = 2
    elif kind == 'missing': f.stop['request'] = None
    elif kind == 'width': changes['width'] = 4
    elif kind == 'pc': changes['pc'] = READ_PC+2
    else: changes['sp'] = f.regs[13]+4
    before = f.authority.snapshot()
    with pytest.raises(Trap): legacy.issue(f, **changes)
    assert not f.owner._issued and f.authority.snapshot() == before


def test_no_registry_or_reused_packet_is_read_to_reacquire_the_old_player(fixture):
    f = fixture; f.owner.enabled = True; read = f.owner._read
    def bounded(a, n):
        assert not any(a < b+w and b < a+n for b, w in ((0x6B624, 4), (0x127D8, 0x34), (0x12820, 36), (0x28078, 16)))
        return read(a, n)
    f.owner._read = bounded
    assert legacy.issue(f) == 0


@pytest.mark.parametrize('field,value', [('_issued', False), ('_completed', False), ('_board_store', False),
    ('_global_store', False), ('_step', 1), ('_last_pc', PATH[-1]+2), ('_entry', None), ('_sp', 0),
    ('_frame', bytes(40)), ('_known_hash', 'x'*64), ('_parents_hash', None), ('_request_hash', '0'*64)])
def test_completed_owned_receipt_cannot_lose_a_stage_or_change_its_request_frame_or_gate(fixture, field, value):
    owner = execute(fixture)
    setattr(owner, field, value)
    with pytest.raises(Trap): owner.validate_state()


def test_completed_owned_receipt_refuses_bool_register_alias_and_allows_later_native_state2(fixture):
    owner = execute(fixture)
    fixture.stop['native_state2_observed'] = True
    fixture.stop['invalidating_stop_write'] = dict(address=0x127D9, width=1, value=0, pc=0x080E8F50)
    owner.validate_state()  # Immutable request remains valid after normal later reuse.
    regs = list(owner._entry); regs[5] = True; owner._entry = tuple(regs)
    with pytest.raises(Trap): owner.validate_state()


@pytest.fixture(scope='module')
def completed(evidence, tmp_path_factory):
    m = load_state(OT208Machine(evidence[0], evidence[1]), evidence[2])
    before = deepcopy((m.virtual_wt_stop_cycle.snapshot(), m.virtual_sim_card.snapshot(), m.sim_dma.snapshot(), m.keypad.snapshot()))
    low, sram = m.diagnostic_memory_read(0, 0x100000), m.diagnostic_memory_read(0x40000000, 0xA000)
    def gate(cpu, pc, n, user):
        if m.pending is None: m.pending = ('stop', 'fifth_clear_clobber'); cpu.emu_stop()
    h = m.uc.hook_add(UC_HOOK_CODE, gate, begin=PATH[-1], end=PATH[-1])
    try: assert m.run(1, quantum=32) == 'fifth_clear_clobber'
    finally: m.uc.hook_del(h)
    assert (m.virtual_wt_stop_cycle.snapshot(), m.virtual_sim_card.snapshot(), m.sim_dma.snapshot(), m.keypad.snapshot()) == before
    assert m.diagnostic_memory_read(0, len(low)) == low and m.diagnostic_memory_read(0x40000000, len(sram)) == sram
    p = tmp_path_factory.mktemp('actual-fifth-clear')/'closed.ppst'; save_state(m, p)
    return m, p


def test_installed_native_clear_publishes_known_mask3_and_preserves_all_prior_budgets(completed):
    m, p = completed
    assert m.cpu.reg(15) == PATH[-1] and m.opaque_audio_off_cycle._completed
    assert m.board.sherif.word_known_mask(ADDRESS) == 3 and m.board.sherif._words[ADDRESS] == 0
    assert m.board.sherif.counts['audio_ctrl2_cycle_clears'] == 2
    assert not m.virtual_wt_stop_cycle._native_state2 and not m.keypad.pressed


def test_installed_complete_archive_rebinds_owner_and_keeps_exact_full_graph(evidence, completed):
    m, p = completed
    r = load_state(OT208Machine(evidence[0], evidence[1]), p)
    eq = compare(m, r)
    assert eq['equal'], eq['differences']
    assert r.opaque_audio_off_cycle._stop.__self__ is r.virtual_wt_stop_cycle
