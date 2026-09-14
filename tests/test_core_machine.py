"""Alternate-board execution verifies generic core boundaries without LG code."""
import json
from pathlib import Path
import subprocess
import sys
import pytest
from unicorn import UC_PROT_READ, UC_PROT_WRITE, UC_PROT_EXEC
from phoneemu.cpu import CPUModel, ResetState
from phoneemu.errors import Trap
from phoneemu.firmware import load_firmware
from phoneemu.machine import CoreMachine
from phoneemu.memory import AddressSpace, MemoryRegion

# Deliberately unrelated to the W5200 map and firmware container convention.
ROM, RAM, IO = 0x00200000, 0x00300000, 0x00400000


def words(*values, byteorder="little"):
    return b"".join(value.to_bytes(4, byteorder) for value in values)


def state(**values):
    registers = [None] * 16
    for register, value in values.items():
        registers[int(register.removeprefix("r"))] = value
    return ResetState(cpsr=0x13, registers=tuple(registers))


def machine(**options):
    return CoreMachine(native_hooks="python", **options)


def code_machine(code):
    core = machine()
    core.memory.map(MemoryRegion(ROM, 0x1000, "test boot ROM", "rx"))
    core.write(ROM, code)
    core.cpu.branch(ROM)
    return core


def test_raw_board_observes_cpu_reset_before_parser_then_guest_copies_and_executes_ram(tmp_path):
    copied = words(0xE3A0702A, 0xE2877001, 0xEAFFFFFE)  # r7=42; r7++; loop
    # LDR r2,[r0],#4; STR r2,[r1],#4; SUBS r3,#1; BNE loop; BX r4.
    boot = words(0xE4902004, 0xE4812004, 0xE2533001, 0x1AFFFFFB, 0xE12FFF14)
    path = tmp_path / "independent-board.raw"
    path.write_bytes(boot + copied)
    selected_reset = state(r0=ROM + len(boot), r1=RAM, r3=3, r4=RAM,
                           r13=RAM + 0x800, r15=ROM)
    core = machine(reset_state=selected_reset)
    observed = []

    def parser(image_path, *, base, format):
        observed.append(core.cpu.snapshot())
        assert core.firmware is None
        return load_firmware(image_path, base=base, format=format)

    image = core.load_image(path, base=ROM, format="raw", loader=parser)
    core.map_image()
    core.memory.map(MemoryRegion(RAM, 0x1000, "board work RAM", "rwx", fill=0xA5))
    assert core.read(RAM, len(copied)) == b"\xA5" * len(copied)
    assert image.data == boot + copied  # No inferred base word was consumed.
    assert observed[0]["registers"][13:16] == [RAM + 0x800, 0, ROM]
    assert observed[0]["cpsr"] == 0x13
    assert core.run(1, quantum=16) == "budget_exhausted"
    assert core.read(RAM, len(copied)) == copied
    assert core.cpu.reg(7) == 43 and core.cpu.reg(15) == RAM + 8
    assert any(address == RAM for address, size in core.recent_blocks)
    snapshot = core.hardware_snapshot()
    ram = next(region for region in snapshot["memory"]["regions"] if region["base"] == RAM)
    assert ram["size"] == 0x1000 and ram["executable"]
    assert snapshot["cpu"]["clock_hz"] is None


def test_failed_parser_preserves_cpu_and_allows_corrected_image(tmp_path):
    core = machine(reset_state=state(r0=17, r15=ROM))
    before = core.cpu.snapshot()
    path = tmp_path / "bad.bif"
    path.write_bytes(b"wrong")
    with pytest.raises(ValueError, match="BIF"):
        core.load_image(path, format="bif")
    assert core.firmware is None and core.cpu.snapshot() == before
    path.write_bytes(words(0xE3A0002A))
    core.load_image(path, format="raw", base=ROM)
    core.map_image()
    core.run(1, quantum=1)
    assert core.cpu.reg(0) == 42
    with pytest.raises(ValueError, match="one loaded image"):
        core.load_image(path, format="raw", base=RAM)


@pytest.mark.parametrize("endianness", ["little", "big"])
def test_model_byte_order_controls_host_words_and_actual_guest_stores(endianness):
    core = machine(cpu_model=CPUModel(backend_model="ARM926", endianness=endianness),
                   arm7_unaligned=False)
    core.memory.map(MemoryRegion(ROM, 0x1000, "code", "rx"))
    core.memory.map(MemoryRegion(RAM, 0x1000, "RAM", "rw"))
    core.write(ROM, words(0xE5901000, 0xE5801004, byteorder=endianness))
    core.w32(RAM, 0x12345678)
    assert core.read(RAM, 4) == (0x12345678).to_bytes(4, endianness)
    assert core.u32(RAM) == 0x12345678
    core.cpu.set_reg(0, RAM)
    core.cpu.branch(ROM)
    core.run(1, quantum=2)
    assert core.cpu.reg(1) == 0x12345678
    assert core.read(RAM + 4, 4) == (0x12345678).to_bytes(4, endianness)


def test_data_ram_does_not_become_executable_when_it_contains_instructions():
    core = machine()
    core.memory.map(MemoryRegion(RAM, 0x1000, "data only", "rw"))
    core.write(RAM, words(0xE3A0002A))
    core.cpu.branch(RAM)
    with pytest.raises(Trap, match="(FETCH_PROT|non-executable)"):
        core.run(1, quantum=1)
    assert core.cpu.reg(0) == 0


@pytest.mark.parametrize("opcode", [0xE5901000, 0xE5801000])  # LDR / STR r1,[r0]
@pytest.mark.parametrize("offset", [4, 8])  # Straddle end / begin in padding.
def test_reads_and_writes_cannot_escape_confirmed_partial_ram(opcode, offset):
    core = code_machine(words(opcode))
    core.memory.map(MemoryRegion(RAM, 6, "six bytes", "rw"))
    core.cpu.set_reg(0, RAM + offset)
    core.cpu.set_reg(1, 0x11223344)
    with pytest.raises(Trap, match="page padding"):
        core.run(1, quantum=1)


@pytest.mark.parametrize("offset", [4, 8])
def test_instruction_fetch_cannot_cross_or_begin_beyond_confirmed_ram(offset):
    core = machine()
    core.memory.map(MemoryRegion(RAM, 6, "six executable bytes", "rwx"))
    core.write(RAM + offset, words(0xE3A0002A))
    core.cpu.branch(RAM + offset)
    with pytest.raises(Trap, match="page padding"):
        core.run(1, quantum=1)
    assert core.cpu.reg(0) == 0


@pytest.mark.parametrize("opcode", [0xE5901000, 0xE5801000])
@pytest.mark.parametrize("region_size", [0x1001, 0x1002])
def test_access_starting_in_previous_page_cannot_cross_region_end(opcode, region_size):
    # Disable the optional ARM7 rotated-load correction: the ARM926 backend
    # can issue a spanning word starting at the last byte of the previous page.
    core = machine(cpu_model=CPUModel("ARM926"), arm7_unaligned=False)
    core.memory.map(MemoryRegion(ROM, 0x1000, "boot ROM", "rx"))
    core.write(ROM, words(opcode))
    core.memory.map(MemoryRegion(RAM, region_size, "partial second page", "rw"))
    core.cpu.set_reg(0, RAM + 0xfff)
    core.cpu.set_reg(1, 0x12345678)
    core.cpu.branch(ROM)
    with pytest.raises(Trap, match="page padding"):
        core.run(1, quantum=1)


def test_access_inside_confirmed_partial_region_still_succeeds():
    core = code_machine(words(0xE5901000))
    core.memory.map(MemoryRegion(RAM, 6, "six bytes", "rw"))
    core.w32(RAM, 0x11223344)
    core.cpu.set_reg(0, RAM)
    core.run(1, quantum=1)
    assert core.cpu.reg(1) == 0x11223344


def test_host_code_write_invalidates_an_already_translated_ram_block():
    core = machine()
    core.memory.map(MemoryRegion(RAM, 0x1000, "code RAM", "rwx"))
    core.write(RAM, words(0xE3A00001, 0xEAFFFFFE))
    core.cpu.branch(RAM)
    core.run(1, quantum=1)
    assert core.cpu.reg(0) == 1
    # Expose the pinned backend's stale translated instruction after a host data
    # write; the code-install API must clear it, not merely replace RAM bytes.
    core.write(RAM, words(0xE3A00002))
    core.cpu.branch(RAM)
    core.run(1, quantum=1)
    assert core.read(RAM, 4) == words(0xE3A00002)
    assert core.cpu.reg(0) == 1
    core.memory.write_code(RAM, words(0xE3A00003))
    core.cpu.branch(RAM)
    core.run(1, quantum=1)
    assert core.cpu.reg(0) == 3


def test_guest_store_updates_previously_executed_ram_code():
    core = code_machine(words(0xE5812000, 0xE12FFF11))  # STR r2,[r1]; BX r1.
    core.memory.map(MemoryRegion(RAM, 0x1000, "code RAM", "rwx"))
    core.write(RAM, words(0xE3A00001, 0xE12FFF1E))
    core.cpu.set_reg(14, ROM)
    core.cpu.branch(RAM)
    core.run(1, quantum=2)
    assert core.cpu.reg(0) == 1 and core.cpu.reg(15) == ROM
    core.cpu.set_reg(1, RAM)
    core.cpu.set_reg(2, 0xE3A00002)
    core.run(1, quantum=3)
    assert core.cpu.reg(0) == 2


class RegisterDevice:
    def __init__(self):
        self.writes = []
        self.reads = []

    def write(self, address, width, value):
        self.writes.append((address, width, value))

    def read(self, address, width):
        self.reads.append((address, width))
        return 0x44332211 & ((1 << (width * 8)) - 1)


@pytest.mark.parametrize("endianness", ["little", "big"])
@pytest.mark.parametrize("opcode,width,offset,value", [
    (0xE5801000, 4, 1, 0x12345678),
    (0xE1C010B0, 2, 3, 0x5678),
    (0xE5C01000, 1, 5, 0x78),
])
def test_mmio_receives_one_original_store_instead_of_backend_fragments(endianness, opcode, width, offset, value):
    core = machine(cpu_model=CPUModel(backend_model="ARM926", endianness=endianness),
                   arm7_unaligned=False)
    core.memory.map(MemoryRegion(ROM, 0x1000, "code", "rx"))
    core.write(ROM, words(opcode, byteorder=endianness))
    device = RegisterDevice()
    core.map_device(IO, 0x1000, device)
    core.cpu.set_reg(0, IO + offset)
    core.cpu.set_reg(1, 0x12345678)
    core.cpu.branch(ROM)
    core.run(1, quantum=1)
    assert device.writes == [(IO + offset, width, value)]
    assert core.device_transaction is None


def test_arm7_unaligned_mmio_read_uses_one_aligned_device_transaction():
    core = code_machine(words(0xE5901000))
    device = RegisterDevice()
    core.map_device(IO, 0x1000, device)
    core.cpu.set_reg(0, IO + 1)
    core.run(1, quantum=1)
    assert device.reads == [(IO, 4)]
    assert core.cpu.reg(1) == 0x11443322


@pytest.mark.parametrize("new_base,new_size", [(RAM, 0x1000), (RAM, 1), (RAM + 0x1000, 0x1000)])
def test_collision_checks_include_backend_page_padding(new_base, new_size):
    core = machine()
    core.memory.map(MemoryRegion(RAM, 0x1001, "first", "rw"))
    core.write(RAM, b"keep")
    with pytest.raises(Trap, match="collision"):
        core.memory.map(MemoryRegion(new_base, new_size, "overlap", "rwx"))
    assert core.read(RAM, 4) == b"keep"


def test_mmio_and_ram_share_collision_validation():
    core = machine()
    core.map_device(IO, 0x1000, RegisterDevice())
    with pytest.raises(Trap, match="collision"):
        core.memory.map(MemoryRegion(IO, 0x1000))
    core.memory.map(MemoryRegion(RAM, 0x1000))
    with pytest.raises(Trap, match="collision"):
        core.map_device(RAM, 0x1000, RegisterDevice())


@pytest.mark.parametrize("options", [
    {"base": RAM + 1}, {"base": -0x1000}, {"base": 0x100000000},
    {"size": 0}, {"size": -1}, {"size": True}, {"size": 1.5},
    {"base": 0xFFFFF000, "size": 0x1001},
    {"permissions": ""}, {"permissions": "rwa"},
    {"fill": -1}, {"fill": 256}, {"fill": True},
    {"cache_policy": "write-back"}, {"cache_policy": "write-through"},
])
def test_unsupported_region_policies_are_rejected(options):
    selected = {"base": RAM, "size": 0x1000, **options}
    with pytest.raises(ValueError):
        MemoryRegion(**selected)


def test_partial_devices_and_unprotected_partial_address_spaces_are_rejected():
    core = machine()
    with pytest.raises(ValueError, match="page aligned"):
        core.map_device(IO, 3, RegisterDevice())
    standalone = AddressSpace(core.cpu, core.trace)
    with pytest.raises(ValueError, match="padding access handler"):
        standalone.map(MemoryRegion(RAM, 3))


def test_generic_core_import_and_execution_need_no_lg_modules(tmp_path):
    script = """
import importlib.abc
import json
import sys
sys.path.insert(0, sys.argv[1])
class NoLG(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'w5200' or fullname.startswith('w5200.'):
            raise AssertionError('Generic core imported LG module: ' + fullname)
sys.meta_path.insert(0, NoLG())
from phoneemu.cpu import CPUModel
from phoneemu.machine import CoreMachine
from phoneemu.memory import MemoryRegion
m = CoreMachine(CPUModel('ARM926', 'big'), arm7_unaligned=False, native_hooks='python')
m.memory.map(MemoryRegion(0x500000, 0x1000, 'another board RAM', 'rwx'))
m.write(0x500000, (0xE3A0202A).to_bytes(4, 'big'))
m.cpu.branch(0x500000)
m.run(1, quantum=1)
assert not any(name == 'w5200' or name.startswith('w5200.') for name in sys.modules)
print(json.dumps({'r2': m.cpu.reg(2), 'pc': m.cpu.reg(15)}))
"""
    source = Path(__file__).resolve().parents[1] / "src"
    completed = subprocess.run([sys.executable, "-c", script, str(source)],
        cwd=tmp_path, capture_output=True, text=True, timeout=30)
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == {"r2": 42, "pc": 0x500004}
