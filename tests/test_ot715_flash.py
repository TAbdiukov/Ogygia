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


@pytest.mark.parametrize("read_only,ranges", [(True, None), (False, ())])
def test_host_protection_cannot_be_removed_by_guest_unlock(read_only, ranges):
    flash = device(read_only=read_only, writable_ranges=ranges)
    unlock(flash, BASE, 0x60)
    flash.write(BASE, 2, 0xd0)
    program(flash, BASE, 0)
    flash.advance(2)
    assert flash.read(BASE, 2) & 0x20
    assert flash.array_read(BASE, 2) == 0xffff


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
    flash.write(BASE, 2, 0xf0)
    unlock(flash, BASE, 0x60)
    with pytest.raises(Trap, match="geometry is unknown"):
        flash.write(BASE, 2, 0xd0)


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
