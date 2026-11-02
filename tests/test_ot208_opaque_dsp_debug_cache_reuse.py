"""Optional repeated debug tails preserve opaque RAM and first-use evidence."""
import os
import struct

import pytest

from ot208 import opaque_dsp_debug_cache as control
from phoneemu.errors import Trap
from test_ot208_opaque_dsp_debug_cache import fixture, complete, complete_both, issue, command_issue, command_entry


def repeated_fixture(fixture, *, both=True):
    guard = complete_both(fixture) if both else complete(fixture)
    # The real native APB tail updates this known cache after the first gate.
    struct.pack_into('<H', fixture['low'], control.NEXT_CACHE, fixture['state']['apb'])
    guard.configure_repeated_reads(enabled=True)
    fixture['regs'].update({0: 0, 1: 0, 7: 0x500000A0, 15: control.READ_PC})
    return guard


def repeat_step(fixture, site, pc, *, cached_read=True, **changes):
    guard, regs = fixture['guard'], fixture['regs']
    known = fixture['state']['apb'] if site == control.A4_READ else fixture['state']['slave']
    next_value = int.from_bytes(fixture['low'][site.next_cache:site.next_cache + 2], 'little')
    regs[15] = pc
    regs[0] = (0x80300000 if site == control.A4_READ and pc in (0x080ED414, 0x080ED416)
               else next_value if pc >= site.final_compare_pc else 0)
    regs[5] = known if pc > site.known_read_pc else 0
    if site == control.A4_READ and pc >= 0x080ED432:
        regs[7] = 0x58000020
    if site == control.A4_READ and pc == 0x080ED434:
        regs[1] = 0
    flags = (0x60000000 if next_value == known else
             0x20000000 if next_value > known else 0x80000000)
    arguments = dict(r0=regs[0], r1=regs[1], r2=regs[2], sp=regs[13],
                     cpsr=(flags if pc >= site.following_pcs[-1] else 0x60000000) | 0x33)
    arguments.update(changes)
    guard.observe_instruction(pc, **arguments)
    if pc == site.following_pcs[0] and cached_read:
        guard.check_guest_read(site.cache, 2)


def finish_repeat(fixture, site, *, extended=False):
    for pc in (control.A4_R1_FOLLOWING_PCS if extended else site.following_pcs):
        repeat_step(fixture, site, pc)


def test_default_repeat_option_and_explicit_disable_preserve_first_proof(fixture):
    guard = complete(fixture)
    assert not guard.snapshot()['repeated_reads_enabled']
    before = guard.snapshot()
    guard.configure_repeated_reads()
    assert guard.snapshot() == before
    with pytest.raises(Trap, match='only the first exact'):
        issue(fixture)
    assert guard.unknown_byte_mask == 3


@pytest.mark.parametrize('fresh_apb', [0, 0x40])
def test_repeated_a4_uses_prior_known_cache_and_keeps_first_source_and_taint(fixture, fresh_apb):
    guard = repeated_fixture(fixture, both=False)
    fixture['state']['apb'] = fresh_apb
    assert issue(fixture) == 0
    finish_repeat(fixture, control.A4_READ)
    state = guard.snapshot()
    site = state['sites'][0]
    assert state['known_apb_value'] == 0x40  # The original proof is retained.
    assert site['last_known_value'] == fresh_apb and site['last_next_cache_value'] == 0x40
    assert (site['issued_count'], site['merged_count'], site['discarded_count']) == (2, 2, 2)
    assert site['repeated_count'] == site['cached_read_count'] == 1
    assert state['unknown_byte_mask'] == 3 and state['known_overwrite_bytes'] == 0
    assert fixture['low'][control.CACHE:control.CACHE_END] == b'\0\0'
    for check in (guard.check_guest_read, guard.check_functional_read, guard.check_code_fetch):
        with pytest.raises(Trap):
            check(control.CACHE, 2)
    guard.configure_repeated_reads(enabled=False)
    with pytest.raises(Trap, match='only the first exact'):
        issue(fixture)


def test_repeated_pass_requires_a4_then_command_and_never_learns_either_cache(fixture):
    guard = repeated_fixture(fixture)
    for count in (2, 3):
        fixture['regs'].update({0: 0, 7: 0x500000A0})
        assert issue(fixture) == 0
        finish_repeat(fixture, control.A4_READ)
        assert guard.unknown_byte_mask == 0x303
        command_entry(fixture)
        assert command_issue(fixture) == 0
        finish_repeat(fixture, control.COMMAND_READ)
        for site in guard.snapshot()['sites']:
            assert site['issued_count'] == site['merged_count'] == site['discarded_count'] == count
            assert site['repeated_count'] == site['cached_read_count'] == count - 1
        assert guard.unknown_byte_mask == 0x303 and guard.known_overwrite_bytes == 0


@pytest.mark.parametrize('failure', ['r1', 'cache_bytes', 'next_cache', 'partial_mask', 'learned_mask', 'other_pass'])
def test_repeated_issue_retains_context_cache_and_pass_guards(fixture, failure):
    guard = repeated_fixture(fixture, both=failure == 'other_pass')
    if failure == 'r1':
        fixture['regs'][1] = 1
    elif failure == 'cache_bytes':
        fixture['low'][control.CACHE] = 1
    elif failure == 'next_cache':
        fixture['low'][control.NEXT_CACHE] = 7
    elif failure in ('partial_mask', 'learned_mask'):
        guard.observe_persistent_write(control.CACHE, 1 if failure == 'partial_mask' else 2,
                                       0, pc=0x08100000)
    else:
        # Start a new A4 pass but do not complete its command site.
        issue(fixture)
        finish_repeat(fixture, control.A4_READ)
    before = guard.snapshot()
    with pytest.raises(Trap):
        issue(fixture)
    assert guard.snapshot() == before


def test_repeated_command_requires_a_new_a4_discard(fixture):
    guard = repeated_fixture(fixture)
    command_entry(fixture)
    with pytest.raises(Trap, match='new A4 discard'):
        command_issue(fixture)
    assert guard.unknown_byte_mask == 0x303


@pytest.mark.parametrize('failure', ['before_code', 'width1', 'width4', 'shifted', 'other_cache',
                                   'wrong_pc', 'wrong_sp', 'duplicate', 'functional', 'fetch'])
def test_cached_read_exception_is_one_exact_guest_load_and_never_a_functional_or_fetch_exception(fixture, failure):
    guard = repeated_fixture(fixture)
    issue(fixture)
    if failure != 'before_code':
        repeat_step(fixture, control.A4_READ, control.FOLLOWING_PCS[0], cached_read=False)
    address, size = control.CACHE, 2
    check = guard.check_guest_read
    if failure == 'width1': size = 1
    elif failure == 'width4': size = 4
    elif failure == 'shifted': address += 1
    elif failure == 'other_cache': address = control.COMMAND_CACHE
    elif failure == 'wrong_pc': fixture['regs'][15] += 2
    elif failure == 'wrong_sp': fixture['regs'][13] += 4
    elif failure == 'duplicate': guard.check_guest_read(address, size)
    elif failure == 'functional': check = guard.check_functional_read
    elif failure == 'fetch': check = guard.check_code_fetch
    with pytest.raises(Trap):
        check(address, size)
    assert guard.unknown_byte_mask == 0x303
    assert guard.known_overwrite_bytes == 0


def test_missing_cached_read_hook_traps_before_consumed_unknown_register_can_continue(fixture):
    guard = repeated_fixture(fixture)
    issue(fixture)
    repeat_step(fixture, control.A4_READ, control.FOLLOWING_PCS[0], cached_read=False)
    with pytest.raises(Trap, match='not corroborated'):
        repeat_step(fixture, control.A4_READ, control.FOLLOWING_PCS[1])
    assert guard.sequence_pending and guard.unknown_byte_mask == 0x303


@pytest.mark.parametrize('operation', ['guest_write', 'persistent_write', 'configure'])
def test_repeated_tail_cannot_store_release_uncertainty_or_reconfigure(fixture, operation):
    guard = repeated_fixture(fixture)
    issue(fixture)
    if operation == 'configure':
        with pytest.raises(ValueError, match='while idle'):
            guard.configure_repeated_reads(enabled=False)
    else:
        fn = guard.observe_guest_write if operation == 'guest_write' else guard.observe_persistent_write
        with pytest.raises(Trap):
            fn(control.CACHE, 2, 0, pc=0x080ED410)
    assert guard.sequence_pending and guard.unknown_byte_mask == 0x303


@pytest.mark.parametrize('value', [0, 1, None, 'yes'])
def test_repeat_configuration_requires_boolean(fixture, value):
    with pytest.raises(ValueError, match='boolean'):
        fixture['guard'].configure_repeated_reads(enabled=value)


@pytest.mark.parametrize('entry_r1', [1, 0xB9F68, 0xFFFFFFFF])
def test_nonzero_repeated_a4_r1_requires_later_native_known_clobber(fixture, entry_r1):
    guard = repeated_fixture(fixture, both=False)
    guard.configure_repeated_reads(enabled=True, known_word32=lambda: 0)
    fixture['regs'][1] = entry_r1
    assert issue(fixture) == 0
    for pc in control.A4_R1_FOLLOWING_PCS:
        repeat_step(fixture, control.A4_READ, pc)
        if pc == control.CLOBBER_PC:
            assert guard.sequence_pending and fixture['regs'][1] == entry_r1
    site = guard.snapshot()['sites'][0]
    assert not guard.sequence_pending and fixture['regs'][1] == 0
    assert fixture['regs'][7] == 0x58000020
    assert site['extended_r1_count'] == 1 and site['last_discard_pc'] == 0x080ED434
    assert site['issued_count'] == site['merged_count'] == site['discarded_count'] == 2
    assert guard.unknown_byte_mask == 3 and guard.known_overwrite_bytes == 0
    assert not any(address == 0x58000032 for address, width in fixture['reads'])


@pytest.mark.parametrize('failure', ['absent', 'none', 'bool', 'nonzero', 'unequal', 'first'])
def test_extended_a4_stops_without_exact_known_clobber_and_equal_apb_cache(fixture, failure):
    if failure != 'first':
        guard = repeated_fixture(fixture, both=False)
    else:
        guard = fixture['guard']
    fixture['regs'][1] = 0xB9F68
    if failure != 'absent':
        value = dict(none=None, bool=False, nonzero=1).get(failure, 0)
        guard.configure_repeated_reads(enabled=True, known_word32=lambda: value)
    if failure == 'unequal':
        fixture['state']['apb'] = 0
    before = guard.snapshot()
    with pytest.raises(Trap):
        issue(fixture)
    assert guard.snapshot() == before


@pytest.mark.parametrize('failure', ['early_r1_change', 'late_r1_not_zero', 'r7', 'flags', 'changed_known', 'branch'])
def test_extended_r1_gate_checks_every_context_change_and_real_known_load(fixture, failure):
    guard = repeated_fixture(fixture, both=False)
    state = {'known': 0}
    guard.configure_repeated_reads(enabled=True, known_word32=lambda: state['known'])
    fixture['regs'][1] = 0xB9F68
    issue(fixture)
    for pc in control.A4_R1_FOLLOWING_PCS:
        if pc == 0x080ED432:
            break
        repeat_step(fixture, control.A4_READ, pc)
    if failure == 'early_r1_change':
        fixture['regs'][1] = 0
    if failure == 'r7':
        # repeat_step supplies the genuine preinstruction R7; falsify it after
        # setup by using the direct observer call below.
        fixture['regs'][7] = 0x58000022
        with pytest.raises(Trap):
            guard.observe_instruction(0x080ED432, r0=0x40, r1=fixture['regs'][1], r2=1,
                                      cpsr=0x60000033, sp=fixture['sp'])
        return
    if failure in ('early_r1_change', 'flags', 'branch'):
        with pytest.raises(Trap):
            repeat_step(fixture, control.A4_READ,
                        0x080ED41C if failure == 'branch' else 0x080ED432,
                        **({'cpsr': 0x80000033} if failure == 'flags' else {}))
    else:
        repeat_step(fixture, control.A4_READ, 0x080ED432)
        if failure == 'changed_known':
            state['known'] = 1
        with pytest.raises(Trap):
            repeat_step(fixture, control.A4_READ, 0x080ED434,
                        **({'r1': 0xB9F68} if failure == 'late_r1_not_zero' else {}))
    assert guard.sequence_pending and guard.unknown_byte_mask == 3


@pytest.mark.parametrize('bad', [0, 1, False, 'zero'])
def test_extended_known_word_callback_configuration_is_explicit(fixture, bad):
    with pytest.raises(ValueError, match='callback'):
        fixture['guard'].configure_repeated_reads(enabled=True, known_word32=bad)


def test_held_upgrade_derives_only_existing_first_use_counts_without_replaying(fixture):
    guard = complete_both(fixture)
    for record in guard._records.values():
        for key in ('issued_count', 'merged_count', 'discarded_count', 'repeated_count',
                    'cached_read_count', 'last_known_value', 'last_next_cache_value'):
            del record[key]
    guard.configure_repeated_reads(enabled=True)
    guard.configure_repeated_reads(enabled=True)
    assert guard.unknown_byte_mask == 0x303
    for record in guard.snapshot()['sites']:
        assert record['issued_count'] == record['merged_count'] == record['discarded_count'] == 1
        assert record['repeated_count'] == record['cached_read_count'] == 0


def test_held_upgrade_rebinds_identical_pre_reload_descriptors_only(fixture):
    guard = complete_both(fixture)
    legacy_type = type('LegacyDebugRead', (), {})
    old_sites = []
    for site in guard._sites:
        legacy = legacy_type()
        legacy.__dict__.update(vars(site))
        old_sites.append(legacy)
    guard._sites = tuple(old_sites)
    before = guard.snapshot()
    guard.configure_repeated_reads(enabled=True, known_word32=lambda: 0)
    assert guard._sites[0] is control.A4_READ and guard._sites[1] is control.COMMAND_READ
    after = guard.snapshot()
    before['repeated_reads_enabled'] = True
    before['repeated_reads_and_dsp_results'] = after['repeated_reads_and_dsp_results']
    assert after == before
    assert guard.unknown_byte_mask == 0x303


def test_held_upgrade_rejects_changed_descriptor_without_mutating_knowledge(fixture):
    from dataclasses import replace
    guard = complete(fixture)
    guard._sites = (replace(control.A4_READ, cache=control.CACHE + 1),)
    with pytest.raises(Trap, match='descriptors'):
        guard.configure_repeated_reads(enabled=True)
    assert guard.unknown_byte_mask == 3 and guard._records['a4']['issued_count'] == 1


@pytest.mark.parametrize('known', [0, 0x40])
@pytest.mark.parametrize('repeat_r1', [0, 0xB9F68])
def test_external_native_two_explicit_passes_keep_real_known_cache_update_and_unknown_mask(known, repeat_r1):
    path = os.environ.get('OT208_UNLOCKED_FIRMWARE')
    if not path:
        pytest.skip('external unlocked firmware input is not configured')
    from ot208.variant import load_unlocked
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
    import unicorn.arm_const as arm
    image = load_unlocked(path)[0].data
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    for address, size in ((0, 0x100000), (0x08000000, 0x400000), (0x40000000, 0xA000),
                          (0x50000000, 0x1000), (0x58000000, 0x1000), (0x80300000, 0x1000)):
        cpu.mem_map(address, size)
    cpu.mem_write(0x08000000, image)
    for address, source, size in ((control.CALLER, control.CALLER_SOURCE, control.CALLER_SIZE),
                                 (control.VENEER, control.VENEER_SOURCE, control.VENEER_SIZE)):
        cpu.mem_write(address, image[source - 0x08000000:source - 0x08000000 + size])
    sp = 0x40005000
    for offset, value in ((0x1C, 0x4000182B), (0x34, 0x0819A267)):
        cpu.mem_write(sp + offset, struct.pack('<I', value))
    ids = [getattr(arm, 'UC_ARM_REG_R' + str(n)) for n in range(13)]
    ids += [arm.UC_ARM_REG_SP, arm.UC_ARM_REG_LR, arm.UC_ARM_REG_PC]
    initial = [0x1000 + n for n in range(15)]
    for index, value in {0: 0, 1: 0, 4: 0x5FAA, 5: 0, 6: 0xB9F68, 7: 0x500000A0,
                         12: 0x080ED305, 13: sp, 14: 0x4000182B}.items(): initial[index] = value
    cpu.mem_write(0x8030000C, struct.pack('<H', known))
    guard = control.OpaqueDSPDebugCache(image, memory_read=cpu.mem_read,
        registers=lambda n: cpu.reg_read(ids[n]), known_apb_value=lambda: known,
        known_slave_argument=lambda: 0, known_word32=lambda: 0, enabled=True)
    guard.configure_repeated_reads(enabled=True)
    writes = []
    def read(cpu, access, address, width, value, user):
        if address in (control.ADDRESS, control.COMMAND_ADDRESS):
            response = guard.read_override(address, width, pc=cpu.reg_read(ids[15]), sp=cpu.reg_read(ids[13]))
            assert response == 0
            cpu.mem_write(address, struct.pack('<H', response))
        elif address < 0x50000000:
            guard.check_guest_read(address, width)
    def write(cpu, access, address, width, value, user):
        guard.observe_guest_write(address, width, value, pc=cpu.reg_read(ids[15]))
        guard.observe_persistent_write(address, width, value, pc=cpu.reg_read(ids[15]))
        writes.append((address, width, value))
    def code(cpu, pc, width, user):
        guard.observe_instruction(pc, r0=cpu.reg_read(ids[0]), r1=cpu.reg_read(ids[1]),
            r2=cpu.reg_read(ids[2]), cpsr=cpu.reg_read(arm.UC_ARM_REG_CPSR), sp=cpu.reg_read(ids[13]))
        if pc == control.COMMAND_FOLLOWING_PCS[-1]: cpu.emu_stop()
    cpu.hook_add(UC_HOOK_MEM_READ, read)
    cpu.hook_add(UC_HOOK_MEM_WRITE, write)
    cpu.hook_add(UC_HOOK_CODE, code)
    for count in (1, 2):
        for reg, value in zip(ids, initial): cpu.reg_write(reg, value)
        if count == 2:
            cpu.reg_write(ids[1], repeat_r1)
        cpu.reg_write(arm.UC_ARM_REG_CPSR, 0x60000033)
        cpu.emu_start(control.READ_PC | 1, 0, count=200)
        assert cpu.reg_read(ids[15]) == control.COMMAND_FOLLOWING_PCS[-1]
        assert guard.unknown_byte_mask == 0x303 and not guard.sequence_pending
        assert int.from_bytes(cpu.mem_read(control.NEXT_CACHE, 2), 'little') == known
        for site in guard.snapshot()['sites']:
            assert site['issued_count'] == site['merged_count'] == site['discarded_count'] == count
            assert site['cached_read_count'] == count - 1
    assert writes == ([(control.NEXT_CACHE, 2, known)] if known else [])
    assert guard.snapshot()['sites'][0]['last_next_cache_value'] == known
    assert guard.snapshot()['sites'][0]['extended_r1_count'] == int(repeat_r1 != 0)
    assert guard.known_overwrite_bytes == 0
    with pytest.raises(Trap): guard.check_functional_read(control.CACHE, 2)
    with pytest.raises(Trap): guard.check_code_fetch(control.COMMAND_CACHE, 2)
