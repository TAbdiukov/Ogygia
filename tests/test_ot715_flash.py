"""OT715 NOR transactions, persistence and external original flash routines."""
import json
import os
from pathlib import Path

import pytest
from unicorn import UC_HOOK_CODE

from phoneemu.errors import Trap
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from ot715.flash import NorFlash

BASE = 0x02000000  # Synthetic board mapping; not a claimed handset partition.
SIZE = 0x4000


def device(**options):
    options.setdefault("writable_ranges", ((BASE, BASE + SIZE),))
    return NorFlash(BASE, SIZE, sector_size=0x2000, **options)


def unlock(flash, target, command):
    page = target & ~0xfff
    for offset, value in ((0xaaa, 0xaa), (0x554, 0x55), (0xaaa, command)):
        flash.write(page + offset, 2, value)


def program(flash, target, value):
    unlock(flash, target, 0xa0)
    flash.write(target, 2, value)


def erase(flash, target):
    unlock(flash, target, 0x80)
    flash.write((target & ~0xfff) + 0xaaa, 2, 0xaa)
    flash.write((target & ~0xfff) + 0x554, 2, 0x55)
    flash.write(target, 2, 0x30)


def test_program_is_delayed_and_dq6_dq7_are_causal():
    changed = []
    flash = device(busy_reads=4, on_change=lambda address, data: changed.append((address, data)))
    target = BASE + 0x1234
    program(flash, target, 0x1200)
    assert flash.array_read(target, 2) == 0xffff and not changed
    polls = [flash.read(target, 2) for _ in range(4)]
    assert all(value & 0x80 for value in polls)  # complement of programmed DQ7
    assert all(not value & 0x20 for value in polls)
    assert all((a ^ b) & 0x40 for a, b in zip(polls, polls[1:]))
    assert flash.array_read(target, 2) == 0xffff
    assert flash.read(target, 2) == 0x1200
    assert changed == [(target, bytes.fromhex("0012"))]
    assert flash.pending is None and flash.completed == 1


def test_time_completion_and_other_addresses_do_not_consume_poll_latency():
    flash = device(busy_ticks=3)
    program(flash, BASE, 0xf0)
    for _ in range(100):
        assert flash.read(BASE + 2, 2) == 0xffff
    assert flash.pending.reads_remaining == 4
    flash.advance(2)
    assert flash.array_read(BASE, 2) == 0xffff
    flash.advance(1)
    assert flash.read(BASE, 2) == 0xf0  # F0 was program data, not a reset.
    assert flash.last_change == (BASE, b"\xf0\x00")


@pytest.mark.parametrize("operation", ["program", "erase"])
def test_device_time_only_polls_do_not_complete_before_exact_deadline(operation):
    changes = []
    baseline = bytes([0xff if operation == "program" else 0]) * SIZE
    flash = device(initial=baseline, busy_ticks=3, busy_reads=None,
                   on_change=lambda address, data: changes.append((address, data)))
    target = BASE + 0x2340
    if operation == "program":
        program(flash, target, 0x1200)
    else:
        erase(flash, target)
    pending = flash.pending
    assert pending.ready_at == 3 and pending.reads_remaining is None
    polls = [flash.read(target, 2) for _ in range(100)]
    assert all((a ^ b) & 0x40 for a, b in zip(polls, polls[1:]))
    assert all(not value & 0x20 for value in polls)
    assert flash.time == 0 and flash.pending is pending and not pending.finished
    assert bytes(flash.data) == baseline and not changes
    flash.advance(2)
    for _ in range(100):
        flash.read(target, 2)
    assert flash.time == 2 and flash.pending is pending and not pending.finished
    assert bytes(flash.data) == baseline and not changes
    # Completion and committed array changes happen without a consuming read.
    flash.advance(1)
    assert flash.pending is None and flash.completed == 1 and flash.failed == 0
    assert len(changes) == 1
    if operation == "program":
        assert changes == [(target, bytes.fromhex("0012"))]
        assert flash.array_read(target, 2) == 0x1200
    else:
        assert changes == [(BASE + 0x2000, bytes([0xff]) * 0x2000)]
        assert flash.data[:0x2000] == bytes(0x2000)
        assert flash.data[0x2000:] == bytes([0xff]) * 0x2000


def test_device_time_only_protection_failure_keeps_busy_then_sticky_dq5():
    flash = device(busy_reads=None, read_only=True)
    program(flash, BASE, 0)
    for _ in range(100):
        assert not flash.read(BASE, 2) & 0x20
    assert flash.pending.reads_remaining is None and not flash.pending.finished
    assert flash.failed == 0 and flash.array_read(BASE, 2) == 0xffff
    flash.advance(1)
    assert not flash.read(BASE, 2) & 0x20
    flash.advance(1)
    assert flash.read(BASE, 2) & 0x20
    assert flash.failed == 1 and flash.completed == 0 and flash.state == "FAILED"
    assert flash.pending.finished and flash.array_read(BASE, 2) == 0xffff
    flash.write(BASE, 2, 0xf0)
    assert flash.pending is None and flash.state == "ARRAY"
    assert flash.read(BASE, 2) == 0xffff


def test_sector_erase_bounds_unlock_sequence_and_failures():
    flash = device(initial=bytes(SIZE), locked_sectors=[1])
    target = BASE + 0x2340
    erase(flash, target)
    flash.advance(2)
    assert flash.read(target, 2) & 0x20
    assert not flash.read(target, 2) & 0x80
    assert flash.array_read(target, 2) == 0
    flash.write(target, 2, 0xf0)
    unlock(flash, target, 0x60)
    flash.write(target, 2, 0xd0)
    assert not flash.locked_sectors
    erase(flash, target)
    assert flash.array_read(target, 2) == 0
    assert not flash.read(target, 2) & 0xa0
    flash.advance(2)
    assert flash.data[:0x2000] == bytes(0x2000)
    assert flash.data[0x2000:] == bytes([0xff]) * 0x2000


def test_zero_to_one_reports_failure_and_only_programs_one_to_zero():
    flash = device()
    program(flash, BASE, 0x00aa)
    flash.advance(2)
    program(flash, BASE, 0x0055)
    flash.advance(2)
    assert flash.array_read(BASE, 2) == 0
    first, second = flash.read(BASE, 2), flash.read(BASE, 2)
    assert first & 0x20 and second & 0x20
    assert (first ^ second) & 0x40
    assert flash.failed == 1 and flash.state == "FAILED"
    flash.write(BASE, 2, 0xf0)
    assert flash.read(BASE, 2) == 0 and flash.pending is None


@pytest.mark.parametrize("sector_size", [None, 0x2000])
@pytest.mark.parametrize("read_only,ranges", [(True, ((BASE, BASE + SIZE),)), (False, ())])
def test_host_protection_cannot_be_removed_by_guest_unlock(read_only, ranges, sector_size):
    flash = NorFlash(BASE, SIZE, sector_size=sector_size,
                     read_only=read_only, writable_ranges=ranges)
    unlock(flash, BASE, 0x60)
    flash.write(BASE, 2, 0xd0)
    program(flash, BASE, 0)
    flash.advance(2)
    assert flash.read(BASE, 2) & 0x20
    assert flash.array_read(BASE, 2) == 0xffff
    assert flash.writable_ranges == ranges and flash.read_only == read_only
    assert flash.pending.error == "write_protected" and flash.completed == 0


def test_empty_lock_unlock_needs_no_geometry_and_changes_no_array_state():
    rows = []
    baseline = bytes([0xa5]) * SIZE
    flash = NorFlash(BASE, SIZE, initial=baseline,
                     trace=lambda category, event, **fields: rows.append((event, fields)))
    for target in (BASE, BASE + 0x2000):
        unlock(flash, target, 0x60)
        flash.write(target, 2, 0xd0)
        assert flash.state == "ARRAY" and flash.pending is None
        flash.write((target & ~0xfff) + 0xaaa, 2, 0xf0)
    assert flash.sector_sizes is None and not flash.locked_sectors
    assert flash.data == baseline and flash.last_change is None
    assert flash.completed == flash.failed == 0 and flash.writable_ranges == ()
    events = [fields for event, fields in rows if event == "block_unlock"]
    assert len(events) == 2
    assert all(event["sector"] is None and not event["geometry_known"]
               and event["empty_lock_state_unchanged"]
               and event["locks_before"] == event["locks_after"] == 0 for event in events)
    with pytest.raises(Trap, match="geometry is unknown"):
        erase(flash, BASE)


def test_configured_unlock_removes_only_the_addressed_sector_lock():
    flash = device(locked_sectors=[0, 1])
    unlock(flash, BASE + 0x2340, 0x60)
    flash.write(BASE + 0x2340, 2, 0xd0)
    assert flash.locked_sectors == {0}
    program(flash, BASE, 0)
    flash.advance(2)
    assert flash.pending.error == "sector_locked"
    assert flash.array_read(BASE, 2) == 0xffff
    flash.write(BASE, 2, 0xf0)
    program(flash, BASE + 0x2340, 0)
    flash.advance(2)
    assert flash.array_read(BASE + 0x2340, 2) == 0
    assert flash.locked_sectors == {0}


def test_command_bank_comes_from_transaction_page_and_wrong_lg_address_traps():
    flash = device()
    flash.write(BASE + 0x1aaa, 2, 0xaa)
    with pytest.raises(Trap):
        flash.write(BASE + 0x1555, 2, 0x55)
    flash.write(BASE + 0x1aaa, 2, 0xaa)
    with pytest.raises(Trap):
        flash.write(BASE + 0x554, 2, 0x55)
    assert flash.data == bytes([0xff]) * SIZE
    program(flash, BASE + 0x3200, 0)
    flash.advance(2)
    assert flash.read(BASE + 0x3200, 2) == 0


def test_unknown_ids_and_query_words_are_explicit_blockers():
    flash = device()
    unlock(flash, BASE, 0x90)
    with pytest.raises(Trap, match="not established"):
        flash.read(BASE, 2)
    flash.write(BASE, 2, 0xff)
    flash.write(BASE + 0xaaa, 2, 0x98)
    with pytest.raises(Trap, match="not established"):
        flash.read(BASE, 2)
    configured = device(manufacturer_id=1, device_id=0x1234, query_words={0x20: 0x51})
    unlock(configured, BASE, 0x90)
    assert configured.read(BASE, 2) == 1
    assert configured.read(BASE + 2, 2) == 0x1234
    with pytest.raises(Trap):
        configured.read(BASE + 4, 2)
    configured.write(BASE, 2, 0xf0)
    configured.write(BASE + 0xaa, 2, 0x98)
    assert configured.read(BASE + 0x20, 2) == 0x51


def test_access_bounds_widths_and_nonuniform_geometry():
    flash = NorFlash(BASE, SIZE, sector_sizes=(0x1000, 0x1000, 0x2000), initial=bytes(SIZE),
                     writable_ranges=((BASE, BASE + SIZE),))
    erase(flash, BASE + 0x1000)
    flash.advance(2)
    assert flash.data[:0x1000] == bytes(0x1000)
    assert flash.data[0x1000:0x2000] == bytes([0xff]) * 0x1000
    assert flash.data[0x2000:] == bytes(0x2000)
    for address, width in ((BASE - 1, 1), (BASE + SIZE - 1, 2), (BASE, 8)):
        with pytest.raises(Trap):
            flash.read(address, width)
    for address, width in ((BASE, 1), (BASE + 1, 2), (BASE, 4)):
        with pytest.raises(Trap):
            flash.write(address, width, 0xaa)
    with pytest.raises(ValueError):
        device(busy_reads=0)


def test_unknown_geometry_and_writable_partition_are_not_invented():
    flash = NorFlash(BASE, SIZE)
    assert flash.sector_sizes is None and flash.writable_ranges == ()
    assert flash.read(BASE, 4) == 0xffffffff
    program(flash, BASE, 0)
    flash.advance(2)
    assert flash.array_read(BASE, 2) == 0xffff and flash.read(BASE, 2) & 0x20
    flash.write(BASE, 2, 0xf0)
    with pytest.raises(Trap, match="geometry is unknown"):
        erase(flash, BASE)


def test_partial_geometry_erases_only_known_sector_and_leaves_gaps_unknown():
    baseline = bytes([0x5a]) * SIZE
    regions = ((BASE, BASE + 0x1000, 0x1000), (BASE + 0x2000, BASE + SIZE, 0x1000))
    flash = NorFlash(BASE, SIZE, sector_regions=regions, initial=baseline,
                     writable_ranges=((BASE, BASE + SIZE),))
    assert flash.sector_sizes is None and flash.sector_regions == regions
    erase(flash, BASE + 0x2ffe)
    assert flash.data == baseline
    assert flash.pending.address == BASE + 0x2000 and flash.pending.end == BASE + 0x3000
    flash.advance(2)
    assert flash.data[:0x2000] == baseline[:0x2000]
    assert flash.data[0x2000:0x3000] == bytes([0xff]) * 0x1000
    assert flash.data[0x3000:] == baseline[0x3000:]
    with pytest.raises(Trap, match="geometry is unknown"):
        erase(flash, BASE + 0x1000)
    assert flash.completed == 1 and flash.pending is None


def test_partial_geometry_does_not_grant_writes_or_unlock_other_sector():
    regions = ((BASE, BASE + 0x2000, 0x1000),)
    flash = NorFlash(BASE, SIZE, sector_regions=regions,
                     writable_ranges=((BASE, BASE + 0x2000),), locked_sectors=[0, 1])
    unlock(flash, BASE + 0x1000, 0x60)
    flash.write(BASE + 0x1000, 2, 0xd0)
    assert flash.locked_sectors == {0}
    program(flash, BASE, 0xff7f)
    flash.advance(2)
    assert flash.pending.error == "sector_locked"
    flash.write(BASE, 2, 0xf0)
    program(flash, BASE + 0x1000, 0xff7f)
    flash.advance(2)
    assert flash.array_read(BASE + 0x1000, 2) == 0xff7f
    program(flash, BASE + 0x2000, 0)
    flash.advance(2)
    assert flash.pending.error == "write_protected"
    assert flash.array_read(BASE + 0x2000, 2) == 0xffff
    assert flash.completed == 1 and flash.failed == 2


def test_partial_geometry_persistence_matches_regions_and_protected_tail(tmp_path):
    path = tmp_path / "partial.nor.json"
    regions = ((BASE, BASE + 0x2000, 0x1000),)
    options = dict(sector_regions=regions, writable_ranges=((BASE, BASE + 0x2000),), path=path)
    flash = NorFlash(BASE, SIZE, **options)
    program(flash, BASE + 0x1fe, 0xff7f)
    flash.advance(2)
    assert flash.save()
    saved = json.loads(path.read_text())
    assert saved["sector_sizes"] is None and saved["sector_regions"] == [list(regions[0])]
    assert saved["changes"] == [{"offset": 0x1fe, "data": "7f"}]
    restored = NorFlash(BASE, SIZE, **options)
    assert restored.array_read(BASE + 0x1fe, 2) == 0xff7f
    assert restored.data[0x2000:] == bytes([0xff]) * 0x2000
    with pytest.raises(ValueError, match="geometry"):
        NorFlash(BASE, SIZE, **(options | {"sector_regions": ((BASE, BASE + 0x2000, 0x2000),)}))
    with pytest.raises(ValueError, match="geometry"):
        NorFlash(BASE, SIZE, **(options | {"sector_regions": None}))
    saved["changes"].append({"offset": 0x2000, "data": "00"})
    path.write_text(json.dumps(saved))
    with pytest.raises(ValueError, match="protected"):
        NorFlash(BASE, SIZE, **options)


@pytest.mark.parametrize("read_only", [False, True])
def test_empty_legacy_state_can_migrate_geometry_only_after_identity_check(tmp_path, read_only):
    path = tmp_path / "legacy.nor.json"
    legacy = NorFlash(BASE, SIZE, path=path)
    assert legacy.save()
    saved = json.loads(path.read_text())
    del saved["sector_regions"]  # Earlier writer did not emit partial geometry.
    path.write_text(json.dumps(saved))
    original_file = path.read_bytes()
    regions = ((BASE, BASE + 0x2000, 0x1000),)
    options = dict(path=path, sector_regions=regions, read_only=read_only,
                   writable_ranges=((BASE, BASE + 0x2000),))
    restored = NorFlash(BASE, SIZE, **options)
    assert restored.dirty and restored.data == bytes([0xff]) * SIZE
    assert path.read_bytes() == original_file  # Loading never rewrites the file.
    assert restored.save() is not read_only
    if read_only:
        assert path.read_bytes() == original_file
    else:
        assert json.loads(path.read_text())["sector_regions"] == [list(regions[0])]
        assert json.loads(path.read_text())["changes"] == []
    with pytest.raises(ValueError, match="does not match"):
        NorFlash(BASE, SIZE, initial=bytes(SIZE), **options)


@pytest.mark.parametrize("regions", [
    ((BASE, BASE + 0x1800, 0x1000),),
    ((BASE + 0x1000, BASE + 0x3000, 0x2000),),
    ((BASE, BASE + 0x2000, 0x1000), (BASE + 0x1000, BASE + SIZE, 0x1000)),
    ((BASE, BASE + SIZE + 0x1000, 0x1000),),
    ((BASE, BASE + SIZE, 0x800),),
    ((BASE, BASE + SIZE),),
])
def test_partial_geometry_rejects_invalid_or_overlapping_regions(regions):
    with pytest.raises(ValueError):
        NorFlash(BASE, SIZE, sector_regions=regions)


def test_partial_geometry_cannot_be_combined_with_full_geometry():
    with pytest.raises(ValueError, match="only one"):
        NorFlash(BASE, SIZE, sector_size=0x2000, sector_regions=((BASE, BASE + SIZE, 0x1000),))


def test_empty_unlock_outside_partial_geometry_preserves_unknown_extent():
    rows = []
    flash = NorFlash(BASE, SIZE, sector_regions=((BASE, BASE + 0x1000, 0x1000),),
                     trace=lambda category, event, **fields: rows.append((event, fields)))
    unlock(flash, BASE + 0x2000, 0x60)
    flash.write(BASE + 0x2000, 2, 0xd0)
    fields = next(fields for event, fields in rows if event == "block_unlock")
    assert fields["sector"] is None and not fields["geometry_known"]
    assert fields["empty_lock_state_unchanged"]
    assert not flash.locked_sectors and flash.writable_ranges == ()
    with pytest.raises(Trap, match="geometry is unknown"):
        erase(flash, BASE + 0x2000)


def test_persistence_contains_changed_bytes_and_requires_matching_baseline(tmp_path):
    path = tmp_path / "phone.nor.json"
    baseline = bytes([0xa5]) * SIZE
    flash = device(initial=baseline, path=path, writable_ranges=((BASE, BASE + 0x2000),))
    program(flash, BASE + 0x100, 0x0001)
    flash.advance(2)
    assert flash.save()
    saved = json.loads(path.read_text())
    assert saved["changes"] == [{"offset": 0x100, "data": "0100"}]
    assert path.stat().st_size < 400
    assert not flash.save()
    restored = device(initial=baseline, path=path, writable_ranges=((BASE, BASE + 0x2000),))
    assert restored.array_read(BASE + 0x100, 2) == 1
    assert restored.array_read(BASE + 0x102, 2) == 0xa5a5
    with pytest.raises(ValueError, match="does not match"):
        device(path=path)
    with pytest.raises(ValueError, match="protected"):
        device(initial=baseline, path=path, writable_ranges=())


def test_incomplete_operations_are_not_persisted_and_fresh_replaces_state(tmp_path):
    path = tmp_path / "state.json"
    flash = device(path=path)
    program(flash, BASE, 0)
    assert flash.save()  # Saves the still-erased committed array only.
    assert device(path=path).read(BASE, 2) == 0xffff
    flash.write(BASE, 2, 0xf0)
    flash.advance(10)
    assert flash.array_read(BASE, 2) == 0xffff
    program(flash, BASE, 0)
    flash.advance(2)
    assert flash.save()
    assert device(path=path).read(BASE, 2) == 0
    fresh = device(path=path, fresh=True)
    assert fresh.read(BASE, 2) == 0xffff
    assert fresh.save()
    assert json.loads(path.read_text())["changes"] == []


def test_failed_atomic_replace_keeps_old_state_and_cleans_temporary(tmp_path, monkeypatch):
    path = tmp_path / "state.json"
    flash = device(path=path)
    flash.save()
    old = path.read_bytes()
    program(flash, BASE, 0)
    flash.advance(2)
    def fail(*args):
        raise OSError("simulated replace failure")
    monkeypatch.setattr("ot715.flash.os.replace", fail)
    with pytest.raises(OSError, match="simulated"):
        flash.save()
    assert path.read_bytes() == old and flash.dirty
    assert sorted(p.name for p in tmp_path.iterdir()) == ["state.json"]


def _firmware_core(flash):
    path = os.environ.get("OT715_FIRMWARE")
    if not path:
        pytest.skip("Set OT715_FIRMWARE to the external raw image")
    data = Path(path).read_bytes()
    core = CoreMachine(native_hooks="python")
    core.memory.map(MemoryRegion(0x035fd000, 0x1000, "external original NOR routines", "rx"))
    core.write(0x035fd000, data[0x5fd000:0x5fe000])
    core.memory.map(MemoryRegion(0x03000000, 0x1000, "firmware globals for isolated call", "rw", 0))
    core.memory.map(MemoryRegion(0x00100000, 0x1000, "isolated stack and return sentinel", "rwx", 0))
    core.memory.map(MemoryRegion(0x06002000, 0x1000, "retained clock config for isolated call", "rw", 0))
    core.map_device(BASE, SIZE, flash, "synthetic configured NOR")
    core.cpu.set_reg(13, 0x00100f00)
    core.cpu.set_reg(14, 0x00100001)
    def returned(uc, address, width, data):
        core.pending = ("stop", "original_nor_return")
        uc.emu_stop()
    core.uc.hook_add(UC_HOOK_CODE, returned, begin=0x00100000, end=0x00100000)
    return core


def test_external_original_erase_unlock_and_dq7_poll_return():
    flash = device(initial=bytes(SIZE), locked_sectors=[1])
    core = _firmware_core(flash)
    core.cpu.set_reg(0, BASE + 0x2340)
    core.cpu.branch(0x035fd025)
    assert core.run(1, quantum=10000) == "original_nor_return"
    assert core.cpu.reg(0) == 0x80
    assert flash.completed == 1 and not flash.locked_sectors
    assert flash.data[:0x2000] == bytes(0x2000)
    assert flash.data[0x2000:] == bytes([0xff]) * 0x2000


def test_external_original_erase_with_only_the_data_sector_known():
    flash = NorFlash(BASE, SIZE, initial=bytes(SIZE),
                     sector_regions=((BASE + 0x2000, BASE + SIZE, 0x2000),),
                     writable_ranges=((BASE + 0x2000, BASE + SIZE),))
    core = _firmware_core(flash)
    core.cpu.set_reg(0, BASE + 0x2340)
    core.cpu.branch(0x035fd025)
    assert core.run(1, quantum=10000) == "original_nor_return"
    assert core.cpu.reg(0) == 0x80 and flash.completed == 1 and flash.failed == 0
    assert flash.data[:0x2000] == bytes(0x2000)
    assert flash.data[0x2000:] == bytes([0xff]) * 0x2000
    with pytest.raises(Trap, match="geometry is unknown"):
        erase(flash, BASE)


def test_external_original_programmer_uses_global_pointers_and_dq6_poll():
    flash = device()
    core = _firmware_core(flash)
    core.w32(0x03000018, BASE + 0x1004)
    core.w32(0x0300001c, 0x00100200)
    core.write(0x00100200, bytes.fromhex("3412f000"))
    core.cpu.set_reg(0, 2)
    core.cpu.branch(0x035fd0af)
    assert core.run(1, quantum=10000) == "original_nor_return"
    assert core.cpu.reg(0) == 0x80
    assert flash.data[0x1004:0x1008] == bytes.fromhex("3412f000")
    assert flash.completed == 2 and flash.failed == 0
    assert core.u32(0x03000018) == BASE + 0x1006
    assert core.u32(0x0300001c) == 0x00100204


@pytest.mark.parametrize("entry,operation", [(0x035fd025, "erase"), (0x035fd0af, "program")])
def test_external_original_failure_status_is_not_fabricated_success(entry, operation):
    flash = device(read_only=True)
    core = _firmware_core(flash)
    if operation == "erase":
        core.cpu.set_reg(0, BASE + 0x2340)
    else:
        core.w32(0x03000018, BASE + 0x1004)
        core.w32(0x0300001c, 0x00100200)
        core.write(0x00100200, bytes.fromhex("3412"))
        core.cpu.set_reg(0, 1)
    core.cpu.branch(entry)
    assert core.run(1, quantum=10000) == "original_nor_return"
    assert core.cpu.reg(0) == 0x81
    assert flash.failed == 1 and flash.completed == 0
    assert flash.data == bytes([0xff]) * SIZE


@pytest.mark.parametrize("operation", ["program", "erase"])
@pytest.mark.parametrize("read_only", [False, True])
def test_external_original_nor_waits_for_device_time_without_poll_completion(operation, read_only):
    baseline = bytes([0xff if operation == "program" else 0]) * SIZE
    flash = device(initial=baseline, busy_reads=None, read_only=read_only)
    core = _firmware_core(flash)
    if operation == "program":
        core.w32(0x03000018, BASE + 0x1004)
        core.w32(0x0300001c, 0x00100200)
        core.write(0x00100200, bytes.fromhex("3412"))
        core.cpu.set_reg(0, 1)
        core.cpu.branch(0x035fd0af)
    else:
        core.cpu.set_reg(0, BASE + 0x2340)
        core.cpu.branch(0x035fd025)
    # This isolated CPU has no board clock. Original status-loop work alone
    # must not consume NOR latency, even after hundreds of native loads.
    assert core.run(1, quantum=2000) == "budget_exhausted"
    assert flash.pending is not None and flash.pending.reads_remaining is None
    assert flash.time == 0 and flash.completed == flash.failed == 0
    assert bytes(flash.data) == baseline
    flash.advance(1)
    assert core.run(1, quantum=1000) == "budget_exhausted"
    assert flash.pending is not None and not flash.pending.finished
    assert bytes(flash.data) == baseline
    flash.advance(1)
    assert core.run(1, quantum=1000) == "original_nor_return"
    assert core.cpu.reg(0) == (0x81 if read_only else 0x80)
    assert flash.pending is None and flash.state == "ARRAY"
    assert flash.failed == int(read_only) and flash.completed == int(not read_only)
    if read_only:
        assert bytes(flash.data) == baseline
    elif operation == "program":
        assert flash.data[0x1004:0x1006] == bytes.fromhex("3412")
    else:
        assert flash.data[:0x2000] == bytes(0x2000)
        assert flash.data[0x2000:] == bytes([0xff]) * 0x2000


def test_flash_trace_preserves_cpu_context_and_device_state():
    rows = []
    flash = device(context=lambda: dict(pc=0x1234, state="Thumb", mode=19),
                   trace=lambda category, event, **fields: rows.append((category, event, fields)))
    program(flash, BASE, 0)
    write = next(fields for category, event, fields in rows if event == "write")
    assert write["state"] == "Thumb" and write["mode"] == 19 and write["flash_state"] == "ARRAY"


def test_external_physical_resource_map_is_a_real_linked_list():
    path = os.environ.get("OT715_FIRMWARE")
    if not path:
        pytest.skip("Set OT715_FIRMWARE to the external raw image")
    raw = Path(path).read_bytes()
    assert int.from_bytes(raw[0x221760:0x221764], "little") == 0x03bfc014
    assert int.from_bytes(raw[0x1fc014:0x1fc018], "little") == 0x03bf0014
    assert int.from_bytes(raw[0x1fc018:0x1fc01a], "little") == 0x70
    assert int.from_bytes(raw[0x1f0014:0x1f0018], "little") == 0x03bf0120
    assert int.from_bytes(raw[0x1f0018:0x1f001a], "little") == 0x72


@pytest.mark.parametrize("entry,offset,length,expected", [
    (0x03c12f5d, 0x0effff, 2, 1),  # Extends past the filesystem partition.
    (0x03c12f5d, 0x0f0000, 0, 0),  # Empty write at the exclusive endpoint.
    (0x03c12f31, 0x0f0000, 0, 1),  # Erase rejects that endpoint.
])
def test_external_original_filesystem_bounds_use_compiled_descriptor(entry, offset, length, expected):
    path = os.environ.get("OT715_FIRMWARE")
    if not path:
        pytest.skip("Set OT715_FIRMWARE to the external raw image")
    raw = Path(path).read_bytes()
    descriptor = raw[0x246fc4:0x246fe0]
    assert int.from_bytes(descriptor[0:4], "little") == 0x03a00000
    assert int.from_bytes(descriptor[4:8], "little") == 0x10000
    assert int.from_bytes(descriptor[8:10], "little") == 14
    assert raw[0xf000c:0xf000e] == bytes.fromhex("55aa")
    assert int.from_bytes(raw[0xf0018:0xf001a], "little") == 0x18
    core = CoreMachine(native_hooks="python")
    for base, size, file_offset in ((0x03c12000, 0x2000, 0x212000),
                                    (0x03c46000, 0x1000, 0x246000)):
        core.memory.map(MemoryRegion(base, size, "external filesystem instructions/descriptor", "rx"))
        core.write(base, raw[file_offset:file_offset + size])
    core.memory.map(MemoryRegion(0x03000000, 0x1000, "filesystem descriptor pointer", "rw", 0))
    core.memory.map(MemoryRegion(0x00100000, 0x1000, "isolated stack and sentinel", "rwx", 0))
    core.w32(0x0300002c, 0x03c46fc4)
    core.cpu.set_reg(0, offset)
    core.cpu.set_reg(1, 0x00100200)
    core.cpu.set_reg(2, length)
    core.cpu.set_reg(13, 0x00100f00)
    core.cpu.set_reg(14, 0x00100001)
    def returned(uc, address, width, data):
        core.pending = ("stop", "original_filesystem_return")
        uc.emu_stop()
    core.uc.hook_add(UC_HOOK_CODE, returned, begin=0x00100000, end=0x00100000)
    core.cpu.branch(entry)
    assert core.run(1, quantum=1000) == "original_filesystem_return"
    assert core.cpu.reg(0) == expected
