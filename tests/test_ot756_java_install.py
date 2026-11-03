"""Declared native returns exercise admission/ownership, not a JBlend install.

The external-image cases check original code identity without executing it.
Actual registration, bytecode execution and cold persistence need native probes.
"""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from ot756 import file_transfer as module
from phoneemu.errors import Trap
from test_ot756_file_transfer import host, returned, start, drain_idle  # noqa:F401
from test_ot756_java_package import package
from test_ot756_machine import firmware  # noqa:F401
from test_ot756_rom_library import controlled_library  # noqa:F401


# Independently transcribed constructor and module-map values from the original
# Home snapshot. This fixture declares state; it does not construct native Java.
GLOBAL, CONTEXT, CHANNEL = 0x033BE1AC, 0x033BE2F0, 90
CONSTRUCTED = (0x03B1B9FC, 0x033BE1B8, 0x033BE33C,
               0x033BE1BC, 0x033BE2A4, 0x033BE3D8)


@pytest.fixture
def java_host(host, monkeypatch):
    h = host
    from ot756 import java_install_status
    h.observer = SimpleNamespace(result=None, close=lambda: None)
    monkeypatch.setattr(java_install_status, 'create', lambda *args: h.observer)
    h.original_checks = []
    h.m.rom_library = SimpleNamespace(
        _original=lambda address, size: h.original_checks.append((address, size)))
    h.put(GLOBAL, 0x03B1BA0C)
    for index, value in enumerate(CONSTRUCTED):
        h.put(CONTEXT+4*index, value)
    h.put(GLOBAL+576, 0, 1)
    h.put(0x033BBBD4, 1, 1)
    h.put(0x033BBBD8, 0x5002)
    h.put(0x033BBBDC, CHANNEL, 2)
    return h


def storage_roundtrip(h, payload, *, identity=0x80000677):
    """Declare the file APIs only, ending before the second native idle reply."""
    returned(h, handle=3, identity=identity)
    while h.s.active['phase'] == 'write':
        returned(h, count=min(512, len(payload)-h.s.active['offset']))
    assert h.s.active['phase'] == 'close'
    returned(h)
    drain_idle(h)
    returned(h, handle=4)
    while h.s.active['phase'] == 'read':
        offset = h.s.active['verified']
        chunk = payload[offset:offset+512]
        returned(h, count=len(chunk), data=chunk)
    assert h.s.active['phase'] == 'verify_close'
    returned(h)
    assert h.s.active['phase'] == 'flush_query'
    assert h.s.last_result is None


def test_jar_staging_uses_original_java_category_without_a_generated_descriptor(java_host):
    h = java_host
    payload = package()
    scratch = start(h, payload, 'LocalGame.jar')
    assert h.s.active['request']['payload'] == payload
    assert h.s.active['request']['path'] == '/UD/JAVA/LocalGame.JAR'
    assert h.s.active['request']['java_package']['name'] == 'Local Test'
    assert [h.m.cpu.reg(i) for i in range(4)] == [scratch+64, 28, 0, 36]
    assert h.m.read(scratch, 12) == (bytes(4)+(scratch+128).to_bytes(4, 'little')
                                    +(scratch+132).to_bytes(4, 'little'))
    assert tuple(h.original_checks) == module.JAVA_CODE


def test_both_native_drains_precede_owned_installer_request_and_return_envelope(java_host):
    h = java_host
    payload = package()
    original_cpu, original_memory = deepcopy(vars(h.m.cpu)), dict(h.memory)
    start(h, payload, 'LocalGame.jar')
    storage_roundtrip(h, payload)
    assert len(h.s.active['flush_history']) == 2
    assert h.s.active.get('java_install_requested') is None
    drain_idle(h)
    assert h.s.active['phase'] == 'java_install'
    assert [h.m.cpu.reg(i) for i in range(3)] == [0x80000677, 28, 36]
    assert h.m.cpu.reg(15) == 0x03B025BC
    assert h.m.cpu.reg(14) == module.BOUNDARY | 1
    assert module.borrowed(h.m) and h.s.last_result is None
    with pytest.raises(ValueError, match='Finish sending'):
        module.before_save(h.m)

    # Original CEEFB2 returns its authored packed-channel/message header,
    # independently declared here rather than synthesizing native execution.
    h.m.cpu.set_reg(1, 0x5318)
    returned(h, result=0x005A005A)
    row = h.s.last_result
    assert row['status'] == 'PASS' and row['durable'] is True
    assert row['java_install_requested'] is True
    assert row['java_channel'] == 90 and row['java_message'] == 0x5318
    assert row['java_request_return'] == (0x005A005A, 0x5318)
    assert row['java_name'] == 'Local Test' and row['java_vendor'] == 'Test Vendor'
    assert row['java_version'] == '1.0.0'
    assert 'installed' not in row and 'java_installed' not in row
    assert h.s.busy and not module.borrowed(h.m)
    assert vars(h.m.cpu) == original_cpu and h.memory == original_memory
    with pytest.raises(ValueError, match='Finish sending'):
        module.before_save(h.m)


@pytest.mark.parametrize('result,message', ((0, 0x5318), (90, 0x5318),
    (0x005A005B, 0x5318), (0x005A005A, 0), (0x005A005A, 0x5319)))
def test_unknown_installer_return_retains_borrow_and_requires_reset(java_host, result, message):
    h = java_host
    payload = package()
    original_cpu = deepcopy(vars(h.m.cpu))
    start(h, payload, 'LocalGame.jar')
    storage_roundtrip(h, payload)
    drain_idle(h)
    h.m.cpu.set_reg(1, message)
    with pytest.raises(Trap, match='unexpected message envelope'):
        returned(h, result=result)
    assert module.borrowed(h.m) and h.s.last_result is None
    assert h.s.active['storage_verified'] is True
    assert vars(h.m.cpu) != original_cpu
    with pytest.raises(ValueError, match='Finish sending'):
        module.before_save(h.m)


@pytest.mark.parametrize('address,value,size', (
    (GLOBAL, 0x03B1BA10, 4), (CONTEXT, 0x03B1BA00, 4),
    *((CONTEXT+4*i, 0, 4) for i in range(1, 6)),
    (GLOBAL+576, 1, 1), (GLOBAL+576, 2, 1), (GLOBAL+576, 3, 1),
    (0x033BBBD4, 0, 1), (0x033BBBD4, 9, 1),
    (0x033BBBD8, 0x5003, 4), (0x033BBBDC, 0, 2), (0x033BBBDC, 256, 2)))
def test_unconstructed_active_or_unregistered_java_refuses_without_guest_mutation(
        java_host, address, value, size):
    h = java_host
    path = h.root/'LocalGame.jar'
    path.write_bytes(package())
    h.put(address, value, size)
    before = deepcopy(vars(h.m.cpu)), dict(h.memory)
    with pytest.raises(ValueError, match='JBlend'):
        h.s.request(path)
    assert not h.s.busy and not h.hooks and not h.writes
    assert (vars(h.m.cpu), h.memory) == before


def test_duplicate_native_module_identity_is_ambiguous_and_refused(java_host):
    h = java_host
    path = h.root/'LocalGame.jar'
    path.write_bytes(package())
    h.put(0x033BBBD4, 2, 1)
    h.put(0x033BBBE0, 0x5002)
    h.put(0x033BBBE4, 90, 2)
    with pytest.raises(ValueError, match='channel is unavailable'):
        h.s.request(path)
    assert not h.s.busy and not h.hooks and not h.writes


def test_readiness_is_rechecked_after_storage_without_claiming_installer_request(java_host):
    h = java_host
    payload = package()
    original_cpu = deepcopy(vars(h.m.cpu))
    start(h, payload, 'LocalGame.jar')
    storage_roundtrip(h, payload)
    h.put(GLOBAL+576, 1, 1)
    drain_idle(h)
    row = h.s.last_result
    assert row['status'] == 'FAIL' and row['durable'] is True
    assert row['java_install_requested'] is False
    assert 'installation was not requested' in row['error']
    assert not h.s.busy and not module.borrowed(h.m)
    assert vars(h.m.cpu) == original_cpu


def test_verifying_existing_jar_does_not_request_installation_or_require_java_service(host):
    h = host
    payload = package()
    path = h.root/'LocalGame.jar'
    path.write_bytes(payload)
    h.s.verify_existing(path)
    h.s._boundary(h.m.uc, module.BOUNDARY, 2, None)
    h.m.pending = None
    h.s.after_run(h.s._begin_token)
    drain_idle(h)
    returned(h, identity=0x80000677)
    returned(h, handle=4)
    while h.s.active['phase'] == 'read':
        chunk = payload[h.s.active['verified']:h.s.active['verified']+512]
        returned(h, count=len(chunk), data=chunk)
    returned(h)
    drain_idle(h)
    assert h.s.last_result['status'] == 'PASS'
    assert h.s.last_result['operation'] == 'verify-existing'
    assert h.s.last_result['java_install_requested'] is False


@pytest.mark.parametrize('address,size', module.JAVA_CODE)
def test_each_java_code_or_dispatch_span_rejects_changed_original_bytes(
        controlled_library, address, size):
    m = controlled_library
    service = module.NativeFileTransfer(m)
    try:
        service._java_code()
        original = m.read(address, size)
        # Change a byte even when the authentic original starts with zero.
        m.memory.write_code(address, bytes((original[0] ^ 1,)))
        with pytest.raises((ValueError, Trap)):
            service._java_code()
    finally:
        service.close()
