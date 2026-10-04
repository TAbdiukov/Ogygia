"""Count completed architectural work, never confuse preinstruction hooks with it."""
import struct
import pytest
from unicorn import UC_HOOK_CODE, UcError
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
from phoneemu.work_meter import WorkMeter


@pytest.fixture
def measured():
    core = CoreMachine(native_hooks='auto', sparse_code_hooks=True)
    if core.cpu.native_hooks.sparse_code is None:
        pytest.skip('Current optional native sparse dispatcher is unavailable')
    core.memory.map(MemoryRegion(0x100000, 0x1000, 'synthetic meter code', 'rwx'))
    core.cpu.branch(0x100000)
    meter = WorkMeter(core.cpu)
    core.cpu.work_meter = meter
    yield core, meter
    meter.close()
    core.cpu.native_hooks.sparse_code.close()


def test_budget_ending_on_self_branch_is_completed_work(measured):
    core, meter = measured
    core.write(0x100000, struct.pack('<I', 0xEAFFFFFE))
    core.cpu.run(100)
    assert core.cpu.reg(15) == 0x100000
    assert meter.snapshot()['committed'] == 100
    assert meter.admitted == meter.requested == 100 and meter.aborted == 0


def test_sparse_stop_does_not_subtract_preceding_committed_self_branch(measured):
    core, meter = measured
    core.write(0x100000, struct.pack('<I', 0xEAFFFFFE))
    calls = []
    def stop(uc, address, size, data):
        calls.append(address)
        if len(calls) == 5:
            uc.emu_stop()
    core.uc.hook_add(UC_HOOK_CODE, stop, begin=0x100000, end=0x100000)
    core.cpu.run(100)
    assert meter.committed == meter.admitted == 4
    assert meter.requested == 100 and meter.aborted == 0


def test_mmio_read_abort_is_not_committed_and_replay_counts_once(measured):
    core, meter = measured
    # LDR r0,[r1]; ADD r0,r0,#1; B .
    core.write(0x100000, struct.pack('<III', 0xE5910000, 0xE2800001, 0xEAFFFFFE))
    core.cpu.set_reg(1, 0x200000)
    reads = []
    def read(uc, offset, width, data):
        reads.append(offset)
        if len(reads) == 1:
            uc.emu_stop()
        return 7
    core.uc.mmio_map(0x200000, 0x1000, read, None, lambda *args: None, None)
    core.cpu.run(8)
    assert core.cpu.reg(15) == 0x100000 and meter.committed == 0
    assert meter.admitted == meter.aborted == 1
    core.cpu.run(1)
    assert core.cpu.reg(0) == 7 and meter.committed == 1
    assert len(reads) == 2


def test_software_completed_unaligned_load_counts_original_instruction_once(measured):
    core, meter = measured
    core.write(0x100000, struct.pack('<II', 0xE5910000, 0xEAFFFFFE))
    core.memory.map(MemoryRegion(0x200000, 0x1000, 'synthetic aligned data', 'rw'))
    core.write(0x200000, bytes.fromhex('11223344'))
    core.cpu.set_reg(1, 0x200001)
    core.cpu.run(100)
    assert core.cpu.reg(0) == 0x11443322 and core.cpu.reg(15) == 0x100004
    assert meter.committed == 1 and meter.aborted == 0


def test_completed_unaligned_ldr_pc_self_branch_is_not_an_aborted_attempt(measured):
    core, meter = measured
    core.write(0x100000, struct.pack('<I', 0xE591F000))  # LDR pc,[r1]
    core.memory.map(MemoryRegion(0x200000, 0x1000, 'self-branch rotated data', 'rw'))
    core.write(0x200000, struct.pack('<I', 0x10000000))  # ROR8 -> original PC.
    core.cpu.set_reg(1, 0x200001)
    for _ in range(2):
        core.cpu.run(100)
        assert core.cpu.reg(15) == 0x100000
    assert core.cpu.unaligned_loads == 2
    assert meter.admitted == meter.committed == 2 and meter.aborted == 0
    assert meter.software_completed_unadmitted == 0


def test_software_completed_scoped_thumb_bx_pc_has_no_admission_but_one_retirement(measured):
    core, meter = measured
    core.write(0x10000E, bytes.fromhex('7847010080e2'))  # BX PC; ARM ADD r0,r0,#1.
    class FixturePolicy:
        def validate_halfword(self, cpu, pending):
            raise AssertionError('No halfword policy in this fixture')
        def validate_thumb_bx_pc(self, cpu, pending, reject):
            if pending['pc'] != 0x10000E or bytes(cpu.uc.mem_read(pending['pc'], 2)) != b'\x78\x47':
                reject('Fixture opcode/site changed')
    core.cpu.configure_compatibility(thumb_bx_pc_policy='word-align-scoped',
        thumb_bx_pc_sites=(0x10000E,), instruction_policy=FixturePolicy())
    core.cpu.branch(0x10000F)
    core.cpu.run(100)
    assert core.cpu.reg(15) == 0x100010 and not core.cpu.cpsr & 0x20
    assert core.cpu.thumb_bx_pc_branches == 1
    assert meter.committed == meter.software_completed_unadmitted == 1
    assert meter.admitted == meter.aborted == 0
    core.cpu.run(1)
    assert core.cpu.reg(0) == 1
    assert meter.committed == 2 and meter.admitted == 1
    assert meter.software_completed_unadmitted == 1


def test_unmapped_load_reports_failed_attempt_not_retirement(measured):
    core, meter = measured
    core.write(0x100000, struct.pack('<I', 0xE5910000))
    core.cpu.set_reg(1, 0x200000)
    with pytest.raises(UcError):
        core.cpu.run(8)
    assert meter.committed == 0 and meter.admitted == meter.aborted == 1


def test_plain_generic_core_has_no_meter_or_implicit_work_scaling():
    core = CoreMachine(native_hooks='python')
    core.memory.map(MemoryRegion(0x100000, 0x1000, 'generic unscaled code', 'rwx'))
    core.write(0x100000, struct.pack('<II', 0xE2800001, 0xEAFFFFFD))
    core.cpu.branch(0x100000)
    core.cpu.run(10)
    assert core.cpu.reg(0) == 5
    assert getattr(core.cpu, 'work_meter', None) is None
    with pytest.raises(ValueError, match='current native sparse'):
        WorkMeter(core.cpu)
