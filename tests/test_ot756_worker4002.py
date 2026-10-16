"""Original task4002 code permissions and controlled fragments, never full boot."""
import hashlib
import json
import zipfile
from copy import deepcopy

import pytest
from unicorn import UC_HOOK_CODE

from ot756 import flash_execute as execute_module
from ot756 import state as state_module
from phoneemu.savestates import load_state, save_state
from test_ot756_machine import firmware  # noqa: F401
from test_ot756_rom_library import architectural_state, controlled_library  # noqa: F401
from test_ot756_flash_execute import RETURN, STACK, enter, protected, raw_pages, until
from test_ot756_lower_worker import WORKER4002_BODIES, WORKER4002_VENEERS, guard


ENTRY = 0x02EC09D0
NEW_PAGES = (0x02EC0000, 0x02ED2000, 0x02ED3000)
BRIDGES = ((0x02ED1A44, 0x00013AB8), (0x02ED1A54, 0x03B7D890),
           (0x02ED1A74, 0x03B7D744), (0x02ED1AB4, 0x03B776CC),
           (0x02ED1AC4, 0x03CF08AC), (0x02ED1C4C, 0x00010E98),
           (0x02EEBCA4, 0x03C8376C), (0x02EEBCB4, 0x03C83654))
LITERALS = ((0x02EC0B5C, 0x032F3658), (0x02EC0B60, 0x032F4038),
            (0x02EC0B64, 0x10003C00), (0x02EC0B68, 0x4002),
            (0x02EC0B6C, 0x02EC09B5), (0x02EC0DD0, 0x032F4044),
            (0x02ED21D4, 0x032F3650), (0x02ED21D8, 0x032F3E0C),
            (0x02ED31BC, 0x032F3E58), (0x02ED3234, 0x032F5358),
            (0x02EE69BC, 0x3011), (0x02EE69C8, 0x032ED344),
            (0x02EE6D64, 0x032ED360))


def test_binary_worker_profile_entry_and_exact_new_backing(controlled_library):
    machine = controlled_library
    assert len(execute_module.CODE_RANGES) == 89
    assert len(execute_module.ARM_CODE_RANGES) == 33
    assert len(execute_module.PAGES) == 320  # One contiguous bank, evidence pages only.
    assert machine.u32(0x03AE1390) == ENTRY | 1
    assert [machine.u32(0x03B84AAC + n * 4) for n in range(4)] == [
        0x4002, 0x800, 0x03156D80, 0xF]
    assert 0x03156D80 + 0x800 == 0x03157580
    for page in NEW_PAGES:
        assert any(r.base <= page and page+0x1000 <= r.base+r.size and r.permissions == 'rwx'
                   for r in machine.memory.descriptors)
        assert machine.read(page, 0x1000) == machine.firmware.data[
            page - 0x02800000:page - 0x02800000 + 0x1000]
    assert state_module.configuration(machine)['flash_execute_policy'] == execute_module.POLICY
    json.dumps(machine.flash_execute.summary())


def test_worker_bodies_bridges_and_consumed_literals_keep_binary_identity(controlled_library):
    machine = controlled_library
    assert tuple(v for v, _ in BRIDGES) == WORKER4002_VENEERS
    for start, end in WORKER4002_BODIES:
        assert (start, end) in execute_module.CODE_RANGES
        for pc in (start, end - 2):
            guard(machine, pc, 2, 0x33)
            assert machine.pending is None
    for veneer, callee in BRIDGES:
        assert (veneer, veneer + 4) in execute_module.CODE_RANGES
        assert (veneer + 4, veneer + 12) in execute_module.ARM_CODE_RANGES
        assert machine.read(veneer, 12) == bytes.fromhex('7847c04600c09fe51cff2fe1')
        assert machine.u32(veneer + 12) == callee | 1
        for pc in (veneer + 4, veneer + 8):
            guard(machine, pc, 4, 0x13)
            assert machine.pending is None
        for width, cpsr in ((2, 0x33), (4, 0x13)):
            guard(machine, veneer + 12, width, cpsr)
            assert machine.pending is None  # Data admission is not an execution claim.
    for address, value in LITERALS:
        assert machine.u32(address) == value
        guard(machine, address, 2, 0x33)
        assert machine.pending is None


@pytest.mark.parametrize('address,width,cpsr,allowed', (
    (ENTRY, 4, 0x13, True), (ENTRY, 2, 0x30, True),
    (0x02ED1C50, 2, 0x33, True), (0x02ED1C50, 2, 0x13, False),
    (0x02ED1C52, 4, 0x13, False), (0x02ED1C4D, 2, 0x33, False),
    (0x02ED1C58, 2, 0x33, True), (0x02ED1C58, 4, 0x13, True),
    (0x02EC09B4, 2, 0x33, True), (0x02EC0D46, 2, 0x33, True),
    (0x02ED6D56, 2, 0x33, True), (0x02EFA6FC, 2, 0x33, True),
))
def test_worker_permission_units_keep_width_alignment_without_function_whitelist(
        controlled_library, address, width, cpsr, allowed):
    machine = controlled_library
    guard(machine, address, width, cpsr)
    if allowed:
        assert machine.pending is None
    else:
        assert machine.pending and machine.pending[0] == 'trap'
        assert 'invalid original code/state/width' in machine.pending[1]


@pytest.mark.parametrize('veneer,callee', BRIDGES)
def test_original_worker_bridge_reaches_callee_before_any_service_body(controlled_library, veneer, callee):
    """Controlled interworking only; no ready, allocation, receive or worker claim."""
    machine = controlled_library
    payload = 0x50200
    machine.write(payload, b'unchanged')
    enter(machine, b'\x18\x47', ((0, 0x1234), (1, payload), (3, veneer | 1), (12, 0xCAFE)))
    before = architectural_state(machine), raw_pages(machine), machine.flash.snapshot()
    seen = []
    def record(uc, pc, width, data):
        if pc in (veneer, veneer + 4, veneer + 8, callee) and machine.pending is None:
            seen.append((pc, width, machine.cpu.cpsr & 0x3F))
    hook = machine.uc.hook_add(UC_HOOK_CODE, record)
    try:
        until(machine, callee)
    finally:
        machine.uc.hook_del(hook)
    assert seen == [(veneer, 2, 0x33), (veneer + 4, 4, 0x13),
                    (veneer + 8, 4, 0x13), (callee, 2, 0x33)]
    expected = deepcopy(before[0])
    for mode, bank in expected['banks'].items():
        if int(mode) != 0x11:
            bank['registers'][4] = callee | 1  # r12 shared outside the FIQ bank.
    expected['pc'] = callee
    assert architectural_state(machine) == expected
    assert machine.cpu.reg(13) == STACK and machine.cpu.reg(14) == RETURN | 1
    assert machine.read(payload, 9) == b'unchanged' and raw_pages(machine) == before[1]
    after_nor = machine.flash.snapshot()
    assert after_nor.pop('elapsed_ticks') > before[2].pop('elapsed_ticks')
    assert after_nor == before[2] and machine.device_transaction is None
    assert machine.rom_library.calls == 0
    machine.flash_execute.assert_clean()


def test_original_worker_push_and_local_frame_are_separate_native_steps(controlled_library):
    """Manually called prologue stops before initializer BL; not task dispatch."""
    machine = controlled_library
    status = 0x032F3658
    machine.write(status, b'\xAA')
    values = (0x44444444, 0x55555555, 0x66666666, 0x77777777, RETURN | 1)
    enter(machine, b'\x18\x47', tuple(zip((4, 5, 6, 7), values[:4])) + ((3, ENTRY | 1),))
    before = raw_pages(machine)
    until(machine, ENTRY + 2)
    assert machine.cpu.reg(13) == STACK - 0x14
    assert machine.read(STACK - 0x14, 0x14) == b''.join(v.to_bytes(4, 'little') for v in values)
    assert machine.cpu.reg(7) == values[3] and machine.read(status, 1) == b'\xAA'
    until(machine, ENTRY + 4)
    assert machine.cpu.reg(13) == STACK - 0x14 and machine.cpu.reg(7) == status
    until(machine, ENTRY + 6)
    assert machine.cpu.reg(13) == STACK - 0x28 and machine.read(status, 1) == b'\xAA'
    until(machine, ENTRY + 0xA)
    assert machine.cpu.reg(13) == STACK - 0x28 and machine.cpu.reg(0) == 0x11
    assert machine.read(status, 1) == b'\x11'
    assert machine.cpu.reg(14) == RETURN | 1 and machine.rom_library.calls == 0
    assert raw_pages(machine) == before and machine.device_transaction is None
    machine.flash_execute.assert_clean()


def test_saved_new_arm_bridge_restores_and_stops_before_native_service(controlled_library, tmp_path):
    machine = controlled_library
    veneer, callee = BRIDGES[0]
    enter(machine, b'\x18\x47', ((0, 0x1234), (3, veneer | 1)))
    until(machine, veneer + 4)
    assert machine.cpu.cpsr & 0x3F == 0x13
    path = tmp_path / '4002-arm.ppst'; save_state(machine, path)
    restored = load_state(machine, path)
    assert protected(restored) == protected(machine)
    assert restored.flash_execute.machine is restored
    until(restored, callee)
    assert restored.cpu.reg(0) == 0x1234 and restored.cpu.reg(13) == STACK
    assert restored.cpu.reg(12) == callee | 1 and restored.rom_library.calls == 0
    restored.flash_execute.assert_clean()


def test_v3_mapping_policy_is_rejected_before_replacement_construction(controlled_library, tmp_path, monkeypatch):
    machine = controlled_library
    before = protected(machine)
    path = tmp_path / 'declared-v3.ppst'
    with monkeypatch.context() as patch:
        patch.setattr(execute_module, 'POLICY', 'ot756-protected-nor-startup-interworking-idle-array-retry-v3')
        save_state(machine, path)
    def forbidden(*args): pytest.fail('old worker4002 mapping policy reached replacement construction')
    monkeypatch.setattr(state_module, 'construct', forbidden)
    with pytest.raises(ValueError): load_state(machine, path)
    assert protected(machine) == before


@pytest.mark.parametrize('address', (ENTRY, 0x02EC0B5C, 0x02ED1C50, 0x02ED2000, 0x02ED3000))
def test_forged_worker_code_literal_or_new_page_padding_is_rejected(controlled_library, tmp_path, address):
    machine = controlled_library
    before = protected(machine)
    path = tmp_path / '4002-valid.ppst'; save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    region = next(r for r in manifest['memory'] if r['base'] <= address < r['base']+r['size'])
    blob = region['blob']
    content = bytearray(members[blob]); content[address-region['base']] ^= 1
    members[blob] = bytes(content)
    manifest['blobs'][blob]['sha256'] = hashlib.sha256(content).hexdigest()
    members['manifest.json'] = json.dumps(manifest).encode()
    forged = tmp_path / '4002-forged.ppst'
    with zipfile.ZipFile(forged, 'w') as archive:
        for name, data in members.items(): archive.writestr(name, data)
    with pytest.raises(ValueError): load_state(machine, forged)
    assert protected(machine) == before


@pytest.mark.parametrize('page', NEW_PAGES)
def test_missing_worker_page_archive_cannot_replace_live_machine(controlled_library, tmp_path, page):
    machine = controlled_library
    before = protected(machine)
    path = tmp_path / '4002-map.ppst'; save_state(machine, path)
    with zipfile.ZipFile(path) as archive:
        members = {name: archive.read(name) for name in archive.namelist()}
    manifest = json.loads(members['manifest.json'])
    # This page belongs to v5's contiguous bank descriptor; its missing owner
    # remains an invalid archive even though pages are no longer separate maps.
    manifest['memory'] = [r for r in manifest['memory']
                          if not r['base'] <= page < r['base']+r['size']]
    members['manifest.json'] = json.dumps(manifest).encode()
    forged = tmp_path / '4002-missing-page.ppst'
    with zipfile.ZipFile(forged, 'w') as archive:
        for name, data in members.items(): archive.writestr(name, data)
    with pytest.raises(ValueError): load_state(machine, forged)
    assert protected(machine) == before
