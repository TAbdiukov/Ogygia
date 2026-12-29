"""Synthetic NOR contracts, separately scoped original selected-code fixtures."""
import copy
import json
import os
from pathlib import Path

import pytest

from ot756.flash import (BASE, BANK_SIZE, VOLUME_END, SECTOR_SIZE, SECTOR_COUNT,
                         ERASE_TICKS, PROGRAM_TICKS, NorFlash)
from phoneemu.errors import Trap


@pytest.fixture
def synthetic_flash(monkeypatch):
    # Pure endpoint tests deliberately replace image authorization. Production
    # NorFlash always calls the exact external-image validator.
    monkeypatch.setattr('ot756.flash.validate_image', lambda raw: None)
    def make(path=None, *, read_only=False, baseline=None):
        raw = bytes([0xFF]) * 0x1000000 if baseline is None else baseline
        return NorFlash(raw, path, read_only=read_only)
    return make


def unlock(flash, address=BASE):
    for value in (0xFF, 0x60, 0xD0, 0xFF):
        flash.write(address, 2, value)


def program(flash, address=BASE, value=0x1234):
    flash.write(address, 2, 0x40)
    flash.write(address, 2, value)


def test_production_rejects_wrong_image_before_creating_storage(tmp_path):
    with pytest.raises(ValueError, match='Unsupported OT-756'):
        NorFlash(bytes(0x1000000), tmp_path / 'ot756.nv')
    assert not list(tmp_path.iterdir())


def test_reads_do_not_complete_and_only_completed_deltas_survive_restart(synthetic_flash, tmp_path):
    path = tmp_path / 'ot756.nv'
    flash = synthetic_flash(path)
    unlock(flash)
    program(flash)
    for _ in range(20):
        assert flash.read(BASE, 2) == 0
    assert not path.exists()
    flash.advance(PROGRAM_TICKS - 1)
    assert flash.read(BASE, 2) == 0
    flash.advance(1)
    assert flash.read(BASE, 2) == 0x80
    assert path.exists() and flash.completed_operations == 1
    flash.write(BASE, 2, 0xFF)
    assert flash.read(BASE, 2) == 0x1234
    cold = synthetic_flash(path)
    assert cold.read(BASE, 2) == 0x1234
    assert cold.pending is None and not cold.unlocked
    document = json.loads(path.read_text())
    assert len(document['sectors']) == 1 and document['sectors'][0]['index'] == 0


@pytest.mark.parametrize('data', [0xFF, 0x40, 0x50, 0x70, 0xD0, 0xB0])
def test_command_looking_halfwords_remain_program_data(synthetic_flash, data):
    flash = synthetic_flash()
    unlock(flash)
    program(flash, value=data)
    assert flash.pending['value'] == data
    flash.advance(PROGRAM_TICKS)
    flash.write(BASE, 2, 0xFF)
    assert flash.read(BASE, 2) == data


def test_read_only_locked_and_protected_writes_report_native_error(synthetic_flash, tmp_path):
    for read_only, address in [(True, BASE), (False, VOLUME_END)]:
        flash = synthetic_flash(tmp_path / 'ot756.nv', read_only=read_only)
        unlock(flash, address)
        program(flash, address, 0)
        assert flash.read(address, 2) & 0x92 == 0x92
        assert flash.pending is None and not flash.sectors
        flash.write(address, 2, 0x50)
        flash.write(address, 2, 0x20)
        flash.write(address, 2, 0xD0)
        assert flash.read(address, 2) & 0xA2 == 0xA2
        assert not (tmp_path / 'ot756.nv').exists()
    locked = synthetic_flash()
    program(locked, value=0)
    assert locked.read(BASE, 2) == 0x92


def test_erase_suspension_has_no_early_array_commit(synthetic_flash):
    raw = bytearray([0xFF]) * 0x1000000
    raw[:SECTOR_SIZE] = bytes(SECTOR_SIZE)
    flash = synthetic_flash(baseline=raw)
    unlock(flash)
    flash.write(BASE, 2, 0x20)
    flash.write(BASE, 2, 0xD0)
    flash.advance(5)
    flash.write(BASE, 2, 0xB0)
    assert flash.read(BASE, 2) == 0xC0
    flash.write(BASE, 2, 0xFF)
    assert flash.read(BASE + 4, 4) == 0
    flash.advance(100)
    assert flash.pending['remaining'] == ERASE_TICKS - 5
    flash.write(BASE, 2, 0xD0)
    flash.advance(ERASE_TICKS - 5)
    flash.write(BASE, 2, 0xFF)
    assert flash.read(BASE, 4) == 0xFFFFFFFF
    assert flash.read(BASE + SECTOR_SIZE - 2, 2) == 0xFFFF
    assert flash.completed_operations == 1


def test_suspended_erase_clear_status_retains_work_and_cold_committed_backing(synthetic_flash, tmp_path):
    raw = bytearray([0xFF]) * 0x1000000
    raw[:SECTOR_SIZE] = bytes(SECTOR_SIZE)
    path = tmp_path / 'ot756.nv'
    flash = synthetic_flash(path, baseline=raw)
    unlock(flash)
    flash.write(BASE, 2, 0x20)
    flash.write(BASE, 2, 0xD0)
    flash.advance(5)
    flash.write(BASE, 2, 0xB0)
    operation = flash.pending
    before = flash.snapshot()
    # The native cleanup can clear twice, including after selecting ARRAY.
    for _ in range(2):
        flash.write(BASE, 2, 0x50)
        assert flash.pending is operation and flash.read(BASE, 2) == 0xC0
        assert flash.snapshot() == before
        flash.write(BASE, 2, 0xFF)
        assert flash.read(BASE, 4) == 0
    flash.advance(100)
    assert flash.pending is operation and operation['remaining'] == ERASE_TICKS - 5
    assert not path.exists() and flash.completed_operations == 0
    restored = synthetic_flash(path, baseline=raw)
    restored.restore(flash.snapshot())
    assert restored.snapshot() == flash.snapshot() and not path.exists()
    restored.write(BASE, 2, 0xD0)
    restored.advance(ERASE_TICKS - 5)
    restored.write(BASE, 2, 0xFF)
    assert restored.read(BASE, 4) == 0xFFFFFFFF
    assert restored.completed_operations == 1 and path.exists()
    assert synthetic_flash(path, baseline=raw).read(BASE, 4) == 0xFFFFFFFF


def test_clear_status_does_not_admit_other_busy_commands_or_owners(synthetic_flash):
    flash = synthetic_flash()
    unlock(flash)
    program(flash)
    before = flash.snapshot()
    with pytest.raises(Trap, match='unsupported command 0x50'):
        flash.write(BASE, 2, 0x50)
    assert flash.snapshot() == before
    flash.reset()
    unlock(flash)
    flash.write(BASE, 2, 0x20)
    flash.write(BASE, 2, 0xD0)
    before = flash.snapshot()
    with pytest.raises(Trap, match='unsupported command 0x50'):
        flash.write(BASE, 2, 0x50)
    assert flash.snapshot() == before
    flash.write(BASE, 2, 0xB0)
    before = flash.snapshot()
    for address, width, value in ((BASE+2, 2, 0x50), (BASE, 1, 0x50), (BASE, 2, 0x30)):
        with pytest.raises(Trap):
            flash.write(address, width, value)
        assert flash.snapshot() == before


def test_late_suspend_and_resume_require_the_ready_erase_owner(synthetic_flash):
    flash = synthetic_flash()
    target = BASE + 14 * SECTOR_SIZE
    for value in (0xB0, 0xD0):
        with pytest.raises(Trap, match='unsupported NOR command'):
            flash.write(target, 2, value)
    unlock(flash, target)
    flash.write(target, 2, 0x20)
    flash.write(target, 2, 0xD0)
    flash.advance(ERASE_TICKS)
    ready = flash.snapshot()
    for address, width, value in ((target, 1, 0xB0), (target, 4, 0xB0),
                                  (target + 2, 2, 0xB0), (target + SECTOR_SIZE, 2, 0xB0),
                                  (target, 2, 0xD0), (target, 2, 0x98)):
        with pytest.raises(Trap):
            flash.write(address, width, value)
        assert flash.snapshot() == ready
    flash.write(target, 2, 0xB0)
    assert flash.snapshot() == ready and flash.read(target, 2) == 0x80
    flash.write(target, 2, 0xFF)
    array = flash.snapshot()
    for address, value in ((target, 0xB0), (target + SECTOR_SIZE, 0xD0)):
        with pytest.raises(Trap, match='unsupported NOR command'):
            flash.write(address, 2, value)
        assert flash.snapshot() == array
    flash.write(target, 2, 0xD0)
    assert flash.snapshot() == array and flash.read(target, 4) == 0xFFFFFFFF


def test_reset_aborts_pending_and_phase_retains_completed_sectors(synthetic_flash):
    flash = synthetic_flash()
    unlock(flash)
    program(flash, value=0x1200)
    flash.advance(PROGRAM_TICKS)
    flash.write(BASE, 2, 0xFF)
    program(flash, BASE + 2, 0)
    flash.advance(1)
    flash.reset()
    flash.advance(100)
    assert flash.read(BASE, 4) == 0xFFFF1200
    assert flash.pending is None and flash.phase is None and not flash.unlocked
    assert flash.completed_operations == 1


def test_transaction_ownership_unknown_commands_and_widths_are_strict(synthetic_flash):
    flash = synthetic_flash()
    for address, width, value in [(BASE, 1, 0x40), (BASE + 1, 2, 0x40),
                                  (BASE, 4, 0x40), (BASE, 2, 0x98)]:
        with pytest.raises(Trap):
            flash.write(address, width, value)
    unlock(flash)
    flash.write(BASE, 2, 0x40)
    with pytest.raises(Trap, match='transaction address'):
        flash.write(BASE + 2, 2, 0)
    assert flash.phase == 'program'
    flash.write(BASE, 2, 0)
    with pytest.raises(Trap, match='operation owner'):
        flash.write(BASE + 2, 2, 0x70)
    flash.write(BASE, 2, 0xFF)
    with pytest.raises(Trap, match='remains busy'):
        flash.read(BASE, 2)


def test_command_alignment_uses_recovered_native_unlock_and_erase_addresses(synthetic_flash):
    flash = synthetic_flash()
    for command, address in [(0x60, BASE + 2), (0x20, BASE + 0x2000)]:
        with pytest.raises(Trap, match='recovered alignment'):
            flash.write(address, 2, command)
        assert flash.phase is None
    # Original short programming aligns unlock traffic to 8 KiB, including
    # interior granules of the selected 128-KiB volume sector.
    unlock(flash, BASE + 0x2000)
    assert flash.unlocked == {0}


def test_programming_cannot_set_zero_bits_back_to_one(synthetic_flash):
    flash = synthetic_flash()
    unlock(flash)
    program(flash, value=0)
    flash.advance(PROGRAM_TICKS)
    program(flash, value=0xFFFF)
    assert flash.pending is None and flash.read(BASE, 2) == 0x90
    flash.write(BASE, 2, 0xFF)
    assert flash.read(BASE, 2) == 0


def test_array_widths_protected_metadata_and_bounds(synthetic_flash):
    flash = synthetic_flash()
    assert flash.read(BASE + BANK_SIZE - 4, 4) == 0xFFFFFFFF
    assert flash.read(VOLUME_END + 1, 1) == 0xFF
    for address, width in [(BASE - 1, 1), (BASE + BANK_SIZE, 2), (BASE + 1, 4)]:
        with pytest.raises(Trap):
            flash.read(address, width)


def test_pending_snapshot_restores_without_persisting_and_rejects_foreign(synthetic_flash, tmp_path):
    original = synthetic_flash()
    unlock(original)
    program(original, value=0xABCD)
    original.advance(1)
    restored = synthetic_flash(tmp_path / 'ot756.nv')
    restored.restore(original.snapshot())
    assert not restored.path.exists()
    assert restored.snapshot() == original.snapshot()
    before = restored.snapshot()
    bad = copy.deepcopy(before)
    bad['firmware_sha256'] = 'foreign'
    with pytest.raises(ValueError, match='Incompatible'):
        restored.restore(bad)
    assert restored.snapshot() == before
    restored.advance(PROGRAM_TICKS - 1)
    assert restored.path.exists()


def test_pending_state_rejects_wrong_owner_and_illegal_bit_transition(synthetic_flash):
    flash = synthetic_flash()
    unlock(flash)
    program(flash, value=0)
    before = flash.snapshot()
    wrong_owner = copy.deepcopy(before)
    wrong_owner['status_address'] = BASE + 2
    with pytest.raises(ValueError):
        flash.restore(wrong_owner)
    illegal_bits = copy.deepcopy(before)
    illegal_bits['pending']['value'] = 0xFFFF
    illegal_bits['sectors'] = {0: bytes(SECTOR_SIZE)}
    with pytest.raises(ValueError, match='would set erased bits'):
        flash.restore(illegal_bits)
    assert flash.snapshot() == before


def test_failed_durable_commit_does_not_publish_or_claim_completion(synthetic_flash, tmp_path, monkeypatch):
    flash = synthetic_flash(tmp_path / 'ot756.nv')
    unlock(flash)
    program(flash, value=0)
    def fail_replace(*args):
        raise OSError('controlled storage failure')
    monkeypatch.setattr('ot756.flash.os.replace', fail_replace)
    with pytest.raises(Trap, match='durable commit failed'):
        flash.advance(PROGRAM_TICKS)
    assert flash.pending is not None and flash.pending['remaining'] == 0
    assert not flash.sectors and flash.completed_operations == 0
    assert flash.status == 0 and not flash.path.exists()


def test_foreign_and_oversized_delta_sectors_fail(synthetic_flash, tmp_path):
    path = tmp_path / 'ot756.nv'
    flash = synthetic_flash(path)
    unlock(flash)
    program(flash, value=0)
    flash.advance(PROGRAM_TICKS)
    good = json.loads(path.read_text())
    bad = copy.deepcopy(good)
    bad['firmware_sha256'] = 'foreign'
    path.write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        synthetic_flash(path)
    good['sectors'][0]['index'] = SECTOR_COUNT
    path.write_text(json.dumps(good))
    with pytest.raises(ValueError):
        synthetic_flash(path)


@pytest.fixture
def selected_original_flash_fixture(tmp_path):
    """Manually entered selected flash code, explicitly not native boot/settings."""
    from ot756.firmware import load_ot756
    from ot756.interrupts import InterruptController
    from phoneemu.cpu import CPUModel, ResetState
    from phoneemu.machine import CoreMachine
    from phoneemu.memory import MemoryRegion
    filename = os.environ.get('OT756_FIRMWARE')
    if not filename:
        pytest.skip('Set OT756_FIRMWARE for isolated original selected NOR fixtures')
    path = Path(filename)
    assert path.is_file(), 'OT756_FIRMWARE is configured but missing'
    image = load_ot756(path)
    flash = NorFlash(image.file_data, tmp_path / 'ot756.nv')
    controller = InterruptController()
    machine = CoreMachine(CPUModel('TI925T'), reset_state=ResetState(cpsr=0xD3), native_hooks='python')
    machine.memory.map(MemoryRegion(0, 0x60000, 'controlled flash fixture RAM', 'rwx', 0))
    machine.memory.map(MemoryRegion(0x03B84000, 0x1000, 'original geometry table', 'r'))
    machine.write(0x03B84000, image.data[0xB84000:0xB85000])
    machine.write(0x40000, image.data[0x7FF844:0x7FFD90])
    machine.map_device(BASE, BANK_SIZE, flash)
    machine.map_device(0x06002000, 0x1000, controller)
    machine.cpu.set_reg(0, 0x03B84E30)
    machine.cpu.set_reg(13, 0x3F000)
    machine.cpu.set_reg(14, 0x1001)
    machine.cpu.branch(0x404E9)
    machine.uc.emu_start(0x404E9, 0x1000, count=3000)
    assert machine.cpu.reg(15) == 0x1000
    return machine, flash, controller, image


def test_external_selected_original_unlock_callback_fixture(selected_original_flash_fixture):
    machine, flash, controller, image = selected_original_flash_fixture
    assert machine.cpu.reg(0) == 0 and controller.depth == 0
    assert flash.unlocked == set(range(54))
    assert not flash.path.exists() and not flash.sectors


def test_external_selected_original_program_command_data_fixture(selected_original_flash_fixture):
    from unicorn import UC_HOOK_CODE
    machine, flash, controller, image = selected_original_flash_fixture
    machine.write(0x2000, b'\x70\x00\xD0\x00')
    machine.w32(0x5018, BASE + 0x1000)
    machine.w32(0x501C, 0x2000)
    machine.cpu.set_reg(0, 2)
    machine.cpu.set_reg(14, 0x1001)
    # One explicit virtual tick per fixture instruction is an experiment,
    # not physical timing calibration or a machine-wide default.
    machine.uc.hook_add(UC_HOOK_CODE, lambda *args: flash.advance(1))
    machine.cpu.branch(0x4004B)
    machine.uc.emu_start(0x4004B, 0x1000, count=3000)
    assert machine.cpu.reg(15) == 0x1000 and machine.cpu.reg(0) == 0x80
    assert flash.read(BASE + 0x1000, 4) == 0x00D00070
    assert flash.completed_operations == 2 and controller.depth == 0
    cold = NorFlash(image.file_data, flash.path)
    assert cold.read(BASE + 0x1000, 4) == 0x00D00070


def test_external_selected_original_suspend_clear_status_fixture(selected_original_flash_fixture):
    """Original FT17 cleanup fragment, not a resumed boot or full writer call."""
    from unicorn import UC_HOOK_MEM_WRITE
    machine, flash, controller, image = selected_original_flash_fixture
    flash.write(BASE, 2, 0x20)
    flash.write(BASE, 2, 0xD0)
    flash.advance(5)
    operation = flash.pending
    before = dict(operation)
    writes = []
    machine.uc.hook_add(UC_HOOK_MEM_WRITE,
        lambda uc, access, address, width, value, data: writes.append((address, width, value)),
        begin=BASE, end=BASE)
    # Actual boot copy3C418 and this fixture's40000 are relocations of the same
    # original FT17 bytes. Enter its suspend/ready-test/50/FF sequence at3C78C;
    # R1=50 was authored by the preceding native polling loop at3C6CE.
    start, stop = (0x40000 + a-0x3C418 for a in (0x3C78C, 0x3C7AE))
    machine.cpu.set_reg(1, 0x50)
    machine.cpu.set_reg(5, BASE)
    machine.cpu.branch(start | 1)
    machine.uc.emu_start(start | 1, stop, count=100)
    assert machine.cpu.reg(15) == stop
    assert writes == [(BASE, 2, value) for value in (0xB0, 0x70, 0x50, 0xFF)]
    assert flash.pending is operation and operation == dict(before, suspended=True)
    assert flash.status == 0xC0 and flash.mode == 'array'
    assert flash.elapsed_ticks == 5 and flash.completed_operations == 0
    assert not flash.sectors and not flash.path.exists() and controller.depth == 0


def test_external_original_erase_completes_between_poll_and_suspend(selected_original_flash_fixture):
    """Run the original writer with a device epoch after its first busy read."""
    from unicorn import UC_HOOK_MEM_WRITE
    machine, flash, controller, image = selected_original_flash_fixture
    target = 0x029C0000
    assert flash.read(target, 4) != 0xFFFFFFFF
    writes = []
    machine.uc.hook_add(UC_HOOK_MEM_WRITE,
        lambda uc, access, address, width, value, data: writes.append((address, width, value)),
        begin=target, end=target)
    start, after_busy_read = (0x40000 + a - 0x3C418 for a in (0x3C500, 0x3C662))
    machine.cpu.set_reg(0, target)
    machine.cpu.set_reg(1, 0)
    machine.cpu.set_reg(14, 0x1001)
    machine.cpu.branch(start | 1)
    machine.uc.emu_start(start | 1, after_busy_read, count=3000)
    assert machine.cpu.reg(15) == after_busy_read and machine.cpu.reg(0) == 0
    assert flash.pending['kind'] == 'erase' and flash.pending['address'] == target

    flash.advance(ERASE_TICKS)
    assert flash.pending is None and flash.read(target, 2) == 0x80
    # An unmasked native deferred-work request makes FT17 leave its busy loop.
    controller.write(0x06002894, 2, 1 << (19 - 16))
    controller.write(0x060028B8, 2, 2)
    machine.uc.emu_start(after_busy_read | 1, 0x1000, count=3000)
    assert machine.pending is None, (machine.pending, machine.context(), writes)
    assert machine.cpu.reg(15) == 0x1000 and machine.cpu.reg(0) == 0
    assert writes == [(target, 2, value) for value in
                      (0xFF, 0x20, 0xD0, 0xB0, 0x70, 0x50, 0xFF, 0xFF,
                       0xD0, 0x70, 0x50, 0xFF, 0xFF)]
    assert controller.depth == 0 and flash.completed_operations == 1
    assert flash.mode == 'array' and flash.pending is None
    assert flash.read(target, 4) == 0xFFFFFFFF
    assert NorFlash(image.file_data, flash.path).read(target, 4) == 0xFFFFFFFF
